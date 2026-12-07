"""公开合成数据，直接子进程覆盖本岗可测的 OS、身份保护与缺证判定。"""
import argparse
import copy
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
    original = b"public museum inventory\x00tile\xff" + os.urandom(17)
    append = b"\npublic shelf A-9\x00"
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
    run.save(control / "host.json", host)
    params = dict(handoff, runId=expected["runId"], mode="SYNTHETIC", original=original.hex())
    python = [sys.executable, "-I", "-B", "-S"]
    source = (run.ASSETS / "verifier.py").read_bytes()

    def invoke(phase, overrides=None, record=True):
        args = dict(params, **(overrides or {}))
        cmd = python + ["-"]
        code = source + ("\nsys.exit(main(" + repr(phase) + ", " + repr(args) + "))").encode()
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
    target = prep["target"]
    params.update(originalId=[target["dev"], target["inode"]], append=append.hex())
    cmd = python + [str(inputs / "subject.py"), expected["runId"], expected["mode"],
                    str(target["dev"]), str(target["inode"])]
    run.launch(control, "subject", cmd, b"", inputs, os.environ, expected)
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
    probe.symlink_to(parked)
    rc, report = invoke("restore", record=False)
    test("symlink guard", rc == 1 and report.get("error") == "not_regular"
         and probe.is_symlink() and parked.stat().st_mode & 0o777 == 0, dict(exit=rc, report=report))
    probe.unlink()
    parked.rename(probe)
    restored = invoke("restore")
    f = check.Findings()
    check.verifier_checks(f, "prepare", prep, target, original, True)
    check.subject_checks(f, subject, target, original, append)
    check.verifier_checks(f, "restore", restored, target, original + append, True)
    test("actual byte comparison and cleanup", f.result(expected)["result"] == "PASS"
         and not probe.exists(), dict(prepare=prep, restore=restored, findings=f.result(expected)))
    evidence_path = control / "evidence.json"
    evidence = check.collect(control, expected)
    run.save(evidence_path, evidence)
    def verdict(product=None):
        return check.evaluate(evidence_path, product or expected["productSha"], expected["assetSha"])
    actual = verdict()
    test("direct subprocess cannot pass role proof", actual["result"] == "EVIDENCE_INCOMPLETE"
         and any("role invocation" in x for x in actual["issues"]["EVIDENCE_INCOMPLETE"]), actual)
    bad_sha = verdict("e" * 40)
    test("wrong requested commit", "requested commits" in bad_sha["issues"]["EVIDENCE_INCOMPLETE"], bad_sha)

    def replace(path, data):
        path.write_text(json.dumps(data))

    def unit_log(name, data):
        path = control / name
        path.write_bytes(data)
        process_path = control / "restore.json"
        process = check.doc(process_path)
        process[name.split(".")[1]] = check.digest(data)
        replace(process_path, process)

    # Missing summary fields cannot hide a real byte mismatch from same-run verifier stdout.
    broken = copy.deepcopy(evidence)
    del broken["stages"]["subject"]
    replace(evidence_path, broken)
    wrong = bytearray(original)
    wrong[len(wrong) // 2] ^= 1
    fixture.rmdir()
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
    alter.update(matched=False, error="bytes_mismatch")
    unit_log("restore.stdout", json.dumps(alter).encode())
    actual = verdict()
    test("known mismatch precedes missing fields", actual["result"] == "FAIL"
         and "EVIDENCE_INCOMPLETE" in actual["issues"], actual)
    alter["runId"] = "0" * 32
    unit_log("restore.stdout", json.dumps(alter).encode())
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
    command = ["./runtime/bin/python3", "-I", "-B", "-S", "./subject.py", expected["runId"], "NATIVE",
               str(target["dev"]), str(target["inode"])]
    import shlex
    example = dict(subject, mode="NATIVE")
    events = [dict(type="thread.started", thread_id="f" * 36),
              dict(type="item.completed", item=dict(type="command_execution", exit_code=0,
                   command="/bin/zsh -lc " + shlex.quote(shlex.join(command)), aggregated_output=json.dumps(example))),
              dict(type="item.completed", item=dict(type="agent_message", text=json.dumps(example))),
              dict(type="turn.completed")]
    def parse():
        return check.read_subject("\n".join(map(json.dumps, events)).encode(), native, prep)
    report, session = parse()
    test("native parser selects completed command", report == example and session.get("exit") == 0, session)
    events[1]["item"]["command"] = "echo narrative"
    report, session = parse()
    test("native parser excludes prose", report == {}, session)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = dict(scope="DEV-F component selftest", mode="SYNTHETIC", tests=[], started=time.time_ns(),
                  nestedRole="not tested by this component suite")
    try:
        with tempfile.TemporaryDirectory(prefix="public synthetic unit ", dir=args.output.absolute().parent) as tmp:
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
