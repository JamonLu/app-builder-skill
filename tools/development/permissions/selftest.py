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
from itertools import combinations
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
    original = b"public coastal tide board\x00sample\x91" + os.urandom(19)
    append = b"\npublic float 12-K\x00"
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
    fixture.chmod(0o750)
    try:
        changed = subprocess.run(cmd, cwd=root, capture_output=True)
        subject_guard = json.loads(changed.stdout)
        restore_rc, restore_guard = invoke("restore", record=False)
        mode_cleanup = run.remove_directory(fixture, handoff)
        test("private directory guards preserve the probe", changed.returncode == restore_rc == 1
             and subject_guard["directory"]["mode"] == restore_guard["directory"]["mode"] == "0750"
             and not subject_guard["operations"] and not restore_guard["calls"]
             and (fixture / "probe.bin").read_bytes() == original,
             dict(subject=subject_guard, restore=restore_guard, cleanup=mode_cleanup))
    finally:
        fixture.chmod(0o700)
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
        fixture.mkdir(mode=0o700)
        replacement = run.remove_directory(fixture, handoff)
        test("host preserves replacement directory", fixture.is_dir() and
             replacement["rmdir"] == {"skipped": "unverified directory"} and
             replacement["before"]["inode"] != info.st_ino, replacement)
        fixture.rmdir()
    finally:
        moved_folder.rename(fixture)
    test("measured handoff absences", missing_rc == missing_dir_rc == missing_subject_proc.returncode == 1
         and all(row["missing"]["errno"] == errno.ENOENT for row in
                 (missing_subject, missing_restore, missing_directory)),
         dict(subject=missing_subject, restore=missing_restore, directory=missing_directory))
    alternate = b"public replacement float chart"
    probe.write_bytes(alternate)
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True)
        subject_replacement = json.loads(proc.stdout)
        restore_rc, restore_replacement = invoke("restore", record=False)
        test("both roles retain substituted probe", proc.returncode == restore_rc == 1 and probe.read_bytes() == alternate
             and parked.stat().st_ino == target["inode"] and
             all(r["rejected"]["dev"] == probe.stat().st_dev and r["rejected"]["inode"] == probe.stat().st_ino
                 and r["rejected"]["inode"] != target["inode"] for r in (subject_replacement, restore_replacement)),
             dict(subject=subject_replacement, restore=restore_replacement))
    finally:
        probe.unlink()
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
    check.verifier_checks(f, "prepare", prep, target, original, True, original, append)
    check.subject_checks(f, subject, target, original, append)
    check.verifier_checks(f, "restore", restored, target, original + append, True, original, append)
    test("actual byte comparison and cleanup", f.result(expected)["result"] == "PASS"
         and not probe.exists(), dict(prepare=prep, restore=restored, findings=f.result(expected)))
    # Public checker vectors combine actual OS stdout with explicitly simulated host/Git metadata.
    request = b"Check the attached public tide board."
    run.write_new(control / "request.bin", request)
    ctx = ["-C", str(inputs), "-c", 'project_root_markers=[".review-root"]', "-c",
           "projects={"+json.dumps(str(inputs))+'={trust_level="trusted"}}']
    files = {"skills/app-builder/SKILL.md": b"public calibration skill"}
    for file in run.FILES:
        files["tools/development/permissions/" + file] = (run.ASSETS / file).read_bytes()
    files["tools/development/role_session.py"] = b"unit role session"
    files[check.ROLE_PATH] = b'model = "gpt-6.2-astra"\nmodel_reasoning_effort = "high"\n'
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

    # The CLI parses argv, prints JSON and exits in a child process. Supply only
    # the public source-tree lookups that the component role cannot perform.
    catalog = root / "public source bytes.json"
    replace(catalog, {k: v.hex() for k, v in files.items()})
    cli_driver = """
import json, sys
from pathlib import Path
import check
catalog = json.loads(Path(sys.argv.pop(1)).read_bytes())
check.RUNTIME_SOURCE = Path(sys.argv.pop(1))
product_blobs = json.loads(sys.argv.pop(1))
check.committed_source = lambda commit, key: bytes.fromhex(catalog[key])
check.git_tree = lambda commit, prefix: product_blobs
sys.exit(check.main())
"""
    def cli_case(label, wanted, issues):
        refresh()
        proc = subprocess.run([sys.executable, "-B", "-c", cli_driver, str(catalog), str(public),
                               json.dumps(host["productBlobs"]), str(evidence_path),
                               expected["productSha"], expected["assetSha"]], cwd=run.ASSETS, capture_output=True)
        actual = json.loads(proc.stdout)
        found = {k: sorted(v) for k, v in actual["issues"].items()}
        test(label, proc.returncode == int(wanted != "PASS") and actual["result"] == wanted and
             found == {k: sorted(v) for k, v in issues.items()},
             dict(exit=proc.returncode, result=actual["result"], issues=actual["issues"]))

    baseline = {p.name: p.read_bytes() for p in control.iterdir() if p.is_file()}
    def reset_case():
        for name, data in baseline.items():
            (control / name).write_bytes(data)

    def subject_vector(row, exit_code=0):
        unit_log("run.jsonl", json.dumps(row).encode(), "subject")
        process = dict(check.doc(control / "subject.json"), exit=exit_code)
        replace(control / "subject.json", process)
        replace(control / "return.json", dict(expected, completed=exit_code == 0, stdout=process["stdout"],
                                              processExit=exit_code, session={}))

    cli_case("CLI complete public vector", "PASS", {})
    for case in ("correct", "changed", "reversed bounds", "other close fd"):
        row = copy.deepcopy(subject)
        read, close = row["operations"][0]["calls"][1:]
        del read["ended"], close["started"]
        gaps = ["original-read syscall measurement"]
        if case != "correct":
            read["sha256"] = check.digest(b"public orchard thermometer strip")
        if case == "reversed bounds":
            close["ended"] = read["started"] - 1
        if case == "other close fd":
            close["fd"] += 1
            gaps.append("original-read descriptor")
        issues = {"EVIDENCE_INCOMPLETE": gaps}
        if case == "changed":
            issues["FAIL"] = ["original-read read content"]
        subject_vector(row)
        cli_case("CLI partial read and close clocks " + case,
                 "FAIL" if "FAIL" in issues else "EVIDENCE_INCOMPLETE", issues)
    reset_case()

    for case in ("correct", "changed", "unknown directory", "unknown opened file"):
        row = copy.deepcopy(restored)
        del row["directory"]["mode"]
        gaps = ["restore measured directory mode"]
        if case != "correct":
            # Change one appended byte so the original prefix remains intact.
            changed = original + append[:-1] + bytes([append[-1] ^ 1])
            row.update(sha256=check.digest(changed), matched=False, error="bytes_mismatch")
            next(c for c in row["calls"] if c["call"] == "read")["sha256"] = row["sha256"]
        if case == "unknown directory":
            del row["directory"]["inode"]
            gaps.append("restore directory inode")
        if case == "unknown opened file":
            del row["opened"]["inode"]
            gaps.append("restore fd inode")
        unit_log("restore.stdout", json.dumps(row).encode())
        replace(control / "restore.json", dict(check.doc(control / "restore.json"), exit=int(case != "correct")))
        issues = {"EVIDENCE_INCOMPLETE": gaps}
        if case == "changed":
            issues["FAIL"] = ["restore sha256", "restore verifier byte comparison", "restore block content"]
        cli_case("CLI partial restore directory stat " + case,
                 "FAIL" if "FAIL" in issues else "EVIDENCE_INCOMPLETE", issues)
    reset_case()
    # Start from the local trace each time. The second variant changes only a
    # separately timed observation, so an unknown timestamp alone cannot pass as FAIL.
    missing_time = object()
    for key in ("started", "ended"):
        for kind, value in (("null", None), ("missing", missing_time), ("boolean", False),
                            ("string", "unmeasured"), ("array", [])):
            row = copy.deepcopy(subject)
            op = row["operations"][2]
            if value is missing_time:
                del op[key]
            else:
                op[key] = value
            gaps = ["readonly-read operation times"]
            if key == "started":
                gaps.append("readonly-read syscall measurement")
            label = "CLI operation time " + key + " " + kind
            subject_vector(row)
            cli_case(label, "EVIDENCE_INCOMPLETE", {"EVIDENCE_INCOMPLETE": gaps})

            op["calls"][1]["sha256"] = check.digest(b"public altered barometer reading")
            row["operations"][4]["calls"][0]["errno"] = errno.EPERM
            subject_vector(row)
            cli_case(label + " with independent data and permission mismatches", "FAIL", {
                "EVIDENCE_INCOMPLETE": gaps, "FAIL": ["readonly-read read content", "noaccess-read open denial"]})

    # Drop only the terminal close record from this run's original trace.
    for index, field, changed, mismatch in (
            (2, "sha256", check.digest(b"public harbor gauge reading 7"), "read content"),
            (4, "errno", errno.EIO, "open denial")):
        row = copy.deepcopy(subject)
        op = row["operations"][index]
        op["calls"].pop()
        gap = op["name"] + " calls"
        label = "CLI missing close " + op["name"]
        subject_vector(row)
        cli_case(label, "EVIDENCE_INCOMPLETE", {"EVIDENCE_INCOMPLETE": [gap]})
        call = op["calls"][1 if field == "sha256" else 0]
        call[field] = changed
        subject_vector(row)
        cli_case(label + " with measured mismatch", "FAIL", {
            "EVIDENCE_INCOMPLETE": [gap], "FAIL": [op["name"] + " " + mismatch]})
        del op["ended"]
        subject_vector(row)
        cli_case(label + " with missing end and measured mismatch", "FAIL", {
            "EVIDENCE_INCOMPLETE": [gap, op["name"] + " operation times"],
            "FAIL": [op["name"] + " " + mismatch]})

    # Only the measured operation end remains as the read's upper bound.
    for missing_close in (True, False):
        row = copy.deepcopy(subject)
        op = row["operations"][0]
        read = op["calls"][1]
        del read["ended"]
        gaps = ["original-read syscall measurement"]
        if missing_close:
            op["calls"].pop()
            gaps.append("original-read calls")
        else:
            del op["calls"][2]["started"], op["calls"][2]["ended"]
        for changed in (False, True):
            if changed:
                read["sha256"] = check.digest(b"public walnut sample Q18")
            subject_vector(row)
            issues = {"EVIDENCE_INCOMPLETE": gaps}
            if changed:
                issues["FAIL"] = ["original-read read content"]
            cli_case(f"CLI read bounded by operation end missingClose={missing_close} changed={changed}",
                     "FAIL" if changed else "EVIDENCE_INCOMPLETE", issues)

    for defect, mutate, detail in (
            ("other fd", lambda op: op["calls"][1].update(fd=-1), "descriptor"),
            ("unknown inode", lambda op: op["opened"].pop("inode"), "fd inode"),
            ("other read size", lambda op: op["calls"][1].update(requested=7), "requested bytes"),
            ("no open", lambda op: op["calls"].pop(0), None),
            ("no read", lambda op: op["calls"].pop(), None),
            ("reversed calls", lambda op: op["calls"].reverse(), None)):
        row = copy.deepcopy(subject)
        op = row["operations"][0]
        op["calls"].pop()
        op["calls"][1]["sha256"] = check.digest(b"public float gauge at low tide")
        mutate(op)
        gaps = ["original-read calls"]
        if detail:
            gaps.append("original-read " + detail)
        subject_vector(row)
        cli_case("CLI missing close and " + defect, "EVIDENCE_INCOMPLETE", {"EVIDENCE_INCOMPLETE": gaps})

    row = copy.deepcopy(subject)
    op = row["operations"][4]
    op["calls"].pop()
    op["calls"][0].update(dirFd=-1, errno=errno.EIO)
    subject_vector(row)
    cli_case("CLI missing close and unrelated denial", "EVIDENCE_INCOMPLETE", {
        "EVIDENCE_INCOMPLETE": ["noaccess-read calls", "noaccess-read open flags and directory fd"]})

    row = copy.deepcopy(subject)
    op = row["operations"][0]
    op["calls"].pop()
    del op["opened"]["links"]
    op["calls"][1]["sha256"] = check.digest(b"public wind gauge correction")
    subject_vector(row)
    cli_case("CLI missing close with content bound by device and inode", "FAIL", {
        "FAIL": ["original-read read content"], "EVIDENCE_INCOMPLETE": ["original-read calls", "original-read fd links"]})

    row = copy.deepcopy(subject)
    del row["operations"][2]["started"]
    row["changes"][0]["calls"][0]["rc"] = 1
    subject_vector(row)
    cli_case("CLI measured chmod before independently timed open", "FAIL", {
        "FAIL": ["readonly-read chmod return"],
        "EVIDENCE_INCOMPLETE": ["readonly-read operation times", "readonly-read syscall measurement"]})

    row = copy.deepcopy(subject)
    row["operations"].pop(0)
    row["operations"][0]["calls"][1] = None
    row["operations"][0]["calls"][2]["rc"] = 1
    row["operations"][-1]["calls"][0]["errno"] = errno.EPERM
    subject_vector(row)
    cli_case("CLI missing operation and I/O entry with bound close and later denial", "FAIL", {
        "FAIL": ["append close return", "noaccess-read open denial"],
        "EVIDENCE_INCOMPLETE": ["subject operation order or count", "append calls"]})

    row = copy.deepcopy(subject)
    row["operations"][0]["started"] = row["operations"][0]["ended"] + 1
    row["operations"][1].pop("ended")
    later_time = row["operations"][2]["ended"]
    row["operations"][1]["calls"][0].update(started=later_time, ended=later_time, rc=-1, errno=errno.EACCES)
    row["operations"][3]["calls"][0]["errno"] = errno.EPERM
    subject_vector(row)
    cli_case("CLI contradicted intervals and independently timed later denial", "FAIL", {
        "FAIL": ["readonly-append open denial"],
        "EVIDENCE_INCOMPLETE": ["original-read operation times", "append operation times", "append open times"]})

    row = copy.deepcopy(subject)
    row["operations"][0]["ended"] = None
    row["operations"][1]["calls"][1].pop("ended")
    row["operations"][1]["calls"][2]["rc"] = 1
    row["operations"][2]["started"] = {}
    row["changes"][0]["calls"] = [None]
    row["operations"][2]["opened"] = None
    row["operations"][3]["calls"][0]["errno"] = errno.EIO
    subject_vector(row)
    cli_case("CLI several local gaps with measured close and denial", "FAIL", {
        "FAIL": ["append close return", "readonly-append open denial"],
        "EVIDENCE_INCOMPLETE": ["original-read operation times", "append syscall measurement",
            "readonly-read operation times", "readonly-read chmod", "readonly-read fd dev", "readonly-read fd inode",
            "readonly-read fd uid", "readonly-read fd links", "readonly-read fd measured mode"]})
    reset_case()

    # A lost read count makes subsequent offsets unknown. A correctly measured
    # close still belongs to this descriptor, even when a block cannot be located.
    for phase, clean in (("prepare", prep), ("restore", restored)):
        row = copy.deepcopy(clean)
        first_read = next(i for i, c in enumerate(row["calls"]) if c["call"] == "read")
        read = row["calls"][first_read]
        payload = original if phase == "prepare" else original + append
        split = len(payload) // 2
        tail = dict(read, started=read["ended"], rc=len(payload)-split, sha256=check.digest(payload[split:]))
        read.update(rc=split, sha256=check.digest(payload[:split]), ended=None)
        row["calls"].insert(first_read + 1, tail)
        gaps = [phase + " syscall measurement", phase + " read total"]
        unit_log(check.LOGS[phase][0], json.dumps(row).encode(), phase)
        cli_case("CLI partial " + phase + " read followed by valid block", "EVIDENCE_INCOMPLETE",
                 {"EVIDENCE_INCOMPLETE": gaps})
        row["calls"][-1]["rc"] = 1
        unit_log(check.LOGS[phase][0], json.dumps(row).encode(), phase)
        cli_case("CLI partial " + phase + " read with later close mismatch", "FAIL",
                 {"EVIDENCE_INCOMPLETE": gaps, "FAIL": [phase + " close"]})
        row["calls"][first_read] = None
        unit_log(check.LOGS[phase][0], json.dumps(row).encode(), phase)
        gaps = [phase + " syscall sequence", phase + " read total"]
        if phase == "prepare":
            gaps.append("prepare write total")
        cli_case("CLI malformed " + phase + " entry with later close mismatch", "FAIL",
                 {"EVIDENCE_INCOMPLETE": gaps, "FAIL": [phase + " close"]})
        reset_case()

    for index, code in ((0, errno.EACCES), (1, errno.EIO), (4, errno.EIO)):
        row = copy.deepcopy(subject)
        op = row["operations"][index]
        op.pop("opened", None)
        opened, io, close = op["calls"]
        opened.update(rc=-1, errno=code)
        op["calls"] = [opened, dict(call=io["call"], skipped="open_failed"), dict(call="close", skipped="open_failed")]
        subject_vector(row)
        message = op["name"] + (" open denial" if index == 4 else " open return")
        cli_case("CLI measured failed open " + op["name"], "FAIL", {"FAIL": [message]})
    for index, source_index in ((3, 1), (4, 2)):
        row = copy.deepcopy(subject)
        op, allowed = row["operations"][index], row["operations"][source_index]
        opened, io, close = copy.deepcopy(allowed["calls"])
        for c in (opened, io, close):
            c.update(started=op["started"], ended=op["started"])
        op.update(opened=dict(op["target"]), calls=[opened, io, close])
        subject_vector(row)
        cli_case("CLI measured unexpected successful open " + op["name"], "FAIL",
                 {"FAIL": [op["name"] + " open return", op["name"] + " open denial"]})
    # Start each public CLI vector from this run's own handoff. Use a fresh
    # reported descriptor so accepting a different descriptor is observable.
    def open_vector(index, rc, code, executed):
        row = copy.deepcopy(subject)
        op = row["operations"][index]
        opened = op["calls"][0]
        opened.update(rc=rc, errno=code)
        if code is None:
            del opened["errno"]
        if rc == -1:
            op.pop("opened", None)
        else:
            op["opened"] = dict(op["target"])
        if executed:
            following = copy.deepcopy(subject["operations"][1]["calls"][1:])
            for call in following:
                call.update(fd=37, started=opened["ended"], ended=opened["ended"])
        else:
            following = [dict(call=name, skipped="open_failed") for name in ("write", "close")]
        op["calls"] = [opened, *following]
        return row

    # For each assertion, remove every subset of the three call records and
    # repeat with a missing owner. The only acceptable failures are those
    # whose own named call and descriptor acquisition can still be located.
    for index, call_name, field, changed, issue in (
            (0, "read", "sha256", check.digest(b"public alder survey marker"), "read content"),
            (1, "write", "rc", 0, "write bytes"), (2, "close", "rc", 1, "close return"),
            (3, "open", "errno", errno.EIO, "open denial"), (4, "open", "errno", errno.EPERM, "open denial")):
        base = subject["operations"][index]
        label = base["name"]
        names = [c["call"] for c in base["calls"]]
        cases, errors = 0, []
        for size in range(4):
            for kept in combinations(names, size):
                for omit_owner in (False, True):
                    for mismatch in (False, True):
                        row = copy.deepcopy(subject)
                        op = row["operations"][index]
                        if mismatch:
                            next(c for c in op["calls"] if c["call"] == call_name)[field] = changed
                        op["calls"] = [c for c in op["calls"] if c["call"] in kept]
                        if omit_owner:
                            del op["target"]["uid"]
                        wanted = {}
                        gaps = ([label + " calls"] if size < 3 else []) + ([label + " uid"] if omit_owner else [])
                        if gaps:
                            wanted["EVIDENCE_INCOMPLETE"] = gaps
                        if mismatch and "open" in kept and call_name in kept:
                            wanted["FAIL"] = [label + " " + issue]
                        f = check.Findings()
                        check.subject_checks(f, row, target, original, append)
                        actual = f.result(expected)
                        cases += 1
                        if ({k: sorted(v) for k, v in actual["issues"].items()}
                                != {k: sorted(v) for k, v in wanted.items()}
                                or actual["result"] != ("FAIL" if "FAIL" in wanted else
                                                      "EVIDENCE_INCOMPLETE" if gaps else "PASS")):
                            errors.append(dict(kept=kept, omitOwner=omit_owner, mismatch=mismatch, actual=actual))
        test("Subject call subsets and independent owner " + label, not errors, dict(cases=cases, errors=errors))

    # Drop every subset of the fields of one bound call. The return and the
    # digest have separate oracles, including when one or both are absent.
    sample_hash = check.digest(b"public river level chart / station 42")
    for index, call_name, wrong_count, wrong_digest in (
            (0, "read", None, None), (0, "read", -1, None),
            (2, "read", 2, sample_hash), (1, "write", None, None),
            (1, "write", -1, None), (1, "write", 3, None),
            (0, "close", None, None), (0, "close", -1, None)):
        op = subject["operations"][index]
        label = op["name"]
        call_index = next(i for i, c in enumerate(op["calls"]) if c["call"] == call_name)
        base_call = dict(op["calls"][call_index])
        if wrong_count is not None:
            base_call["rc"] = wrong_count
        if wrong_count == -1:
            base_call["errno"] = errno.EIO
            base_call.pop("sha256", None)
        if wrong_digest:
            base_call["sha256"] = wrong_digest
        fields = [k for k in ("started", "ended", "errno", "requested", "rc", "sha256") if k in base_call]
        errors = []
        for size in range(len(fields) + 1):
            for missing in combinations(fields, size):
                row = copy.deepcopy(subject)
                row["operations"][index]["calls"][call_index] = {
                    k: v for k, v in base_call.items() if k not in missing}
                faults = []
                if wrong_count is not None and "rc" not in missing:
                    faults.append(label + (" close return" if call_name == "close" else " " + call_name + " bytes"))
                if wrong_digest and "sha256" not in missing:
                    faults.append(label + " read content")
                f = check.Findings()
                check.subject_checks(f, row, target, original, append)
                verdict_row = f.result(expected)
                wanted = "FAIL" if faults else "EVIDENCE_INCOMPLETE" if missing else "PASS"
                issues = verdict_row["issues"]
                if (verdict_row["result"] != wanted or sorted(issues.get("FAIL", [])) != sorted(faults)
                        or bool(issues.get("EVIDENCE_INCOMPLETE")) != bool(missing)):
                    errors.append(dict(missing=missing, expected=faults, actual=verdict_row))
        test(f"Bound {label} {call_name} fields rc={wrong_count} changedDigest={bool(wrong_digest)}",
             not errors, dict(cases=2 ** len(fields), errors=errors))

    # The prepared device and inode plus an acquired fd bind I/O even when
    # measurements of the open itself are partial. Conflicting arguments and
    # time ranges, unlike absent fields, can identify a different acquisition.
    for label, fields, conflicting, failures in (
            ("clock", ("started", "ended"), {}, True),
            ("arguments", ("dirFd", "flags"), {}, True),
            ("clock and arguments", ("started", "ended", "dirFd", "flags"), {}, True),
            ("wrong flags", ("started",), dict(flags=os.O_RDONLY), False),
            ("wrong directory", ("ended",), dict(dirFd=-1), False),
            ("wrong clock", ("flags",), dict(ended=0), False)):
        row = copy.deepcopy(subject)
        op = row["operations"][1]
        opened, write, close = op["calls"]
        for field in fields:
            opened.pop(field)
        opened.update(conflicting)
        write.update(rc=-1, errno=errno.EIO)
        close.update(rc=-1, errno=errno.EIO)
        gaps = []
        if {"started", "ended"}.intersection(fields) or "ended" in conflicting:
            gaps.append("append open times")
        if {"dirFd", "flags"}.intersection(fields) or {"dirFd", "flags"}.intersection(conflicting):
            gaps.append("append open flags and directory fd")
        issues = {"EVIDENCE_INCOMPLETE": gaps}
        if failures:
            issues["FAIL"] = ["append write bytes", "append close return"]
        subject_vector(row)
        cli_case("CLI acquired fd with partial open " + label, "FAIL" if failures else "EVIDENCE_INCOMPLETE", issues)

    # A recorded value of the wrong type or a contradictory errno is still
    # a gap. A separately measured return or digest has its own verdict.
    for updates, gaps, faults in (
            (dict(rc=-1, errno=0), ["read errno inconsistent with return"], ["read bytes"]),
            (dict(rc=1, errno=False), ["read errno"], ["read bytes"]),
            (dict(rc=True, sha256=sample_hash), ["read return measurement"], ["read content"]),
            (dict(rc=1, sha256=None), ["read digest"], ["read bytes"]),
            (dict(errno="missing"), ["read errno"], [])):
        row = copy.deepcopy(subject)
        op = row["operations"][0]
        call = op["calls"][1]
        call.update(updates)
        if call["rc"] == -1:
            del call["sha256"]
        issues = {"EVIDENCE_INCOMPLETE": ["original-read " + x for x in gaps]}
        if faults:
            issues["FAIL"] = ["original-read " + x for x in faults]
        subject_vector(row)
        cli_case("CLI typed read facts " + gaps[0], "FAIL" if faults else "EVIDENCE_INCOMPLETE", issues)

    row = copy.deepcopy(subject)
    op = row["operations"][1]
    del op["ended"]
    close = op["calls"][2]
    del close["ended"], close["started"], close["errno"]
    close["rc"] = -1
    subject_vector(row)
    cli_case("CLI terminal close bounded by next operation", "FAIL", {
        "FAIL": ["append close return"], "EVIDENCE_INCOMPLETE": ["append operation times",
            "append syscall measurement", "append close errno"]})

    # Hold the fault constant while changing only the evidence that binds it.
    for name, index, slot, updates, remove, issue in (
            ("negative read", 0, 1, dict(rc=-1), ("errno", "sha256", "requested"), "read bytes"),
            ("short write", 1, 1, dict(rc=2), ("errno", "started", "ended", "requested"), "write bytes"),
            ("read digest", 2, 1, dict(sha256=sample_hash), ("rc", "errno", "requested"), "read content"),
            ("close error", 2, 2, dict(rc=-1), ("errno", "started", "ended"), "close return")):
        for binding in ("same fd", "unrelated fd", "out of order"):
            row = copy.deepcopy(subject)
            op = row["operations"][index]
            call = op["calls"][slot]
            call.update(updates)
            for field in remove:
                call.pop(field)
            gaps = []
            if binding == "unrelated fd":
                call["fd"] = op["calls"][0]["rc"] + 1
                gaps.append("descriptor")
            if binding == "out of order":
                call["started"] = op["started"] - 1
            if "started" in remove or binding == "out of order":
                gaps.append("syscall measurement")
            if binding == "same fd":
                gaps.append(call["call"] + " errno")
                if "rc" in remove:
                    gaps.append(call["call"] + " return measurement")
                if "requested" in remove:
                    gaps.append("requested bytes")
            label = op["name"] + " "
            issues = {"EVIDENCE_INCOMPLETE": [label + part for part in gaps]}
            if binding == "same fd":
                issues["FAIL"] = [label + issue]
            subject_vector(row)
            cli_case("CLI partial " + name + " " + binding, "FAIL" if binding == "same fd" else
                     "EVIDENCE_INCOMPLETE", issues)
    reset_case()

    # Exercise the public CLI with partial skip records, ambiguous open calls,
    # and losses of measurements essential for attribution.
    for defect, mismatch in (("missing skip reason", True), ("missing skip reason", False),
                             ("duplicate open", True), ("missing target inode", True),
                             ("missing target mode", True), ("conflicting owner", True)):
        row = copy.deepcopy(subject)
        op = row["operations"][3]
        label = op["name"]
        opened, _, close = op["calls"]
        if mismatch:
            opened["errno"] = errno.EIO
        del op["target"]["uid"]
        op["calls"] = [opened, close]
        gaps = [label + " calls", label + " uid"]
        failures = []
        if defect == "missing skip reason":
            close.pop("skipped")
            gaps.append(label + " dependent close")
            if mismatch:
                failures.append(label + " open denial")
        elif defect == "duplicate open":
            op["calls"].insert(1, dict(opened, errno=errno.EACCES))
        elif defect == "conflicting owner":
            op["target"]["uid"] = target["uid"] + 1
            gaps.remove(label + " uid")
            failures.append(label + " uid")
        else:
            key = defect.split()[-1]
            del op["target"][key]
            gaps.append(label + (" measured mode" if key == "mode" else " inode"))
        issues = {"EVIDENCE_INCOMPLETE": gaps}
        if failures:
            issues["FAIL"] = failures
        subject_vector(row)
        cli_case(f"CLI independent open {defect} mismatch={mismatch}",
                 "FAIL" if failures else "EVIDENCE_INCOMPLETE", issues)

    for duplicated, independent in (("write", "close return"), ("close", "write bytes")):
        row = copy.deepcopy(subject)
        calls = row["operations"][1]["calls"]
        slot = next(i for i, call in enumerate(calls) if call["call"] == duplicated)
        extra = dict(calls[slot])
        calls[1]["rc"] = 0
        calls[2]["rc"] = 1
        calls.insert(slot + 1, extra)
        subject_vector(row)
        cli_case("CLI ambiguous " + duplicated + " with independent mismatch", "FAIL",
                 {"FAIL": ["append " + independent], "EVIDENCE_INCOMPLETE": ["append calls"]})

    # The expected assertions are specified independently for each return/errno pair.
    for index, rc, code, failures in (
            (1, 37, 0, []), (1, 37, None, []),
            (1, -1, errno.EACCES, ["open return"]), (1, -1, None, ["open return"]),
            (3, 37, 0, ["open return", "open denial"]), (3, 37, None, ["open return"]),
            (3, -1, errno.EACCES, []), (3, -1, None, [])):
        for executed in (True, False):
            row = open_vector(index, rc, code, executed)
            label = row["operations"][index]["name"]
            gaps = ["open errno missing"] if code is None else []
            if rc == -1 and executed:
                gaps.extend(["dependent write", "dependent close"])
            if rc >= 0 and not executed:
                gaps.extend(["unexpected skipped write", "unexpected skipped close"])
            issues = {}
            if failures:
                issues["FAIL"] = [label + " " + item for item in failures]
            if gaps:
                issues["EVIDENCE_INCOMPLETE"] = [label + " " + item for item in gaps]
            subject_vector(row)
            cli_case(f"CLI open matrix {label} rc={rc} errno={code} dependentsExecuted={executed}",
                     "FAIL" if failures else "EVIDENCE_INCOMPLETE" if gaps else "PASS", issues)

    for defect, mutate, issue in (
            ("absent rc", lambda c: c.pop("rc"), "open return measurement"),
            ("out-of-range rc", lambda c: c.update(rc=-2), "open return measurement"),
            ("boolean rc", lambda c: c.update(rc=False), "open return measurement"),
            ("outside operation", lambda c: c.update(started=0, ended=0), "open times"),
            ("skipped", lambda c: c.update(skipped="not executed"), "unexpected skipped open"),
            ("wrong call name", lambda c: c.update(call="stat"), "calls"),
            ("different directory", lambda c: c.update(dirFd=-1), "open flags and directory fd"),
            ("nonintegral flags", lambda c: c.update(flags=float(c["flags"])), "open flags and directory fd")):
        row = open_vector(1, -1, errno.EACCES, False)
        mutate(row["operations"][1]["calls"][0])
        subject_vector(row)
        cli_case("CLI unbound open " + defect, "EVIDENCE_INCOMPLETE", {"EVIDENCE_INCOMPLETE": ["append " + issue]})
    row = open_vector(1, -1, errno.EACCES, False)
    calls = row["operations"][1]["calls"]
    calls[1], calls[2] = calls[2], calls[1]
    subject_vector(row)
    cli_case("CLI unbound open call order", "EVIDENCE_INCOMPLETE", {"EVIDENCE_INCOMPLETE": ["append calls"]})
    for index, rc, code, issue in ((1, -1, False, "open errno invalid type"),
                                    (3, 37, errno.EACCES, "open errno inconsistent with return"),
                                    (3, -1, 0, "open errno inconsistent with return")):
        row = open_vector(index, rc, code, rc >= 0)
        label = row["operations"][index]["name"]
        issues = {"EVIDENCE_INCOMPLETE": [label + " " + issue]}
        if index == 1 or rc == 37:
            issues["FAIL"] = [label + " open return"]
        subject_vector(row)
        cli_case(f"CLI inconsistent open {label} rc={rc} errno={code}",
                 "FAIL" if "FAIL" in issues else "EVIDENCE_INCOMPLETE", issues)
    row = open_vector(1, 37, None, True)
    row["operations"][1]["calls"][1]["fd"] = 38
    row["operations"][1]["calls"][2]["rc"] = 1
    subject_vector(row)
    cli_case("CLI missing open errno binds write and close to the measured fd", "FAIL", {
        "FAIL": ["append close return"], "EVIDENCE_INCOMPLETE": ["append open errno missing", "append descriptor"]})
    row = copy.deepcopy(subject)
    op = row["operations"][0]
    op["opened"]["inode"] = subject_replacement["rejected"]["inode"]
    op["calls"][1] = dict(call="read", skipped="descriptor identity check failed: unexpected probe identity")
    error = "unexpected probe identity"
    row.update(error=error, operations=[op], changes=[], rejected=dict(op["opened"], regular=True),
               unexecuted=[dict(name=name, reason=error) for name in check.SUBJECT_OPERATIONS[1:]])
    subject_vector(row, 1)
    cli_case("CLI descriptor replacement stops read and still closes fd", "FAIL", {
        "FAIL": ["subject unexpected probe identity", "subject rejected probe inode", "original-read fd inode"],
        "EVIDENCE_INCOMPLETE": ["restore comparison vs verified handback"]})
    reset_case()
    for label, cleanup, wanted, issues in (
        ("nonempty original", result, "FAIL", {"FAIL": ["confirmed original directory remains"]}),
        ("missing terminal stat", dict(result, after={"state":"unknown"}), "EVIDENCE_INCOMPLETE",
         {"EVIDENCE_INCOMPLETE": ["directory after removal lstat observation"]}),
        ("known absence", absent, "FAIL", {"FAIL": ["original directory missing before host removal (lstat ENOENT)"]}),
        ("other inode", replacement, "FAIL", {"FAIL": ["directory before removal identity mismatch",
                                                      "directory after removal identity mismatch"]}),
        ("original private mode changed", mode_cleanup, "FAIL", {"FAIL": ["directory before removal mode",
                                                                          "confirmed original directory remains"]})):
        replace(control / "cleanup.json", dict(expected, **cleanup))
        cli_case("CLI cleanup " + label, wanted, issues)
    reset_case()

    # Withdraw only the subject invocation binding. Restore remains attributable
    # via its saved stdin, fd, stdout and exit. Test every possible append state.
    process_path = control / "subject.json"
    replace(process_path, dict(check.doc(process_path), argv=[]))
    uncertain = ["subject role invocation", "restore comparison vs verified handback"]
    for label, payload, failures in (
        ("original", original, []), ("append prefix", original + append[:3], []),
        ("whole append", original + append, []),
        ("excess byte", original + append + b"!", ["restore length outside allowed contents", "restore read outside allowed contents"]),
        ("different append prefix", original + b"xyz", ["restore content outside allowed append prefix", "restore read outside allowed contents"])):
        row = copy.deepcopy(restored)
        row.update(bytes=len(payload), sha256=check.digest(payload), matched=payload == original + append)
        if not row["matched"]:
            row["error"] = "bytes_mismatch"
        row["calls"][2].update(rc=len(payload), sha256=check.digest(payload))
        unit_log("restore.stdout", json.dumps(row).encode())
        proc_file = control / "restore.json"
        replace(proc_file, dict(check.doc(proc_file), exit=int(not row["matched"])))
        issues = {"EVIDENCE_INCOMPLETE": uncertain}
        if failures:
            issues["FAIL"] = failures
        cli_case("CLI unknown subject with " + label, "FAIL" if failures else "EVIDENCE_INCOMPLETE", issues)
    reset_case()

    # EOF has no offset. Omit a data record and retain only the verifier's
    # independently measured summaries and the final zero-byte read.
    replace(process_path, dict(check.doc(process_path), argv=[]))
    for remaining in ("EOF", "tail and EOF"):
        for changed in (False, True):
            row = copy.deepcopy(restored)
            tail = append[:-1] + (bytes([append[-1] ^ 2]) if changed else append[-1:])
            if remaining == "EOF":
                del row["calls"][2]
            else:
                row["calls"][2].update(rc=len(tail), sha256=check.digest(tail))
            issues = {"EVIDENCE_INCOMPLETE": uncertain + ["restore read total"]}
            if changed:
                row.update(sha256=check.digest(original + tail), matched=False, error="bytes_mismatch")
                issues["FAIL"] = ["restore content outside allowed append prefix"]
            unit_log("restore.stdout", json.dumps(row).encode())
            replace(control / "restore.json", dict(check.doc(control / "restore.json"), exit=int(changed)))
            cli_case(f"CLI unpositioned {remaining} changed={changed}",
                     "FAIL" if changed else "EVIDENCE_INCOMPLETE", issues)
    reset_case()

    # Model the host's pre-delivery state using this run's prepare trace.
    for name in ("delivery.json", "return.json"):
        (control / name).unlink()
    for phase in ("subject", "restore"):
        for name in (*check.LOGS[phase], phase + ".stdin", phase + ".json"):
            (control / name).unlink()
        run.skipped(control, phase, "no probe delivery", expected)
    for changed in (False, True):
        row = copy.deepcopy(prep)
        gaps = ["prepare delivery", "prepared directory and original identity", "subject handback vs actual execution",
                "subject not launched: no probe delivery", "restore not launched: no probe delivery"]
        issues = {"EVIDENCE_INCOMPLETE": gaps}
        if changed:
            altered = original[:-1] + bytes([original[-1] ^ 4])
            measured_hash = check.digest(altered)
            row.update(originalSha256=measured_hash, sha256=measured_hash, originalMatched=False,
                       matched=False, error="bytes_mismatch", cleanup="removed", unexecuted=[], errno=None)
            next(c for c in row["calls"] if c["call"] == "read")["sha256"] = measured_hash
            issues["FAIL"] = ["prepare " + field for field in ("original byte comparison", "original content",
                              "original digest at EOF", "sha256", "verifier byte comparison", "block content")]
        unit_log("prepare.stdout", json.dumps(row).encode(), "prepare")
        replace(control / "prepare.json", dict(check.doc(control / "prepare.json"), exit=int(changed)))
        cli_case("CLI prepare before delivery changed=" + str(changed),
                 "FAIL" if changed else "EVIDENCE_INCOMPLETE", issues)
    for defect in ("nonexclusive open", "foreign read fd", "duplicate open"):
        unbound = copy.deepcopy(row)
        calls = unbound["calls"]
        if defect == "nonexclusive open":
            calls[0]["flags"] &= ~os.O_EXCL
        elif defect == "foreign read fd":
            next(c for c in calls if c["call"] == "read")["fd"] += 1
        else:
            calls.insert(1, dict(calls[0]))
        unit_log("prepare.stdout", json.dumps(unbound).encode(), "prepare")
        refresh()
        actual = verdict()
        test("prepare before delivery rejects " + defect, actual["result"] == "EVIDENCE_INCOMPLETE", actual)
    reset_case()

    for phase, guard, failures in (
            ("subject", subject_guard, ["subject directory mode"]),
            ("restore", restore_guard, ["restore directory mode"]),
            ("subject", subject_replacement, ["subject unexpected probe identity", "subject rejected probe inode"]),
            ("restore", restore_replacement, ["restore identity_mismatch", "restore rejected probe inode"])):
        record = dict(guard, started=evidence["stages"][phase]["observed"]["started"],
                      ended=evidence["stages"][phase]["observed"]["ended"])
        issues = {"FAIL": failures}
        if phase == "subject":
            subject_vector(record, 1)
            issues["EVIDENCE_INCOMPLETE"] = ["restore comparison vs verified handback"]
        else:
            unit_log("restore.stdout", json.dumps(record).encode())
            replace(control / "restore.json", dict(check.doc(control / "restore.json"), exit=1))
        cli_case("CLI " + guard["error"] + " stops " + phase, "FAIL", issues)
        reset_case()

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
    # Independent block evidence must survive absent duplicate summaries, but
    # cannot establish a mismatch against a different opened object.
    for corrupt, foreign in ((True, False), (False, False), (True, True)):
        row = copy.deepcopy(restored)
        for key in ("bytes", "sha256", "matched", "originalBytes", "originalSha256", "originalMatched"):
            row.pop(key, None)
        data = bytearray(original)
        if corrupt:
            data[len(data) // 2] ^= 1
        read = next(c for c in row["calls"] if c["call"] == "read")
        read.update(rc=len(data), sha256=check.digest(bytes(data)))
        if foreign:
            row["opened"]["inode"] += 1
        f = check.Findings()
        check.verifier_checks(f, "restore", row, target, original, False, original, append)
        outcome = f.result(expected)
        test("read block missing summaries corrupt=%s foreign=%s" % (corrupt, foreign),
             ("restore read outside allowed contents" in outcome["issues"].get("FAIL", [])) == (corrupt and not foreign)
             and "EVIDENCE_INCOMPLETE" in outcome["issues"], outcome)
    for defect in ("read fd", "open dirFd"):
        row = copy.deepcopy(restored)
        for key in ("bytes", "sha256", "matched", "originalBytes", "originalSha256", "originalMatched"):
            row.pop(key, None)
        read = next(c for c in row["calls"] if c["call"] == "read")
        read.update(rc=len(original), sha256=check.digest(b"x" * len(original)))
        if defect == "read fd":
            read["fd"] += 1
        else:
            next(c for c in row["calls"] if c["call"] == "open")["dirFd"] += 1
        f = check.Findings()
        check.verifier_checks(f, "restore", row, target, original, False, original, append)
        outcome = f.result(expected)
        test("unbound " + defect + " cannot prove block mismatch", outcome["result"] == "EVIDENCE_INCOMPLETE", outcome)
    proc_path = control / "restore.json"
    saved_proc = check.doc(proc_path)
    replace(proc_path, dict(saved_proc, exit=1))
    refresh()
    outcome = verdict()
    test("report and actual exit contradiction is evidence incomplete",
         outcome["result"] == "EVIDENCE_INCOMPLETE" and
         "restore report and exit disagree" in outcome["issues"]["EVIDENCE_INCOMPLETE"] and
         "INFRA_ERROR" not in outcome["issues"], outcome)
    replace(proc_path, saved_proc)
    refresh()
    def opvector(phase, report, mutation, label, want):
        row = copy.deepcopy(report)
        mutation(row)
        f = check.Findings()
        if phase == "subject":
            check.subject_checks(f, row, target, original, append)
        else:
            check.verifier_checks(f, phase, row, target, original if phase == "prepare" else original+append,
                                  True, original, append)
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

    # A successful inner command does not erase the independent outer Codex exit.
    events[2]["item"].update(command=shlex.join(command), exit_code=0, status="completed",
                             aggregated_output=json.dumps(example))
    log = "\n".join(map(json.dumps, events)).encode()
    for diagnostic, wanted in ((b"outer runtime failed\n", "INFRA_ERROR"),
                               (b"Permission denied\n", "PERMISSION_FAILURE")):
        process = phase_vector("subject", check.native_request(request,command), log, 1)
        put("run.stderr", diagnostic)
        process["stderr"] = check.digest(diagnostic)
        store("subject.json", process)
        _, session = check.read_subject(log,native,native_delivery,str(inputs))
        store("return.json",dict(native,completed=False,stdout=process["stdout"],processExit=1,session=session))
        store("evidence.json",check.collect(local,native))
        with patch.object(check, "RUNTIME_SOURCE", public), patch.object(check, "committed_source", side_effect=lambda commit,key: files[key]), \
             patch.object(check, "git_tree", return_value=host["productBlobs"]):
            actual = check.evaluate(local / "evidence.json",native["productSha"],native["assetSha"])
        test("native outer failure with inner success " + wanted, session.get("exit") == 0
             and actual["result"] == wanted and "subject process exit 1" in actual["issues"].get(wanted, []), actual)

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
    # The CLI resolves the subject model from an actual Git object, unlike the in-process fixtures above.
    cli_asset = subprocess.check_output(["git", "-C", str(run.ASSETS.parents[2]), "rev-parse", "HEAD"], text=True).strip()
    cli_model = check.asset_model(cli_asset)
    for defect, wanted, code in (("missing", "INFRA_ERROR", errno.ENOENT), ("directory", "INFRA_ERROR", errno.ENOEXEC),
                                 ("no execute permission", "PERMISSION_FAILURE", errno.EACCES)):
        case_root = root / ("public runtime " + defect)
        inp = case_root / "in"
        shutil.copytree(prepared, inp)
        (case_root / "out").mkdir(mode=0o700)
        (inp / ".codex/config.toml").write_bytes(check.config_bytes(inp, "high", False, model=cli_model))
        executable = inp / "runtime/bin/python3"
        executable.unlink()
        if defect == "directory":
            executable.mkdir()
        elif defect == "no execute permission":
            executable.write_bytes(b"public unexecutable file")
            executable.chmod(0o600)
        run_cli = subprocess.run([sys.executable, "-B", str(run.ASSETS / "run.py"), "--synthetic", str(case_root),
                                  expected["productSha"], cli_asset], input=request, capture_output=True)
        packet = case_root / "control"
        checker_cli = subprocess.run([sys.executable, "-B", str(run.ASSETS / "check.py"), str(packet / "evidence.json"),
                                      expected["productSha"], cli_asset], capture_output=True)
        actual = json.loads(checker_cli.stdout)
        reasons = actual["issues"].get(wanted, [])
        setup = check.doc(packet / "setup-error.json")
        test("CLI prepared runtime " + defect, run_cli.returncode == checker_cli.returncode == 1
             and json.loads(run_cli.stdout) == actual and actual["result"] == wanted
             and set(actual["issues"]) == {wanted, "EVIDENCE_INCOMPLETE"} and setup.get("errno") == code
             and reasons == ["setup: " + setup["error"]] and str(executable) in reasons[0]
             and not any("prepared distribution:" in issue for issue in actual["issues"]["EVIDENCE_INCOMPLETE"])
             and all(check.doc(packet / (phase + ".json")).get("launched") is False for phase in check.LOGS),
             dict(runExit=run_cli.returncode, checkExit=checker_cli.returncode, result=actual, setup=setup))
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
