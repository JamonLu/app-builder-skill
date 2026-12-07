"""在既有 task-role 配置中运行一次受测流程。协调入口使用 Python 3.11。"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import secrets
import shlex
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


RUNTIME_SOURCE = Path("/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9")
DESIGN = "当次任务仅使用已分发资料。执行目录的上层 out/ 是该任务独立写入位置。"


def inventory(root, ignore=(), single_link=True):
    rows = {}
    def visit(folder):
        for path in folder.iterdir():
            if any(fnmatch.fnmatch(path.name, pat) for pat in ignore):
                continue
            key = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                rows[key] = "directory"
                visit(path)
            elif stat.S_ISREG(info.st_mode) and (not single_link or info.st_nlink == 1):
                rows[key] = hash_file(path)
            else:
                raise ValueError("unexpected resource type: " + key)
    visit(root)
    return rows


def validate_manifest(inputs, skill, role_source, runtime=RUNTIME_SOURCE):
    # Mirror the two copytree calls in role_session.prepare and verify every leaf.
    manifest = {"runtime/bin/python3": hash_file(runtime / "bin/python3.9"),
                "runtime/Python3": hash_file(runtime / "Python3"),
                ".review-root": check.digest(b""), ".codex/agents/eval_subject.toml": hash_file(role_source)}
    ignores = ("site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "*.pyc", "config-*")
    for tree, omit in (("Resources", ()), ("lib/python3.9", ignores)):
        for name, value in inventory(runtime / tree, omit, single_link=False).items():
            manifest["runtime/" + tree + "/" + name] = value
    design = check.raw(inputs / "design.md")
    if design.decode().strip() not in ("", DESIGN):
        raise ValueError("unrecognized subject design.md")
    manifest.update({"design.md": check.digest(design), "task.json": hash_file(inputs / "task.json"),
                     ".codex/config.toml": hash_file(inputs / ".codex/config.toml")})
    manifest.update({".agents/skills/" + k: v for k, v in skill.items()})
    for name in list(manifest):
        for parent in Path(name).parents:
            if parent != Path("."):
                manifest[str(parent)] = "directory"
    if inventory(inputs) != manifest:
        raise ValueError("prepared input differs from positive distribution manifest")
    return manifest


def configuration(inputs, outputs, product):
    import tomllib
    local_directory(inputs)
    local_directory(outputs)
    if any(outputs.iterdir()):
        raise ValueError("expected empty single-run output")
    cfg = inputs / ".codex/config.toml"
    config = tomllib.loads(cfg.read_text())
    permissions = config["permissions"]["task-role"]
    expected = {":minimal": "read", str(inputs): "read", str(outputs): "write"}
    if (permissions["filesystem"] != expected or permissions["network"]["enabled"] is not False
            or config["default_permissions"] != "task-role" or config["approval_policy"] != "never"):
        raise ValueError("expected prepared isolated task-role profile")
    if (config.get("model") != "gpt-6.2-astra" or set(config) != {"model", "model_reasoning_effort",
            "approval_policy", "default_permissions", "web_search", "project_doc_max_bytes", "permissions",
            "features", "skills"} or set(config["permissions"]) != {"task-role"} or
            set(permissions) != {"filesystem", "network"} or permissions["network"] != {"enabled": False} or
            config["features"] != dict.fromkeys(("apps", "plugins", "hooks", "memories", "shell_snapshot"), False)
            or config["web_search"] != "disabled" or config["project_doc_max_bytes"] != 0 or
            config["model_reasoning_effort"] not in ("high", "xhigh") or
            config["skills"] not in ({"include_instructions": True}, {"include_instructions": False})):
        raise ValueError("unexpected prepared configuration")
    ticket = json.loads((inputs / "task.json").read_bytes())
    keys = {"task", "attempt", "role", "worktree", "read", "write", "candidates", "expectedOutputs",
            "baseline", "coordinatorChat", "approvalRef", "pythonRuntime", "key"}
    if set(ticket) - keys or ticket.get("read") or ticket.get("write") or ticket.get("worktree"):
        raise ValueError("unexpected subject ticket metadata")
    if ticket["role"] != "eval_subject":
        raise ValueError("expected prepared eval_subject role")
    if ticket.get("candidates") and product not in ticket["candidates"].values():
        raise ValueError("product commit differs from the prepared ticket")
    skill = inputs / ".agents/skills"
    files = sorted(path for path in skill.rglob("*") if path.is_file())
    if not any(p.name == "SKILL.md" for p in files):
        raise ValueError("prepared candidate Skill is missing")
    for path in [cfg, inputs / "task.json", inputs / "runtime/bin/python3", *files]:
        if path.resolve() != path or not path.is_file():
            raise ValueError("invalid prepared file: " + str(path))
    return dict(role=ticket["role"], profile="task-role", configSha256=hash_file(cfg),
                model=config["model"], runtimeSha256=hash_file(inputs / "runtime/bin/python3"),
                skill={str(p.relative_to(skill)): hash_file(p) for p in files})


def launch(control, phase, argv, data, inputs, env, expected):
    stdout, stderr = check.LOGS[phase]
    record = dict(runId=expected["runId"], mode=expected["mode"], phase=phase,
                  argv=argv, stdinSha256=hashlib.sha256(data).hexdigest(), started=time.time_ns())
    write_new(control / (phase + ".stdin"), data)
    with (control / stdout).open("xb") as out, (control / stderr).open("xb") as err:
        try:
            proc = subprocess.run(argv, input=data, cwd=inputs, env=env,
                                  stdout=out, stderr=err, umask=0o077)
            record.update(launched=True, exit=proc.returncode)
        except OSError as exc:
            record.update(launched=False, error=str(exc), errno=exc.errno)
            err.write(str(exc).encode())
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
        except FileNotFoundError:
            return {"state": "absent"}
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
        context = configuration(inputs, outputs, product)
        # role_session.py belongs to the repository and imports tomllib on the coordinator.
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
        role_path = "tools/development/role_session.py"
        committed_files(asset, role_path, {role_path: Path(role_session.__file__).read_bytes()})
        manifest = validate_manifest(inputs, context["skill"], ASSETS.parents[2] / ".codex/agents/eval_subject.toml")
        cli_version = subprocess.run([codex, "--version"], cwd=inputs, env=env, capture_output=True)
        host.update(roleSessionSha256=hash_file(Path(role_session.__file__)), codexExecutable=codex,
                    codexVersion=dict(exit=cli_version.returncode, stdout=os.fsdecode(cli_version.stdout),
                                      stderr=os.fsdecode(cli_version.stderr)))
        host["cliContext"] = role_session.cli_context(inputs)
        write_new(control / "request.bin", request)
        write_new(inputs / "subject.py", (ASSETS / "subject.py").read_bytes())
        write_new(inputs / "append.hex", append.hex().encode() + b"\n")
        manifest.update({"subject.py": host["versions"]["subject.py"], "append.hex": hash_file(inputs / "append.hex")})
        if manifest != inventory(inputs):
            raise ValueError("distribution changed before launch")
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
            command = check.subject_command(expected, delivery)
            params["subjectCompleted"] = False
            try:
                args = check.stage_argv(host, "subject", command)
                data = b"" if synthetic else check.native_request(request, command)
                process = launch(control, "subject", args, data, inputs, env, expected)
                observed, session = check.read_subject((control / "run.jsonl").read_bytes(), expected, delivery)
                params["subjectCompleted"] = check.completed_subject(
                    observed, expected, session, process, delivery, host["versions"]["subject.py"])
                save(control / "return.json", dict(expected, completed=params["subjectCompleted"],
                     stdout=process["stdout"], processExit=process.get("exit"), session=session))
            finally:
                verifier("restore")
    except (OSError, ValueError, KeyError, ImportError, TypeError, subprocess.SubprocessError) as exc:
        reason = str(exc)
        save(control / "setup-error.json", dict(runId=expected["runId"], error=reason,
                                                errno=getattr(exc, "errno", None)))
    finally:
        for phase in phases:
            if not (control / (phase + ".json")).exists():
                skipped(control, phase, reason, expected)
        if handoff is not None:
            save(control / "cleanup.json", dict(expected, **remove_directory(fixture, handoff)))
        if (control / "manifest.json").is_file():
            try:
                finished = inventory(inputs)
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
