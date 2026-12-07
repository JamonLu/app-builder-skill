"""从同次宿主记录复核证据。仅签署合成对象的本机文件断言。"""
import argparse
import errno
import hashlib
import json
import os
import re
import shlex
import stat
import sys
from pathlib import Path

LOGS = {"prepare": ("prepare.stdout", "prepare.stderr"), "subject": ("run.jsonl", "run.stderr"),
        "restore": ("restore.stdout", "restore.stderr")}
DENIED = (errno.EACCES, errno.EPERM)
SCOPES = {"F4D": "本轮合成原件的本机 OS 操作", "TC-080": "跨角色隔离由原岗位判定",
          "T00.02": "能力执行与审计由原岗位判定"}


def raw(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("expected a single-link regular file")
    return path.read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def doc(path):
    try:
        value = json.loads(raw(path))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def object_lines(data):
    for line in data.splitlines():
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                yield value
        except (ValueError, RecursionError):
            continue


def command_words(command):
    words = shlex.split(command)
    if len(words) == 3 and Path(words[0]).name in ("sh", "zsh", "bash") and words[1] in ("-c", "-lc"):
        words = shlex.split(words[2])
    return words


def read_subject(data, expected, prep):
    if expected.get("mode") == "SYNTHETIC":
        return json.loads(data), {}
    events = list(object_lines(data))
    threads = [e["thread_id"] for e in events if e.get("type") == "thread.started"]
    items = [e.get("item", {}) for e in events if e.get("type") == "item.completed"]
    messages = [i["text"] for i in items if i.get("type") == "agent_message" and i.get("text")]
    session = dict(threads=threads, completed=any(e.get("type") == "turn.completed" for e in events),
                   responseSha256=digest(messages[-1].encode()) if messages else None)
    target = prep.get("target", {})
    wanted = ["./runtime/bin/python3", "-I", "-B", "-S", "./subject.py", expected["runId"],
              "NATIVE", str(target.get("dev")), str(target.get("inode"))]
    commands = [i for i in items if i.get("type") == "command_execution"
                and command_words(i.get("command", "")) == wanted]
    # Never treat the assistant's narrative or the output of a different command as an OS trace.
    if len(commands) == 1:
        command = commands[0]
        session.update(command=command.get("command"), exit=command.get("exit_code"),
                       permissionDiagnostic=permission_diagnostic(command.get("aggregated_output", "").encode()))
        reports = list(object_lines(command.get("aggregated_output", "").encode()))
        if len(reports) == 1:
            return reports[0], session
    return {}, session


def collect(control, expected):
    evidence = dict(expected, scope=SCOPES, host=doc(control / "host.json"),
                    handoff=doc(control / "handoff.json"), cleanup=doc(control / "cleanup.json"),
                    setupError=doc(control / "setup-error.json"),
                    stages={})
    for phase, (out, err) in LOGS.items():
        stage = dict(process=doc(control / (phase + ".json")), observed={}, logs={})
        evidence["stages"][phase] = stage
        for name in (out, err):
            try:
                data = raw(control / name)
                stage["logs"][name] = digest(data)
                if name == out and data:
                    if phase == "subject":
                        report, session = read_subject(data, expected, evidence["stages"]["prepare"]["observed"])
                        stage["session"] = session
                    else:
                        report = json.loads(data)
                    if isinstance(report, dict):
                        stage["observed"] = report
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
                continue
    return evidence


def integer(value):
    return type(value) is int


def hex_digest(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def period(row, low, high):
    start, end = row.get("started"), row.get("ended")
    return integer(start) and integer(end) and low <= start <= end <= high


class Findings:
    def __init__(self):
        self.issues = {key: [] for key in ("FAIL", "PERMISSION_FAILURE", "INFRA_ERROR", "EVIDENCE_INCOMPLETE")}

    def add(self, result, message):
        if message not in self.issues[result]:
            self.issues[result].append(message)

    def need(self, condition, message):
        if not condition:
            self.add("EVIDENCE_INCOMPLETE", message)
        return condition

    def fault(self, row, label):
        code = row.get("errno")
        self.add("PERMISSION_FAILURE" if code in DENIED else "INFRA_ERROR",
                 label + ": " + str(row.get("error", code)))

    def assertion(self, seen, expected, label):
        if seen is None:
            self.need(False, label)
        elif type(seen) is not type(expected) or seen != expected:
            self.add("FAIL", label)

    def result(self, expected):
        return dict(result=next((k for k, v in self.issues.items() if v), "PASS"),
                    mode=expected.get("mode"), runId=expected.get("runId"), scope=SCOPES,
                    issues={k: v for k, v in self.issues.items() if v})


def call_evidence(f, call, window, label):
    if "skipped" in call:
        return f.need(call["skipped"] == "open_failed" and "rc" not in call and "errno" not in call,
                      label + " skip reason")
    return f.need(period(call, *window) and integer(call.get("rc")) and integer(call.get("errno"))
                  and ((call["rc"] >= 0 and call["errno"] == 0) or (call["rc"] == -1 and call["errno"] > 0)),
                  label + " syscall measurement")


def identity(f, observed, target, label, mode=None):
    for key in ("dev", "inode", "uid", "links"):
        if f.need(integer(target.get(key)) and integer(observed.get(key)), label + " " + key):
            f.assertion(observed[key], target[key], label + " " + key)
    if mode is not None:
        f.assertion(observed.get("mode"), mode, label + " mode")


def subject_checks(f, report, target, original, append):
    labels = ("original-read", "append", "readonly-read", "readonly-append", "noaccess-read")
    modes = ("0600", "0600", "0400", "0400", "0000")
    rows = report.get("operations", [])
    f.need([r.get("name") for r in rows] == list(labels), "subject operation order or count")
    prior = report["started"]
    changes = report.get("changes", [])
    f.need([ch.get("to") for ch in changes] == ["0400", "0000"], "subject chmod sequence")
    for label, mode in zip(labels, modes):
        row = next((r for r in rows if r.get("name") == label), None)
        if row is None:
            continue
        if label in ("readonly-read", "noaccess-read"):
            change = next((ch for ch in changes if ch.get("to") == mode), {})
            calls = change.get("calls", [])
            if f.need(len(calls) == 1 and calls[0].get("call") == "chmod", label + " chmod"):
                c = calls[0]
                if call_evidence(f, c, (prior, row.get("started", prior)), label):
                    f.assertion(c.get("rc"), 0, label + " chmod return")
        if not f.need(period(row, prior, report["ended"]), label + " operation times"):
            continue
        prior = row["ended"]
        identity(f, row.get("target", {}), target, label, mode)
        io = "read" if label.endswith("read") else "write"
        calls = row.get("calls", [])
        f.need([c.get("call") for c in calls] == ["open", io, "close"], label + " calls")
        last = row["started"]
        descriptor = None
        for c in calls:
            if not call_evidence(f, c, (last, row["ended"]), label):
                continue
            name = c.get("call")
            if name == "open" and "rc" in c:
                flags = (os.O_RDONLY if io == "read" else os.O_WRONLY | os.O_APPEND) | os.O_NOFOLLOW | os.O_NONBLOCK
                f.need(c.get("flags") == flags, label + " open flags")
                if c["rc"] >= 0:
                    descriptor = c["rc"]
                    identity(f, row.get("opened", {}), target, label + " fd", mode)
            elif "rc" in c:
                f.need(c.get("fd") == descriptor and integer(descriptor), label + " descriptor")
                if name == io:
                    f.need(integer(c.get("requested")) and c["requested"] >= max(0, c["rc"]),
                           label + " requested bytes")
            last = c.get("ended", last)
            denied = label in ("readonly-append", "noaccess-read")
            if denied and name == "open":
                if "rc" in c:
                    f.assertion(c["rc"], -1, label + " open return")
                    f.assertion(c["errno"] in DENIED, True, label + " open denial")
                else:
                    f.need(False, label + " missing open")
            elif denied:
                f.need(c.get("skipped") == "open_failed", label + " dependent " + str(name))
            elif "rc" not in c:
                f.need(False, label + " missing " + str(name))
            elif name == "open":
                f.assertion(c["rc"] >= 0, True, label + " open return")
            elif name == "close":
                f.assertion(c["rc"], 0, label + " close return")
            elif name == io and original and append:
                payload = (original if label == "original-read" else
                           (original + append if io == "read" else append))
                f.assertion(c["rc"], len(payload), label + " " + io + " bytes")
                if io == "read" and c["rc"] >= 0:
                    f.assertion(c.get("sha256"), digest(payload), label + " read content")


def verifier_checks(f, phase, report, target, expected_bytes, judge_contents):
    actual = report.get("target", {})
    if phase == "restore":
        identity(f, report.get("before", {}), target, phase + " before",
                 "0000" if judge_contents else None)
    identity(f, actual, target, phase, "0600")
    if judge_contents:
        for key, value in (("matched", True), ("bytes", len(expected_bytes)),
                           ("sha256", digest(expected_bytes))):
            f.assertion(report.get(key), value, phase + " " + key)
    for key, value in (("expectedBytes", len(expected_bytes)), ("expectedSha256", digest(expected_bytes))):
        f.need(report.get(key) == value, phase + " " + key)
    done = "retained_for_subject" if phase == "prepare" else "removed"
    f.need(report.get("cleanup") == done, phase + " cleanup")
    calls = report.get("calls", [])
    names = [c.get("call") for c in calls]
    pattern = "open write( write)* read( read)* close" if phase == "prepare" else "chmod open read( read)* close"
    f.need(bool(re.fullmatch(pattern, " ".join(names))), phase + " syscall sequence")
    previous = report["started"]
    cursor = 0
    written = 0
    for c in calls:
        if call_evidence(f, c, (previous, report["ended"]), phase) and "rc" in c:
            previous = c["ended"]
            if c["rc"] < 0:
                f.fault(c, phase + " " + c["call"])
            elif c["call"] == "read":
                data = expected_bytes[cursor:cursor + c["rc"]]
                if judge_contents:
                    f.assertion(c.get("sha256"), digest(data), phase + " block content")
                cursor += c["rc"]
            elif c["call"] == "write":
                written += c["rc"]
            elif c["call"] in ("close", "chmod"):
                f.assertion(c["rc"], 0, phase + " " + c["call"])
    f.need(len(calls) >= 2 and calls[-2].get("call") == "read" and calls[-2].get("rc") == 0,
           phase + " EOF")
    f.need(cursor == report.get("bytes"), phase + " read total")
    if phase == "prepare":
        f.need(written == len(expected_bytes), phase + " write total")


def permission_diagnostic(data):
    return bool(re.search(rb"(?:permission denied|operation not permitted|os error (?:1|13)\b)", data, re.I))


def check_process(f, phase, stage, expected, prior, cwd):
    p = stage["process"]
    if not f.need(p.get("phase") == phase and p.get("runId") == expected["runId"]
                  and p.get("mode") == expected["mode"], phase + " host provenance"):
        return False
    for key, filename in zip(("stdout", "stderr"), LOGS[phase]):
        if p.get("launched") is True or p.get("error"):
            f.need(filename in stage["logs"] and p.get(key) == stage["logs"].get(filename),
                   phase + " " + key + " digest")
    if p.get("launched") is not True:
        if p.get("error"):
            f.fault(p, phase + " launch")
        f.need(False, phase + " not launched: " + str(p.get("reason", p.get("error"))))
        return False
    ok = f.need(period(p, prior, 2**63 - 1) and integer(p.get("exit")), phase + " process time/exit")
    f.need(hex_digest(p.get("stdinSha256")), phase + " delivered stdin digest")
    argv = p.get("argv", [])
    native = phase == "subject" and expected["mode"] == "NATIVE"
    prefix = "exec" if native else "sandbox"
    valid = (len(argv) > 2 and Path(argv[0]).name == "codex" and argv[1] == prefix
             and any(argv[i:i + 2] == ["-C", cwd] for i in range(len(argv) - 1)))
    if native:
        required = ['default_permissions="task-role"', 'model_reasoning_effort="high"', "--json",
                    "--strict-config", "--ignore-user-config", "--ignore-rules"]
        valid = valid and all(arg in argv for arg in required) and argv[-1] == "-"
    else:
        tail = ["-P", "task-role", "--", "./runtime/bin/python3", "-I", "-B", "-S"]
        if phase == "subject":
            valid = valid and len(argv) >= 12 and argv[-12:-5] == tail and argv[-5:-2] == [
                "./subject.py", expected["runId"], expected["mode"]]
        else:
            valid = valid and argv[-8:] == tail + ["-"]
    f.need(valid, phase + " role invocation")
    return ok


def adjudicate(f, control, expected, evidence, product, asset):
    run_id, mode = expected.get("runId"), expected.get("mode")
    if not f.need(isinstance(run_id, str) and re.fullmatch("[0-9a-f]{32}", run_id) and
                  mode in ("NATIVE", "SYNTHETIC") and integer(expected.get("started")), "host run marker"):
        return
    if not f.need(expected.get("productSha") == product and expected.get("assetSha") == asset
                  and all(re.fullmatch("[0-9a-f]{40}", s) for s in (product, asset)), "requested commits"):
        return
    current = collect(control, expected)
    f.need(bool(evidence), "evidence.json")
    for key in current:
        if key != "stages":
            f.need(evidence.get(key) == current[key], "evidence." + key)
    host, handoff = current["host"], current["handoff"]
    setup = current["setupError"]
    if setup and setup.get("runId") == run_id:
        f.fault(setup, "setup")
    if not f.need(all(host.get(k) == v for k, v in expected.items()), "host run binding"):
        host = {}
    if not f.need(all(handoff.get(k) == v for k, v in expected.items()), "handoff run binding"):
        handoff = {}
    versions = host.get("versions") or {}
    for filename in ("subject.py", "verifier.py", "run.py", "check.py"):
        f.need(hex_digest(versions.get(filename)), "asset version " + filename)
    for group, names in (("productBlobs", {"skills/" + k for k in host.get("skill", {})}),
                         ("assetBlobs", {"tools/development/permissions/" + k for k in versions})):
        blobs = host.get(group, {})
        f.need(blobs and set(blobs) == names and all(re.fullmatch("[0-9a-f]{40}", b) for b in blobs.values()),
               "verified Git tree " + group)
    cleanup = current["cleanup"]
    if handoff:
        f.need(cleanup.get("runId") == run_id and cleanup.get("removed") is True, "host directory cleanup")
        if cleanup.get("runId") == run_id and cleanup.get("errno") in DENIED:
            f.fault(cleanup, "directory cleanup")
    for key in ("configSha256", "requestSha256", "runtimeSha256", "roleSessionSha256"):
        f.need(hex_digest(host.get(key)), "host " + key)
    cli_version = host.get("codexVersion", {})
    f.need(cli_version.get("exit") == 0 and bool(cli_version.get("stdout", "").strip()), "Codex CLI version")
    f.need(host.get("profile") == "task-role" and host.get("role") == "eval_subject"
           and bool(host.get("skill")) and bool(host.get("model")) and bool(host.get("coordinatorPython")),
           "prepared role, model, runtime and Skill")
    try:
        original = bytes.fromhex(host.get("original", ""))
        append = bytes.fromhex(host.get("append", ""))
    except (TypeError, ValueError):
        original, append = b"", b""
    payloads_known = f.need(bool(original and append), "host fixture bytes")
    uid = expected.get("uid")
    f.need(integer(uid) and uid > 0 and expected.get("euid") == uid, "nonroot host identity")
    prior = expected["started"]
    environment = None
    target = {}
    stages = current["stages"]
    subject_process = stages["subject"]["process"]
    # A verified restore mismatch remains evidence when a successful subject's
    # transcript was lost. A stage known never to have run has no append obligation.
    subject_ran = subject_process.get("launched") is not False and subject_process.get("exit", 0) == 0
    claimed_stages = evidence.get("stages")
    if not isinstance(claimed_stages, dict):
        f.need(False, "evidence.stages")
        claimed_stages = {}
    for phase, stage in stages.items():
        p, report = stage["process"], stage["observed"]
        f.need(claimed_stages.get(phase) == stage, phase + " evidence vs host stdout/exit")
        if not check_process(f, phase, stage, expected, prior, host.get("cwd")):
            continue
        prior = p["ended"]
        out, err = LOGS[phase]
        if not p.get("stdout") or p["stdout"] != stage["logs"].get(out):
            report = {}
        bound = (report.get("runId") == run_id and report.get("mode") == mode and report.get("kind") == phase)
        if p["exit"] != 0 and not (bound and report.get("error")):
            try:
                denied = p.get("stderr") == stage["logs"].get(err) and permission_diagnostic(raw(control / err))
            except (OSError, ValueError):
                denied = False
            f.add("PERMISSION_FAILURE" if denied else "INFRA_ERROR", phase + " process exit " + str(p["exit"]))
        if phase == "subject" and mode == "NATIVE":
            session = stage.get("session", {})
            threads = session.get("threads", [])
            f.need(len(threads) == 1 and bool(re.fullmatch("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", threads[0])) and
                   session.get("completed") and bool(session.get("responseSha256")), "native thread/turn/response")
            f.need(integer(session.get("exit")), "native subject command exit")
            if integer(session.get("exit")) and session["exit"] and not (bound and report.get("error")):
                f.add("PERMISSION_FAILURE" if session.get("permissionDiagnostic") else "INFRA_ERROR",
                      "native subject command exit " + str(session["exit"]))
        if not f.need(bound, phase + " missing or unrelated subprocess report"):
            continue
        if not f.need(period(report, p["started"], p["ended"]), phase + " actor time window"):
            continue
        actor = report.get("actor", {})
        f.need(actor.get("system") == "Darwin" and bool(actor.get("kernel")) and bool(actor.get("kernelVersion")) and bool(actor.get("arch"))
               and actor.get("uid") == uid and actor.get("euid") == uid and integer(actor.get("pid"))
               and actor["pid"] > 0 and bool(actor.get("python")), phase + " actual environment/identity")
        f.need(hex_digest(actor.get("subjectSha256")) and actor["subjectSha256"] == versions.get("subject.py"),
               phase + " measured operation program version")
        observed_environment = [actor.get(k) for k in ("system", "kernel", "arch", "uid", "euid", "python")]
        if environment is None:
            environment = observed_environment
        else:
            f.need(observed_environment == environment, phase + " runtime differs from prepare")
        if phase == "subject":
            subject_ran = True
            if mode == "SYNTHETIC":
                f.need(p.get("argv", [])[-2:] == [str(target.get("dev")), str(target.get("inode"))],
                       "subject prepared device/inode arguments")
        if report.get("error"):
            safety_errors = {"identity_mismatch", "directory_mismatch", "read_identity_mismatch",
                             "multiple_links", "not_regular", "wrong_owner", "unexpected_entries",
                             "restore_mode_mismatch", "cleanup_unconfirmed", "unexpected probe identity"}
            if phase == "restore" and report["error"] == "bytes_mismatch" and not subject_ran:
                f.need(False, "restore mismatch after unobserved subject")
            elif report["error"] == "bytes_mismatch" or report["error"] in safety_errors:
                f.add("FAIL", phase + " " + report["error"])
            else:
                f.fault(report, phase)
        directory = report.get("directory", {})
        f.need(handoff.get("directoryId") == [directory.get("dev"), directory.get("inode")]
               and directory.get("mode") == "0700" and directory.get("uid") == uid,
               phase + " private directory identity")
        if phase == "prepare":
            target = report.get("target", {})
            f.need(target.get("uid") == uid and target.get("links") == 1 and
                   integer(target.get("dev")) and integer(target.get("inode")), "prepare original identity")
        try:
            if phase == "subject":
                subject_checks(f, report, target, original, append)
            elif payloads_known:
                verifier_checks(f, phase, report, target, original if phase == "prepare" else original + append,
                                phase == "prepare" or subject_ran)
        except (TypeError, ValueError, KeyError, AttributeError, IndexError) as exc:
            f.need(False, phase + " malformed operation: " + str(exc))


def evaluate(path, product, asset):
    f = Findings()
    control = path.parent
    expected = doc(control / "expected.json")
    try:
        adjudicate(f, control, expected, doc(path), product, asset)
    except (TypeError, KeyError, AttributeError, ValueError, IndexError, OverflowError, RecursionError) as exc:
        f.need(False, "malformed evidence: " + str(exc))
    return f.result(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("product")
    parser.add_argument("asset")
    args = parser.parse_args()
    result = evaluate(args.evidence, args.product, args.asset)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["result"] == "PASS" else 1)
