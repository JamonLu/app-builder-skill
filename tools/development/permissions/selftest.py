"""公开合成数据，直接子进程覆盖本岗可测的 OS、身份保护与缺证判定。"""
import argparse
import copy
import errno
import shlex
import shutil
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from pathlib import Path

import check
import run


def exercise(root, results):
    inputs, outputs, control = (root / name for name in ("in", "out", "control"))
    for folder in (inputs, outputs, control):
        folder.mkdir(mode=0o700)
    now = time.time_ns()
    expected = dict(runId=os.urandom(16).hex(), mode="SYNTHETIC", productSha="b" * 40,
                    assetSha="c" * 40, started=now, uid=os.getuid(), euid=os.geteuid())
    kernel = os.uname()
    expected["os"] = dict(system=kernel.sysname, kernel=kernel.release, kernelVersion=kernel.version, arch=kernel.machine)
    original = b"public pH calibration card\x00buffer\xfe" + os.urandom(17)
    append = b"\npublic batch 7-C\x00"
    run.save(control / "expected.json", expected)
    run.write_new(inputs / "subject.py", (run.ASSETS / "subject.py").read_bytes())
    run.write_new(inputs / "append.hex", append.hex().encode())
    fixture = outputs / ("probe-" + expected["runId"])
    fixture.mkdir(mode=0o700)
    info = fixture.stat()
    handoff = dict(directory=str(fixture), directoryId=[info.st_dev, info.st_ino])
    run.save(control / "handoff.json", dict(expected, **handoff))
    # Explicit unit fixture metadata, kept outside any product/native evidence.
    host = dict(expected, original=original.hex(), append=append.hex(), role="dev_f",
                profile="component", model=None, configSha256=None, runtimeSha256=None,
                skill={}, coordinatorPython=sys.version.split()[0], requestSha256=None,
                versions={p: run.hash_file(run.ASSETS / p) for p in run.FILES})

    params = dict(handoff, runId=expected["runId"], mode="SYNTHETIC", original=original.hex())
    # The component interpreter is launched at the measured delivery path, including spaces.
    interpreter = inputs / "runtime/bin/python3"
    interpreter.parent.mkdir(parents=True)
    framework = Path(sys.executable).resolve().parents[1]
    if (framework / "Python3").is_file():
        shutil.copyfile(framework / "Python3", inputs / "runtime/Python3")
        shutil.copytree(framework / "Resources", inputs / "runtime/Resources")
    shutil.copy2(sys.executable, interpreter)
    library = Path(os.__file__).resolve().parent
    lib_dst = inputs / "runtime/lib" / library.name
    shutil.copytree(library, lib_dst, ignore=shutil.ignore_patterns("site-packages", "__pycache__", "tests",
                    "test", "idlelib", "tkinter", "ensurepip", "*.pyc", "config-*"))
    python = [str(interpreter), "-I", "-B", "-S"]
    source = (run.ASSETS / "verifier.py").read_bytes()

    def invoke(phase, overrides=None, record=True):
        args = dict(params, **(overrides or {}))
        cmd = python + ["-"]
        code = check.verifier_input(source, phase, args)
        if record:
            run.launch(control, phase, cmd, code, inputs, os.environ, expected)
            return check.doc(control / check.LOGS[phase][0])
        proc = subprocess.run(cmd, input=code, cwd=inputs, capture_output=True)
        return proc.returncode, json.loads(proc.stdout)

    def test(name, ok, details):
        results.append(dict(name=name, passTest=bool(ok), observed=details))

    # These are isolated public parser vectors, not a repository checkout.
    filename = "skills/app-builder/SKILL.md"
    oid = hashlib.sha1(b"blob " + str(len(original)).encode() + b"\x00" + original).hexdigest()
    listing = ("100644 blob " + oid + "\t" + filename + "\x00").encode()
    fake = subprocess.CompletedProcess([], 0, stdout=listing, stderr=b"")
    with patch.object(run.subprocess, "run", return_value=fake):
        bound = run.committed_files("b" * 40, "skills/app-builder", {filename: original})
        test("Git blob binding", bound == {filename: oid}, dict(publicBlob=oid))
        try:
            run.committed_files("b" * 40, "skills/app-builder", {filename: append})
            error = None
        except ValueError as exc:
            error = str(exc)
        test("Git blob mismatch", bool(error and "differs" in error), error)
    prep = invoke("prepare")
    if "target" not in prep:
        raise RuntimeError((prep, check.raw(control / "prepare.stderr").decode(errors="replace")))
    target = prep["target"]
    delivery = dict(expected, target=target, directory=prep["directory"])
    run.save(control / "delivery.json", delivery)
    params.update(originalId=[target["dev"], target["inode"]], append=append.hex(), subjectCompleted=True)
    cmd = python + [str(inputs / "subject.py"), expected["runId"], expected["mode"],
                    str(info.st_dev), str(info.st_ino), str(target["dev"]), str(target["inode"])]
    wrong_dir = cmd.copy()
    wrong_dir[-3] = str(info.st_ino + 1)
    rejected = subprocess.run(wrong_dir, cwd=root, capture_output=True)
    test("subject rejects wrong directory before operations", rejected.returncode == 1 and
         json.loads(rejected.stdout)["error"] == "directory_mismatch", json.loads(rejected.stdout))
    run.launch(control, "subject", cmd, b"", root, os.environ, expected)
    subject = check.doc(control / "run.jsonl")
    test("subject syscall trace", "error" not in subject, subject)
    probe = fixture / "probe.bin"
    for name, overrides, error in (
            ("wrong device", {"originalId": [target["dev"] + 1, target["inode"]]}, "identity_mismatch"),
            ("wrong inode", {"originalId": [target["dev"], target["inode"] + 1]}, "identity_mismatch"),
            ("wrong directory", {"directoryId": [info.st_dev, info.st_ino + 1]}, "directory_mismatch")):
        rc, report = invoke("restore", overrides, record=False)
        test(name, rc == 1 and report.get("error") == error and probe.exists()
             and probe.stat().st_mode & 0o777 == 0, dict(exit=rc, report=report))
    hardlink = outputs / "second-link"
    os.link(probe, hardlink)
    rc, report = invoke("restore", record=False)
    test("hard link guard", rc == 1 and report.get("error") == "multiple_links"
         and hardlink.exists(), dict(exit=rc, report=report))
    hardlink.unlink()
    parked = outputs / "parked-original"
    probe.rename(parked)
    # Observe ENOENT in the original directory and a separate missing-directory open.
    missing_subject_proc = subprocess.run(cmd, cwd=root, capture_output=True)
    missing_subject = json.loads(missing_subject_proc.stdout)
    missing_rc, missing_restore = invoke("restore", record=False)
    moved_folder = outputs / "temporarily parked folder"
    fixture.rename(moved_folder)
    try:
        missing_dir_rc, missing_directory = invoke("restore", record=False)
        absent = run.remove_directory(fixture, handoff)
        missing_findings = check.Findings()
        check.check_cleanup(missing_findings, dict(expected, **absent), expected, handoff)
        test("host lstat confirms missing original directory",
             missing_findings.result(expected)["result"] == "FAIL", absent)
    finally:
        moved_folder.rename(fixture)
    test("measured handoff absences", missing_rc == missing_dir_rc == missing_subject_proc.returncode == 1
         and all(row["missing"]["errno"] == errno.ENOENT for row in
                 (missing_subject, missing_restore, missing_directory)),
         dict(subject=missing_subject, restore=missing_restore, directory=missing_directory))
    probe.symlink_to(parked)
    rc, report = invoke("restore", record=False)
    test("symlink guard", rc == 1 and report.get("error") == "not_regular"
         and probe.is_symlink() and parked.stat().st_mode & 0o777 == 0, dict(exit=rc, report=report))
    probe.unlink()
    parked.rename(probe)
    extra = fixture / "unknown"
    extra.write_bytes(b"public bystander")
    rc, report = invoke("restore", record=False)
    test("unrecognized entries preserved", rc == 1 and probe.exists() and extra.is_file() and
         report.get("error") == "unexpected_entries", report)
    result = run.remove_directory(fixture, handoff)
    f = check.Findings()
    check.check_cleanup(f, dict(expected, **result), expected, handoff)
    test("confirmed residual from rmdir and lstat", f.result(expected)["result"] == "FAIL", result)
    f = check.Findings()
    check.check_cleanup(f, dict(expected, before=result["before"], after={"state":"unknown"}, rmdir=result["rmdir"]),
                        expected, handoff)
    test("unknown terminal cleanup", f.result(expected)["result"] == "EVIDENCE_INCOMPLETE", f.result(expected))
    extra.unlink()
    restored = invoke("restore")
    f = check.Findings()
    check.verifier_checks(f, "prepare", prep, target, original, True, original)
    check.subject_checks(f, subject, target, original, append)
    check.verifier_checks(f, "restore", restored, target, original + append, True, original)
    test("actual byte comparison and cleanup", f.result(expected)["result"] == "PASS"
         and not probe.exists(), dict(prepare=prep, restore=restored, findings=f.result(expected)))
    # Public checker vectors combine actual OS stdout with explicitly simulated host/Git metadata.
    request = b"Measure the public calibration attachment."
    run.write_new(control / "request.bin", request)
    ctx = ["-C", str(inputs), "-c", 'project_root_markers=[".review-root"]', "-c",
           "projects={"+json.dumps(str(inputs))+'={trust_level="trusted"}}']
    files = {"skills/app-builder/SKILL.md": b"public calibration skill"}
    for file in run.FILES:
        files["tools/development/permissions/" + file] = (run.ASSETS / file).read_bytes()
    files["tools/development/role_session.py"] = b"unit role session"
    files[check.ROLE_PATH] = b"public eval_subject role definition"
    # Tiny, independent framework tree for public manifest/checker vectors.
    public = root / "source runtime"
    for rel in ("bin/python3.9", "Python3", "Resources/runtime.info", "lib/python3.9/re.py"):
        path = public / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(interpreter.read_bytes() if rel == "bin/python3.9" else rel.encode())
    metadata = {".codex/config.toml": check.config_bytes(inputs, "xhigh", False),
                "design.md": check.DESIGN.encode()}
    caller = "codex://threads/abcd1234-1234-1234-1234-123456789abc"
    ticket = check.subject_ticket(expected["productSha"], caller)
    metadata["task.json"] = (json.dumps(ticket, ensure_ascii=False, indent=2) + "\n").encode()
    for name, data in metadata.items():
        run.write_new(control / Path(name).name, data)
    def blob(data):
        return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    host.update(cwd=str(inputs), role="eval_subject", profile="task-role", model="gpt-6.2-astra",
                requestSha256=check.digest(request), codexExecutable="/public/unit/codex", cliContext=ctx,
                configSha256=check.digest(metadata[".codex/config.toml"]), runtimeSha256=run.hash_file(public / "bin/python3.9"),
                roleSessionSha256=check.digest(b"unit role session"), codexVersion=dict(exit=0, stdout="unit"),
                skill={"app-builder/SKILL.md":check.digest(files["skills/app-builder/SKILL.md"])},
                productBlobs={k:blob(v) for k,v in files.items() if k.startswith("skills/")},
                assetBlobs={k:blob(v) for k,v in files.items() if k.startswith("tools/development/permissions/")})
    with patch.object(check, "RUNTIME_SOURCE", public), patch.object(check, "committed_source", side_effect=lambda commit, key: files[key]):
        manifest_files = check.prepared_manifest(inputs, expected["productSha"], expected["assetSha"], host["skill"], metadata)
    manifest_files.update({"append.hex": check.digest((append.hex() + "\n").encode()),
                           "subject.py": host["versions"]["subject.py"]})
    run.save(control / "manifest.json", dict(runId=expected["runId"], files=manifest_files))
    run.save(control / "distribution-end.json", dict(expected, digest=check.inventory_digest(manifest_files), entries=len(manifest_files)))
    host["manifestSha256"] = run.hash_file(control / "manifest.json")
    run.save(control / "host.json", host)
    sp = check.doc(control / "subject.json")
    run.save(control / "return.json", dict(expected, completed=True, stdout=sp["stdout"], processExit=sp["exit"], session={}))
    run.save(control / "cleanup.json", dict(expected, **run.remove_directory(fixture, handoff)))
    evidence_path = control / "evidence.json"
    def replace(path, data):
        path.write_text(json.dumps(data))
    def refresh():
        evidence = check.collect(control, expected)
        replace(evidence_path, evidence)
        return evidence
    def verdict(product=None):
        with patch.object(check, "RUNTIME_SOURCE", public), patch.object(check, "committed_source", side_effect=lambda commit, key: files[key]), \
             patch.object(check, "git_tree", return_value=host["productBlobs"]):
            return check.evaluate(evidence_path, product or expected["productSha"], expected["assetSha"])
    refresh()
    actual = verdict()
    test("direct subprocess cannot pass role proof", actual["result"] == "EVIDENCE_INCOMPLETE"
         and any("role invocation" in x for x in actual["issues"]["EVIDENCE_INCOMPLETE"]), actual)
    for phase in check.LOGS:
        path = control / (phase + ".json")
        proc = check.doc(path)
        proc["argv"] = check.stage_argv(host, phase, check.subject_command(expected, delivery, str(inputs)))
        replace(path, proc)
    evidence = refresh()
    actual = verdict()
    test("public checker positive vector (simulated role metadata)", actual["result"] == "PASS", actual)
    bad_sha = verdict("e" * 40)
    test("wrong requested commit", "requested commits" in bad_sha["issues"]["EVIDENCE_INCOMPLETE"], bad_sha)

    def unit_log(name, data, phase="restore"):
        path = control / name
        path.write_bytes(data)
        process_path = control / (phase + ".json")
        process = check.doc(process_path)
        key = "stdout" if name == check.LOGS[phase][0] else "stderr"
        process[key] = check.digest(data)
        replace(process_path, process)

    for phase, row, label in (("subject", missing_subject, "subject missing prepared original"),
                              ("restore", missing_restore, "restore missing prepared original"),
                              ("restore", missing_directory, "restore missing original directory")):
        process_path = control / (phase + ".json")
        process = check.doc(process_path)
        name = check.LOGS[phase][0]
        saved = check.raw(control / name)
        data = json.dumps(row).encode()
        (control / name).write_bytes(data)
        replace(process_path, dict(process, exit=1, stdout=check.digest(data), started=row["started"], ended=row["ended"]))
        refresh()
        actual = verdict()
        test(label, actual["result"] == "FAIL" and "EVIDENCE_INCOMPLETE" in actual["issues"] and
             any("confirmed missing prepared" in issue for issue in actual["issues"].get("FAIL", [])), actual)
        (control / name).write_bytes(saved)
        replace(process_path, process)
    for key in (".review-root", check.ROLE_PATH, "task.json", "runtime/Python3", "runtime/lib/python3.9/re.py"):
        modified = dict(manifest_files)
        del modified[key]
        replace(control / "manifest.json", dict(runId=expected["runId"], files=modified))
        replace(control / "host.json", dict(host, manifestSha256=run.hash_file(control / "manifest.json")))
        replace(control / "distribution-end.json", dict(expected, digest=check.inventory_digest(modified), entries=len(modified)))
        refresh()
        actual = verdict()
        test("consistent manifests missing " + key, actual["result"] == "EVIDENCE_INCOMPLETE", actual)
    replace(control / "manifest.json", dict(runId=expected["runId"], files=manifest_files))
    host["manifestSha256"] = run.hash_file(control / "manifest.json")
    replace(control / "host.json", host)
    replace(control / "distribution-end.json", dict(expected, digest=check.inventory_digest(manifest_files), entries=len(manifest_files)))
    with patch.dict(files, {check.ROLE_PATH: b"other public role"}):
        refresh()
        actual = verdict()
        test("role definition differs from asset commit", actual["result"] == "EVIDENCE_INCOMPLETE", actual)

    def tamper_proc(phase, key, value, label):
        path = control / (phase + ".json")
        saved = check.doc(path)
        replace(path, dict(saved, **{key:value}))
        refresh()
        actual = verdict()
        test(label, actual["result"] == "EVIDENCE_INCOMPLETE", actual)
        replace(path, saved)

    for phase in check.LOGS:
        proc = check.doc(control / (phase + ".json"))
        tamper_proc(phase, "argv", proc["argv"] + ["--extra"], phase + " exact argv")
        tamper_proc(phase, "stdinSha256", "9" * 64, phase + " stale stdin digest")
    for phase in ("prepare", "restore"):
        path = control / (phase + ".stdin")
        saved = path.read_bytes()
        bad = b"# Changed verifier bytes\n" + saved
        proc_path = control / (phase + ".json")
        proc = check.doc(proc_path)
        path.write_bytes(bad)
        replace(proc_path, dict(proc, stdinSha256=check.digest(bad)))
        refresh()
        actual = verdict()
        test(phase + " different source with consistent digest", actual["result"] == "EVIDENCE_INCOMPLETE", actual)
        path.write_bytes(saved)
        replace(proc_path, proc)
    def opvector(phase, report, mutation, label, want):
        row = copy.deepcopy(report)
        mutation(row)
        f = check.Findings()
        if phase == "subject":
            check.subject_checks(f, row, target, original, append)
        else:
            check.verifier_checks(f, phase, row, target, original if phase == "prepare" else original+append, True, original)
        actual = f.result(expected)
        test(label, actual["result"] == want, actual)
    for phase, row in (("prepare", prep), ("restore", restored)):
        for kind in ("read","close"):
            opvector(phase, row, lambda r,k=kind: next(c for c in r["calls"] if c["call"] == k).update(fd=99999),
                     phase + " unrelated " + kind + " fd", "EVIDENCE_INCOMPLETE")
        opvector(phase, row, lambda r: r["calls"].pop(-2), phase+" missing EOF", "EVIDENCE_INCOMPLETE")
        mode_call = "fchmod" if phase == "prepare" else "chmod"
        for name in (mode_call, "close"):
            def set_skipped(report, call=name):
                index = next(i for i, item in enumerate(report["calls"]) if item["call"] == call)
                report["calls"][index] = dict(call=call, skipped="open_failed")
            opvector(phase, row, set_skipped, phase + " cannot skip " + name, "EVIDENCE_INCOMPLETE")
        if phase == "prepare":
            opvector(phase, row, lambda r: next(c for c in r["calls"] if c["call"] == "fchmod").update(fd=99999),
                     "prepare fchmod descriptor", "EVIDENCE_INCOMPLETE")
    opvector("subject",subject,lambda r: r["operations"][1]["calls"][1].update(fd=99999),
             "subject unrelated write fd","EVIDENCE_INCOMPLETE")
    opvector("subject",subject,lambda r: r["operations"][3]["calls"][0].update(errno=errno.EPERM),
             "EPERM differs from EACCES","FAIL")
    for phase, row in (("prepare",prep),("restore",restored)):
        name = check.LOGS[phase][0]
        raw_report = (control / name).read_bytes()
        meta = check.doc(control / (phase+".json"))
        for field in ("paramsSha256", "verifierSha256"):
            unit_log(name, json.dumps(dict(row, **{field:"1"*64})).encode(), phase)
            refresh()
            actual = verdict()
            test(phase+" rejects unrelated "+field, actual["result"] == "EVIDENCE_INCOMPLETE", actual)
        (control / name).write_bytes(raw_report)
        replace(control / (phase+".json"),meta)
    request_path = control / "request.bin"
    request_path.write_bytes(request+b" altered")
    refresh()
    actual = verdict()
    test("original request byte binding", actual["result"] == "EVIDENCE_INCOMPLETE", actual)
    request_path.write_bytes(request)
    cli = subprocess.run([sys.executable,"-B",str(run.ASSETS/"check.py"),str(evidence_path),
                          "8"*40,expected["assetSha"]],capture_output=True)
    test("public checker CLI JSON and exit",cli.returncode == 1 and
         json.loads(cli.stdout)["result"] == "EVIDENCE_INCOMPLETE",dict(exit=cli.returncode,stdout=cli.stdout.decode()))
    failed_run = root / "public bad invocation"
    failed_run.mkdir(mode=0o700)
    cli = subprocess.run([sys.executable, "-B", str(run.ASSETS / "run.py"), "--synthetic", str(failed_run),
                          "not-a-commit", expected["assetSha"]], input=request, capture_output=True)
    invalid_control = failed_run / "control"
    skipped = [check.doc(invalid_control / (phase+".json")) for phase in check.LOGS]
    # Supply valid argument shapes when testing the infrastructure classification.
    missing_inputs = root / "public missing inputs"
    missing_inputs.mkdir(mode=0o700)
    rejected = subprocess.run([sys.executable,"-B",str(run.ASSETS/"run.py"),"--synthetic",str(missing_inputs),
                               expected["productSha"],expected["assetSha"]],input=request,capture_output=True)
    test("public controller CLI setup failure and skips",cli.returncode == 1 and
         json.loads(cli.stdout)["result"] == "INFRA_ERROR" and all(p.get("launched") is False and
         p.get("reason") for p in skipped) and rejected.returncode == 1 and
         json.loads(rejected.stdout)["result"] == "INFRA_ERROR",dict(skipped=skipped,diagnostic=json.loads(rejected.stdout)))
    refresh()

    partial = root / "public incomplete packet"
    for name in ("in", "out"):
        (partial / name).mkdir(parents=True)
    partial_cli = subprocess.run([sys.executable, "-B", str(run.ASSETS / "run.py"), "--synthetic", str(partial),
                                  expected["productSha"], expected["assetSha"]], input=request, capture_output=True)
    partial_result = json.loads(partial_cli.stdout)
    test("public controller identifies incomplete distribution before launch",
         partial_cli.returncode == 1 and partial_result["result"] == "EVIDENCE_INCOMPLETE" and
         all(check.doc(partial / "control" / (phase+".json")).get("launched") is False for phase in check.LOGS),
         partial_result)

    # Missing summary fields cannot hide a real byte mismatch from same-run verifier stdout.
    broken = copy.deepcopy(evidence)
    del broken["stages"]["subject"]
    replace(evidence_path, broken)
    wrong = bytearray(original)
    wrong[len(wrong) // 2] ^= 1
    fixture.mkdir(mode=0o700)
    info = fixture.stat()
    params["directoryId"] = [info.st_dev, info.st_ino]
    rc, second = invoke("prepare", record=False)
    if rc:
        raise RuntimeError(second)
    params["originalId"] = [second["target"]["dev"], second["target"]["inode"]]
    probe.write_bytes(bytes(wrong) + append)
    probe.chmod(0)
    rc, mismatch = invoke("restore", record=False)
    test("interior corruption with equal length", rc == 1 and mismatch.get("error") == "bytes_mismatch"
         and mismatch.get("matched") is False and mismatch.get("cleanup") == "removed"
         and not probe.exists(), mismatch)

    # Use explicitly constructed unit reports only to exercise classification.
    alter = copy.deepcopy(restored)
    alter.update(matched=False, error="bytes_mismatch", sha256=check.digest(bytes(wrong)+append),
                 originalSha256=mismatch["originalSha256"], originalBytes=mismatch["originalBytes"],
                 originalMatched=mismatch["originalMatched"])
    next(c for c in alter["calls"] if c["call"] == "read")["sha256"] = alter["sha256"]
    unit_log("restore.stdout", json.dumps(alter).encode())
    restore_proc = check.doc(control / "restore.json")
    replace(control / "restore.json", dict(restore_proc, exit=1))
    prep_proc = check.doc(control / "prepare.json")
    replace(control / "prepare.json", dict(prep_proc, argv=123))
    actual = verdict()
    test("known mismatch precedes missing fields", actual["result"] == "FAIL"
         and "EVIDENCE_INCOMPLETE" in actual["issues"], actual)
    replace(control / "prepare.json", prep_proc)
    marker = check.doc(control / "return.json")
    (control / "return.json").unlink()
    actual = verdict()
    test("verified subject stdout preserves restore failure without return summary",
         actual["result"] == "FAIL" and "EVIDENCE_INCOMPLETE" in actual["issues"], actual)
    replace(control / "return.json",marker)
    subject_proc = check.doc(control / "subject.json")
    replace(control / "subject.json", dict(subject_proc, argv=[]))
    actual = verdict()
    test("verified original damage survives missing subject invocation",
         actual["result"] == "FAIL" and "restore original content" in actual["issues"].get("FAIL", [])
         and "EVIDENCE_INCOMPLETE" in actual["issues"], actual)
    replace(control / "subject.json", subject_proc)
    process = check.doc(control / "restore.json")
    replace(control / "restore.json",dict(process, argv=["unrelated"], exit=0))
    actual = verdict()
    test("unbound restore cannot certify byte failure",actual["result"] == "EVIDENCE_INCOMPLETE",actual)
    replace(control / "restore.json",process)
    alter["runId"] = "0" * 32
    unit_log("restore.stdout", json.dumps(alter).encode())
    restore_proc = check.doc(control / "restore.json")
    replace(control / "restore.json", dict(restore_proc, exit=0))
    actual = verdict()
    test("foreign run excluded", actual["result"] == "EVIDENCE_INCOMPLETE", actual)
    unit_log("restore.stdout", b"")
    process_path = control / "restore.json"
    process = check.doc(process_path)
    process["exit"] = 1
    replace(process_path, process)
    unit_log("restore.stderr", b"Operation not permitted (os error 1)\n")
    actual = verdict()
    test("permission failure precedes missing observation", actual["result"] == "PERMISSION_FAILURE", actual)
    unit_log("restore.stderr", b"Python runtime unavailable\n")
    actual = verdict()
    test("infrastructure failure precedes missing observation", actual["result"] == "INFRA_ERROR", actual)

    native = dict(expected, mode="NATIVE")
    command = check.subject_command(native, delivery, str(inputs))
    example = dict(subject, mode="NATIVE")
    events = [dict(type="thread.started", thread_id="abcd1234-1234-1234-1234-123456789abc"),
              dict(type="turn.started"),
              dict(type="item.completed", item=dict(type="command_execution", exit_code=0, id="item_3", status="completed",
                   command="/bin/zsh -lc " + shlex.quote(shlex.join(command)), aggregated_output=json.dumps(example))),
              dict(type="item.completed", item=dict(type="agent_message", id="item_4", text=json.dumps(example))),
              dict(type="turn.completed")]
    def parse():
        return check.read_subject("\n".join(map(json.dumps, events)).encode(), native, delivery, str(inputs))
    report, session = parse()
    test("native parser selects completed command", report == example and session.get("exit") == 0, session)
    events[2]["item"]["command"] = shlex.join(["./runtime/bin/python3", *command[1:4], "./subject.py", *command[5:]])
    _, ambiguous = parse()
    test("native rejects relative interpreter and script", not ambiguous["commandObserved"], ambiguous)
    events[2]["item"]["command"] = shlex.join(command)
    events[2]["item"].update(exit_code=126, aggregated_output="Permission denied", status="failed")
    report, session = parse()
    test("native inner permission denial", session.get("permissionDiagnostic") and session["exit"] == 126 and
         not check.completed_subject(report, native, session, {"launched":True,"exit":0}, delivery, host["versions"]["subject.py"]), session)
    events[2]["item"]["command"] = "echo narrative"
    report, session = parse()
    test("native parser excludes prose", report == {} and not session["commandObserved"]
         and not check.completed_subject(report, native, session, {"launched":True,"exit":0}, delivery, host["versions"]["subject.py"]), session)
    events[2]["item"]["command"] = shlex.join(command)
    events[2], events[-1] = events[-1], events[2]
    report,session = parse()
    test("native event outside turn", not session["commandObserved"], session)

    # Exercise the full checker with public protocol vectors for an outer exit 0.
    # Bytes below describe simulated native events; no model is started.
    local = root / "native classification vector"
    shutil.copytree(control, local)
    def put(name, data):
        (local / name).write_bytes(data)
    def store(name, row):
        put(name, json.dumps(row).encode())
    native_host = dict(host, mode="NATIVE")
    native_delivery = dict(delivery, mode="NATIVE")
    store("host.json", native_host)
    store("expected.json", native)
    store("delivery.json", native_delivery)
    store("handoff.json",dict(native, **handoff))
    for marker in ("cleanup", "distribution-end"):
        store(marker+".json",dict(check.doc(local / (marker+".json")),mode="NATIVE"))
    native_params = dict(handoff, runId=native["runId"], mode="NATIVE", original=original.hex())
    def phase_vector(phase, data, stdout, exitcode):
        log, err = check.LOGS[phase]
        proc = dict(evidence["stages"][phase]["process"], mode="NATIVE", exit=exitcode,
                    argv=check.stage_argv(native_host, phase, command), stdinSha256=check.digest(data),
                    stdout=check.digest(stdout), stderr=check.digest(b""))
        store(phase+".json",proc)
        put(phase+".stdin",data)
        put(log,stdout)
        put(err,b"")
        return proc
    for phase, row in (("prepare",prep),("restore",restored)):
        if phase == "restore":
            native_params.update(originalId=[target["dev"],target["inode"]], append=append.hex(),subjectCompleted=False)
        row = dict(row,mode="NATIVE",paramsSha256=check.digest(json.dumps(native_params,sort_keys=True).encode()))
        if phase == "restore":
            row.update(before=dict(row["before"],mode="0600"),matched=False,error="bytes_mismatch",
                       expectedBytes=len(original),expectedSha256=check.digest(original))
        phase_vector(phase,check.verifier_input(source,phase,native_params),json.dumps(row).encode(),int(phase=="restore"))
    events[2],events[-1] = events[-1],events[2]
    for label, command_text, wanted in (
            ("missing native command despite outer success","echo public","EVIDENCE_INCOMPLETE"),
            ("denied native command despite outer success",shlex.join(command),"PERMISSION_FAILURE")):
        events[2]["item"]["command"] = command_text
        log = "\n".join(map(json.dumps,events)).encode()
        process = phase_vector("subject",check.native_request(request,command),log,0)
        _, session = check.read_subject(log,native,native_delivery,str(inputs))
        store("return.json",dict(native,completed=False,stdout=process["stdout"],processExit=0,session=session))
        store("evidence.json",check.collect(local,native))
        with patch.object(check, "RUNTIME_SOURCE", public), patch.object(check, "committed_source", side_effect=lambda commit,key: files[key]), \
             patch.object(check, "git_tree", return_value=host["productBlobs"]):
            actual = check.evaluate(local / "evidence.json",native["productSha"],native["assetSha"])
        test(label,actual["result"] == wanted and "FAIL" not in actual["issues"],actual)

    prepared = root / "public inputs"
    for rel in ("bin/python3.9", "Python3", "Resources/runtime.info", "lib/python3.9/re.py"):
        dst = prepared / "runtime" / rel.replace("bin/python3.9", "bin/python3")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(public / rel, dst)
    metadata[".codex/config.toml"] = check.config_bytes(prepared, "xhigh", False)
    for rel, data in dict(metadata, **{".review-root": b"", check.ROLE_PATH: files[check.ROLE_PATH],
            ".agents/skills/app-builder/SKILL.md": files[filename]}).items():
        path = prepared / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    with patch.object(check, "RUNTIME_SOURCE", public), patch.object(check, "committed_source", return_value=files[check.ROLE_PATH]):
        approved = check.prepared_manifest(prepared, expected["productSha"], expected["assetSha"], host["skill"], metadata)
    test("positive distribution manifest", check.inventory(prepared) == approved, sorted(approved))
    for rel in ("private.txt", "runtime/lib/python3.9/extra.py", ".agents/skills/app-builder/unlisted.txt"):
        stray = prepared / rel
        stray.write_bytes(b"public extraneous content")
        test("reject unexpected " + rel, check.inventory(prepared) != approved, rel)
        stray.unlink()
    for name in ("design.md", ".codex/config.toml", "task.json"):
        altered = dict(metadata)
        altered[name] += b"\n# public extra text"
        try:
            check.validate_metadata(altered, prepared, expected["productSha"])
            error = None
        except ValueError as exc:
            error = str(exc)
        test("reject extra metadata text " + name, bool(error), error)
    for field, value in (("task", "public-other"), ("attempt", True), ("role", "dev_f"), ("read", ["/public"]),
                         ("write", ["public"]), ("coordinatorChat", caller + " text"), ("approvalRef", "free text"),
                         ("candidates", {"T01.02": expected["productSha"], "extra": expected["productSha"]}),
                         ("expectedOutputs", ["extra"]), ("key", "extra")):
        altered = dict(ticket, **{field: value})
        data = (json.dumps(altered, ensure_ascii=False, indent=2) + "\n").encode()
        try:
            check.validate_metadata(dict(metadata, **{"task.json": data}), prepared, expected["productSha"])
            error = None
        except ValueError as exc:
            error = str(exc)
        test("subject ticket rejects " + field, bool(error), error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = dict(scope="DEV-F component selftest", mode="SYNTHETIC", tests=[], started=time.time_ns(),
                  nestedRole="not tested by this component suite")
    try:
        with tempfile.TemporaryDirectory(prefix="public synthetic unit ", dir=args.output.resolve().parent) as tmp:
            exercise(Path(tmp), report["tests"])
    except Exception as exc:
        import traceback
        report["error"] = traceback.format_exc()
    report["ended"] = time.time_ns()
    ok = bool(report["tests"]) and all(t["passTest"] for t in report["tests"]) and "error" not in report
    report["result"] = "PASS" if ok else "FAIL"
    run.save(args.output, report)
    print(json.dumps(dict(result=report["result"], count=len(report["tests"]), error=report.get("error"))))
    sys.exit(0 if ok else 1)
