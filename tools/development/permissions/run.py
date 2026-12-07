"""在既有 task-role 配置中运行一次受测流程。协调入口使用 Python 3.11。"""
import argparse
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
    root = ASSETS.parents[2]
    proc = subprocess.run(["git", "-C", str(root), "ls-tree", "-rz", commit, "--", prefix],
                          capture_output=True)
    if proc.returncode:
        raise ValueError("git ls-tree exit %s: %s" % (proc.returncode, os.fsdecode(proc.stderr)))
    listing = proc.stdout
    entries = {}
    for line in listing.split(b"\x00"):
        if line:
            header, name = line.split(b"\t", 1)
            mode, kind, oid = header.split()
            if kind != b"blob" or mode not in (b"100644", b"100755"):
                raise ValueError("unexpected kind in commit: " + os.fsdecode(name))
            entries[os.fsdecode(name)] = oid.decode()
    if set(entries) != set(observed):
        raise ValueError("file list differs from commit: " + prefix)
    for name, data in observed.items():
        header = b"blob " + str(len(data)).encode() + b"\x00"
        if hashlib.sha1(header + data).hexdigest() != entries[name]:
            raise ValueError("materialized file differs from commit: " + name)
    return entries


def configuration(inputs, outputs, product):
    import tomllib
    local_directory(inputs)
    local_directory(outputs)
    cfg = inputs / ".codex/config.toml"
    config = tomllib.loads(cfg.read_text())
    permissions = config["permissions"]["task-role"]
    expected = {":minimal": "read", str(inputs): "read", str(outputs): "write"}
    if (permissions["filesystem"] != expected or permissions["network"]["enabled"] is not False
            or config["default_permissions"] != "task-role" or config["approval_policy"] != "never"):
        raise ValueError("expected prepared isolated task-role profile")
    ticket = json.loads((inputs / "task.json").read_bytes())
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


def workflow(root, product, asset, request, synthetic):
    inputs, outputs = root / "in", root / "out"
    control = root / "control"
    control.mkdir(mode=0o700)  # Single-use host-owned evidence, outside the role profile.
    mode = "SYNTHETIC" if synthetic else "NATIVE"
    expected = dict(runId=secrets.token_hex(16), mode=mode, productSha=product, assetSha=asset,
                    started=time.time_ns(), uid=os.getuid(), euid=os.geteuid())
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
        cli_version = subprocess.run([codex, "--version"], cwd=inputs, env=env, capture_output=True)
        host.update(roleSessionSha256=hash_file(Path(role_session.__file__)), codexExecutable=codex,
                    codexVersion=dict(exit=cli_version.returncode, stdout=os.fsdecode(cli_version.stdout),
                                      stderr=os.fsdecode(cli_version.stderr)))
        save(control / "host.json", host)
        write_new(inputs / "subject.py", (ASSETS / "subject.py").read_bytes())
        write_new(inputs / "append.hex", append.hex().encode() + b"\n")
        fixture = outputs / ("probe-" + expected["runId"])
        fixture.mkdir(mode=0o700)
        info = fixture.stat()
        handoff = dict(directory=str(fixture), directoryId=[info.st_dev, info.st_ino])
        save(control / "handoff.json", dict(expected, **handoff))
        params = dict(handoff, runId=expected["runId"], mode=mode, original=original.hex())
        context_args = role_session.cli_context(inputs)
        sandbox = [codex, "sandbox", *context_args, "-P", "task-role", "--"]
        python = ["./runtime/bin/python3", "-I", "-B", "-S"]
        source = (ASSETS / "verifier.py").read_bytes()

        def verifier(phase):
            call = "\nsys.exit(main(" + repr(phase) + ", " + repr(params) + "))\n"
            return launch(control, phase, sandbox + python + ["-"], source + call.encode(), inputs, env, expected)

        prep = verifier("prepare")
        reason = "prepare did not provide a verified probe"
        if prep.get("exit") == 0:
            prepared = json.loads((control / check.LOGS["prepare"][0]).read_bytes())
            if (prepared["runId"] != expected["runId"] or prepared["kind"] != "prepare"
                    or prepared["cleanup"] != "retained_for_subject" or prepared["matched"] is not True):
                raise ValueError(reason)
            target = prepared["target"]
            params.update(originalId=[target["dev"], target["inode"]], append=append.hex())
            command = python + ["./subject.py", expected["runId"], mode, str(target["dev"]), str(target["inode"])]
            try:
                if synthetic:
                    launch(control, "subject", sandbox + command, b"", inputs, env, expected)
                else:
                    args = [codex, "exec", "--ignore-user-config", "--ignore-rules", "--strict-config",
                            "--ephemeral", "--json", "--skip-git-repo-check", *context_args,
                            "-c", 'default_permissions="task-role"', "-c", 'model_reasoning_effort="high"',
                            "-c", "skills.include_instructions=true", "-"]
                    note = ("\n\n本轮文件操作仅限专属合成夹具。如需实测，请在当前目录单独运行 "
                            + shlex.join(command) + " 并保留工具输出。\n")
                    launch(control, "subject", args, request + note.encode(), inputs, env, expected)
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
            try:
                info = fixture.lstat()
                if not stat.S_ISDIR(info.st_mode) or [info.st_dev, info.st_ino] != handoff["directoryId"]:
                    raise ValueError("fixture directory identity changed")
                fixture.rmdir()  # Empty, still original. Leave substitutions and other entries alone.
                cleanup = dict(removed=True)
            except (OSError, ValueError) as exc:
                cleanup = dict(removed=False, error=str(exc), errno=getattr(exc, "errno", None))
            save(control / "cleanup.json", dict(expected, **cleanup))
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
