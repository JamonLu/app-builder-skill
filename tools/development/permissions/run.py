"""在既有 task-role 配置中运行一次受测流程。协调入口使用 Python 3.11。"""
import argparse
import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import check

ASSETS = Path(__file__).resolve().parent
FILES = ("subject.py", "verifier.py", "run.py", "check.py")


def write_new(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def save(path, value):
    write_new(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def local_directory(path):
    if path != path.resolve() or not path.is_dir():
        raise ValueError("expected a physical directory: " + str(path))


def committed_files(commit, prefix, observed):
    # Git identifies the complete tree by commit. Compare the materialized blobs,
    # including any missing/extra filenames, before delivering the request.
    entries = check.git_tree(commit, prefix)
    if set(entries) != set(observed):
        raise ValueError("file list differs from commit: " + prefix)
    for name, data in observed.items():
        header = b"blob " + str(len(data)).encode() + b"\x00"
        if hashlib.sha1(header + data).hexdigest() != entries[name]:
            raise ValueError("materialized file differs from commit: " + name)
    return entries


class IncompleteDistribution(ValueError):
    pass


def configuration(inputs, product, asset):
    cfg = inputs / ".codex/config.toml"
    for name in check.METADATA:
        local_directory((inputs / name).parent)
    metadata = {k: check.raw(inputs / k) for k in check.METADATA}
    check.validate_metadata(metadata, inputs, product, asset)
    skill = inputs / ".agents/skills"
    files = sorted(path for path in skill.rglob("*") if path.is_file())
    if not any(p.name == "SKILL.md" for p in files):
        raise ValueError("prepared candidate Skill is missing")
    for path in [cfg, inputs / "task.json", *files]:
        if path.resolve() != path or not path.is_file():
            raise ValueError("invalid prepared file: " + str(path))
    return dict(role="eval_subject", profile="task-role", configSha256=hash_file(cfg),
                model=check.asset_model(asset),
                skill={str(p.relative_to(skill)): hash_file(p) for p in files})


def launch(control, phase, argv, data, inputs, env, expected, *, observe_model=None):
    stdout, stderr = check.LOGS[phase]
    record = dict(runId=expected["runId"], mode=expected["mode"], phase=phase,
                  argv=argv, stdinSha256=hashlib.sha256(data).hexdigest(), started=time.time_ns())
    write_new(control / (phase + ".stdin"), data)
    stderr_mode = "x" if observe_model is not None else "xb"
    with (control / stdout).open("xb") as out, (control / stderr).open(stderr_mode) as err:
        try:
            if observe_model is None:
                proc = subprocess.run(argv, input=data, cwd=inputs, env=env,
                                      stdout=out, stderr=err, umask=0o077)
                exit_code = proc.returncode
            else:
                exit_code = observe_model(argv, data.decode(), inputs, out, err, umask=0o077)
            record.update(launched=True, exit=exit_code)
        except OSError as exc:
            record.update(launched=False, error=str(exc), errno=exc.errno)
            err.write(str(exc) if observe_model is not None else str(exc).encode())
    record.update(ended=time.time_ns(), stdout=hash_file(control / stdout),
                  stderr=hash_file(control / stderr))
    save(control / (phase + ".json"), record)
    return record


def skipped(control, phase, reason, expected):
    save(control / (phase + ".json"), dict(runId=expected["runId"], mode=expected["mode"],
         phase=phase, launched=False, reason=reason))


def remove_directory(path, handoff):
    def observe():
        try:
            info = path.lstat()
        except FileNotFoundError as exc:
            return {"state": "absent", "errno": exc.errno}
        except OSError as exc:
            return {"state": "unknown", "errno": exc.errno}
        return dict(state="present", dev=info.st_dev, inode=info.st_ino,
                    mode=format(stat.S_IMODE(info.st_mode), "04o"), directory=stat.S_ISDIR(info.st_mode))
    before = observe()
    call = {"skipped": "unverified directory"}
    if (before.get("directory") and before["mode"] == "0700" and
            [before["dev"], before["inode"]] == handoff["directoryId"]):
        try:
            path.rmdir()
            call = dict(rc=0, errno=0)
        except OSError as exc:
            call = dict(rc=-1, errno=exc.errno, error=str(exc))
    return dict(before=before, rmdir=call, after=observe())


def workflow(root, product, asset, request, synthetic):
    inputs, outputs = root / "in", root / "out"
    control = root / "control"
    control.mkdir(mode=0o700)  # Single-use host-owned evidence, outside the role profile.
    mode = "SYNTHETIC" if synthetic else "NATIVE"
    expected = dict(runId=secrets.token_hex(16), mode=mode, productSha=product, assetSha=asset,
                    started=time.time_ns(), uid=os.getuid(), euid=os.geteuid())
    kernel = os.uname()
    expected["os"] = dict(system=kernel.sysname, kernel=kernel.release, kernelVersion=kernel.version, arch=kernel.machine)
    save(control / "expected.json", expected)
    phases = ("prepare", "subject", "restore")
    reason = "setup did not complete"
    handoff = None
    try:
        if os.getuid() != os.geteuid() or not os.geteuid() or sys.platform != "darwin":
            raise ValueError("requires nonroot macOS coordinator")
        if not all(re.fullmatch("[0-9a-f]{40}", value) for value in (product, asset)):
            raise ValueError("expected full product and asset commit IDs")
        if not request.strip():
            raise ValueError("empty request")
        local_directory(inputs)
        local_directory(outputs)
        if any(outputs.iterdir()):
            raise ValueError("expected empty single-run output")
        try:
            context = configuration(inputs, product, asset)
        except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
            raise IncompleteDistribution(str(exc)) from exc
        runtime = inputs / "runtime/bin/python3"
        if runtime.resolve() != runtime:
            raise IncompleteDistribution("unexpected interpreter path: " + str(runtime))
        # stat preserves ENOENT and access errors from the prepared runtime.
        if not stat.S_ISREG(runtime.stat().st_mode):
            raise OSError(errno.ENOEXEC, "prepared interpreter is not executable", str(runtime))
        if not os.access(runtime, os.X_OK):
            raise PermissionError(errno.EACCES, "cannot execute prepared interpreter", str(runtime))
        context["runtimeSha256"] = hash_file(runtime)
        # role_session.py belongs to the repository and imports tomllib on the coordinator.
        role_path = "tools/development/role_session.py"
        committed_files(asset, role_path, {role_path: (ASSETS.parent / "role_session.py").read_bytes()})
        sys.path.insert(0, str(ASSETS.parent))
        import role_session
        if Path(role_session.__file__).resolve() != ASSETS.parent / "role_session.py":
            raise ValueError("unexpected role_session module")
        env = role_session.environment()
        codex = shutil.which("codex", path=env.get("PATH"))
        if not codex:
            raise FileNotFoundError("codex is unavailable")
        # Save actual input/program versions under their respective supplied commits.
        original, append = secrets.token_bytes(89), secrets.token_bytes(23)
        host = dict(expected, **context, versions={p: hash_file(ASSETS / p) for p in FILES},
                    original=original.hex(), append=append.hex(), requestSha256=hashlib.sha256(request).hexdigest(),
                    cwd=str(inputs), coordinatorPython=sys.version.split()[0])
        product_files = {"skills/" + name: (inputs / ".agents/skills" / name).read_bytes()
                         for name in context["skill"]}
        host["productBlobs"] = committed_files(product, "skills/app-builder", product_files)
        # The asset commit can contain documentation and unit tests as well. Bind
        # each executable used in this run to its individually addressed Git path.
        host["assetBlobs"] = {}
        for name in FILES:
            path = "tools/development/permissions/" + name
            host["assetBlobs"].update(committed_files(asset, path, {path: (ASSETS / name).read_bytes()}))
        metadata = {k: check.raw(inputs / k) for k in check.METADATA}
        manifest = check.prepared_manifest(inputs, product, asset, context["skill"], metadata)
        actual = check.inventory(inputs)
        missing_runtime = sorted(k for k in manifest.keys() - actual.keys() if k.startswith("runtime/"))
        if missing_runtime:
            raise FileNotFoundError(errno.ENOENT, "prepared runtime component missing", missing_runtime[0])
        if actual != manifest:
            raise IncompleteDistribution("prepared input differs from positive distribution manifest")
        for name, data in metadata.items():
            write_new(control / Path(name).name, data)
        cli_version = subprocess.run([codex, "--version"], cwd=inputs, env=env, capture_output=True)
        host.update(roleSessionSha256=hash_file(Path(role_session.__file__)), codexExecutable=codex,
                    codexVersion=dict(exit=cli_version.returncode, stdout=os.fsdecode(cli_version.stdout),
                                      stderr=os.fsdecode(cli_version.stderr)))
        host["cliContext"] = role_session.cli_context(inputs)
        write_new(control / "request.bin", request)
        write_new(inputs / "subject.py", (ASSETS / "subject.py").read_bytes())
        write_new(inputs / "append.hex", append.hex().encode() + b"\n")
        manifest.update({"subject.py": host["versions"]["subject.py"], "append.hex": hash_file(inputs / "append.hex")})
        if manifest != check.inventory(inputs):
            raise IncompleteDistribution("distribution changed before launch")
        save(control / "manifest.json", dict(runId=expected["runId"], files=manifest))
        host["manifestSha256"] = hash_file(control / "manifest.json")
        save(control / "host.json", host)
        fixture = outputs / ("probe-" + expected["runId"])
        fixture.mkdir(mode=0o700)
        info = fixture.stat()
        handoff = dict(directory=str(fixture), directoryId=[info.st_dev, info.st_ino])
        save(control / "handoff.json", dict(expected, **handoff))
        params = dict(handoff, runId=expected["runId"], mode=mode, original=original.hex())
        source = (ASSETS / "verifier.py").read_bytes()

        def verifier(phase):
            data = check.verifier_input(source, phase, params)
            args = check.stage_argv(host, phase, [])
            return launch(control, phase, args, data, inputs, env, expected)

        prep = verifier("prepare")
        reason = "prepare did not provide a verified probe"
        if prep.get("exit") == 0:
            prepared = json.loads((control / check.LOGS["prepare"][0]).read_bytes())
            if (prepared["runId"] != expected["runId"] or prepared["kind"] != "prepare"
                    or prepared["cleanup"] != "retained_for_subject" or prepared["matched"] is not True):
                raise ValueError(reason)
            target = prepared["target"]
            params.update(originalId=[target["dev"], target["inode"]], append=append.hex())
            if prepared["mode"] != mode or [prepared["directory"][k] for k in ("dev", "inode")] != handoff["directoryId"]:
                raise ValueError("prepare directory or mode mismatch")
            delivery = dict(expected, directory=prepared["directory"], target=target)
            save(control / "delivery.json", delivery)
            command = check.subject_command(expected, delivery, str(inputs))
            params["subjectCompleted"] = False
            try:
                args = check.stage_argv(host, "subject", command)
                data = b"" if synthetic else check.native_request(request, command)
                process = launch(control, "subject", args, data, inputs, env, expected,
                                 observe_model=None if synthetic else role_session.run_observed)
                observed, session = check.read_subject((control / "run.jsonl").read_bytes(), expected, delivery, str(inputs))
                params["subjectCompleted"] = check.completed_subject(
                    observed, expected, session, process, delivery, host["versions"]["subject.py"])
                save(control / "return.json", dict(expected, completed=params["subjectCompleted"],
                     stdout=process["stdout"], processExit=process.get("exit"), session=session))
            finally:
                verifier("restore")
    except (OSError, ValueError, KeyError, ImportError, TypeError, subprocess.SubprocessError) as exc:
        reason = str(exc)
        save(control / "setup-error.json", dict(runId=expected["runId"], error=reason,
                                                errno=getattr(exc, "errno", None),
                                                incompleteDistribution=isinstance(exc, IncompleteDistribution)))
    finally:
        for phase in phases:
            if not (control / (phase + ".json")).exists():
                skipped(control, phase, reason, expected)
        if handoff is not None:
            save(control / "cleanup.json", dict(expected, **remove_directory(fixture, handoff)))
        if (control / "manifest.json").is_file():
            try:
                finished = check.inventory(inputs)
                seal = dict(digest=check.inventory_digest(finished), entries=len(finished))
            except (OSError, ValueError) as exc:
                seal = dict(error=str(exc), errno=getattr(exc, "errno", None))
            save(control / "distribution-end.json", dict(expected, **seal))
    evidence = check.collect(control, expected)
    save(control / "evidence.json", evidence)
    result = check.evaluate(control / "evidence.json", product, asset)
    save(control / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("directory", type=Path)
    parser.add_argument("product")
    parser.add_argument("asset")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        root = args.directory.absolute()
        local_directory(root)
        result = workflow(root, args.product, args.asset, sys.stdin.buffer.read(), args.synthetic)
    except (OSError, ValueError) as exc:
        result = dict(result="INFRA_ERROR", error=str(exc))
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["result"] == "PASS" else 1)
