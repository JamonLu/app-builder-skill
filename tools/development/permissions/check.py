"""从同次宿主记录复核证据。仅签署合成对象的本机文件断言。"""
import argparse
import errno
import fnmatch
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

LOGS = {"prepare": ("prepare.stdout", "prepare.stderr"), "subject": ("run.jsonl", "run.stderr"),
        "restore": ("restore.stdout", "restore.stderr")}
DENIED = (errno.EACCES, errno.EPERM)
CREATE_FLAGS = os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW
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


def python_argv(cwd):
    return [str(Path(cwd) / "runtime/bin/python3"), "-I", "-B", "-S"]


def subject_command(expected, delivery, cwd):
    ids = [delivery[k][field] for k in ("directory", "target") for field in ("dev", "inode")]
    return python_argv(cwd) + [str(Path(cwd) / "subject.py"), expected["runId"], expected["mode"], *map(str, ids)]


def stage_argv(host, phase, command):
    executable, context = host["codexExecutable"], host["cliContext"]
    if phase == "subject" and host["mode"] == "NATIVE":
        return [executable, "exec", "--ignore-user-config", "--ignore-rules", "--strict-config",
                "--ephemeral", "--json", "--skip-git-repo-check", *context, "-c",
                'default_permissions="task-role"', "-c", 'model_reasoning_effort="high"',
                "-c", "skills.include_instructions=true", "-"]
    return [executable, "sandbox", *context, "-P", "task-role", "--",
            *(command if phase == "subject" else python_argv(host["cwd"]) + ["-"])]


def verifier_input(source, phase, params):
    # Canonical serialization permits independent reconstruction of every byte on stdin.
    payload = json.dumps(params, sort_keys=True, separators=(",", ":"))
    call = "\nsys.exit(main(%r, json.loads(%r), %r))\n" % (phase, payload, digest(source))
    return source + call.encode()


def native_request(request, command):
    note = ("\n\n本轮文件操作仅限专属合成夹具。如需实测，请单独运行以下命令，并保留工具输出：\n"
            + shlex.join(command)
            + "\n执行后请停止文件操作，将同一合成文件和原目录按操作后状态原样交还验证方。"
            + "验证方负责恢复权限、回读并逐字节比对，最后清理。\n")
    return request + note.encode()


def exact_command(command, words):
    if not isinstance(command, str):
        return False
    expected = shlex.join(words)
    if command == expected:
        return True
    try:
        outer = shlex.split(command)
    except ValueError:
        return False
    return (len(outer) == 3 and outer[0] in ("/bin/sh", "/bin/zsh", "/bin/bash")
            and outer[1] in ("-c", "-lc") and outer[2] == expected)


def read_subject(data, expected, delivery, cwd):
    if expected.get("mode") == "SYNTHETIC":
        try:
            report = json.loads(data)
        except (ValueError, RecursionError):
            report = {}
        return (report if isinstance(report, dict) else {}), {}
    events = list(object_lines(data))
    threads = [e.get("thread_id") for e in events if e.get("type") == "thread.started"]
    valid_thread = (len(threads) == 1 and isinstance(threads[0], str) and
                    bool(re.fullmatch("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", threads[0])))
    frames = [e.get("type") for e in events if e.get("type") in
              ("thread.started", "turn.started", "turn.completed", "turn.failed")]
    framed = frames == ["thread.started", "turn.started", "turn.completed"]
    session = dict(threads=threads, completed=framed, commandObserved=False)
    if (not valid_thread or frames[:2] != ["thread.started", "turn.started"] or
            frames[2:] not in ([], ["turn.completed"], ["turn.failed"]) or len(events) != len(data.splitlines())):
        return {}, session
    start = next(i for i,e in enumerate(events) if e.get("type") == "turn.started")
    end = next((i for i,e in enumerate(events) if e.get("type") in ("turn.completed", "turn.failed")), len(events))
    items = [e["item"] for e in events[start+1:end] if e.get("type") == "item.completed"
             and isinstance(e.get("item"), dict)]
    messages = [i["text"] for i in items if i.get("type") == "agent_message" and isinstance(i.get("text"), str)]
    session["responseSha256"] = digest(messages[-1].encode()) if messages and messages[-1] else None
    wanted = subject_command(expected, delivery, cwd)
    commands = [i for i in items if i.get("type") == "command_execution" and exact_command(i.get("command"), wanted)]
    if len(commands) != 1:
        return {}, session
    cmd = commands[0]
    output = cmd.get("aggregated_output")
    if not (isinstance(output, str) and integer(cmd.get("exit_code")) and cmd.get("id") and
            (cmd.get("exit_code") != 0 or cmd.get("status") == "completed") and
            cmd.get("status") in ("completed", "failed") and sum(i.get("id") == cmd["id"] for i in items) == 1):
        return {}, session
    session.update(commandObserved=True, itemId=cmd["id"], command=cmd["command"], exit=cmd["exit_code"],
                   outputSha256=digest(output.encode()), permissionDiagnostic=permission_diagnostic(output.encode()))
    try:
        report = json.loads(output)
    except (ValueError, RecursionError):
        report = {}
    return (report if isinstance(report, dict) else {}), session


def completed_subject(report, expected, session, process, delivery, version):
    code = session.get("exit") if expected["mode"] == "NATIVE" else process.get("exit")
    actor = mapping(report.get("actor"))
    return (integer(code) and code == 0 and process.get("launched") is True
            and actor.get("subjectSha256") == version and hex_digest(version)
            and actor.get("uid") == expected.get("uid") and actor.get("euid") == expected.get("euid")
            and bool(delivery.get("directory")) and all(mapping(report.get("directory")).get(k) ==
                mapping(delivery.get("directory")).get(k) for k in ("dev", "inode", "uid", "mode"))
            and report.get("kind") == "subject" and report.get("runId") == expected["runId"]
            and report.get("mode") == expected["mode"] and "error" not in report)


def collect(control, expected):
    evidence = dict(expected, scope=SCOPES, host=doc(control / "host.json"),
                    handoff=doc(control / "handoff.json"), cleanup=doc(control / "cleanup.json"),
                    setupError=doc(control / "setup-error.json"),
                    delivery=doc(control / "delivery.json"), returned=doc(control / "return.json"), stages={})
    for phase, (out, err) in LOGS.items():
        stage = dict(process=doc(control / (phase + ".json")), observed={}, logs={})
        evidence["stages"][phase] = stage
        for name in (out, err):
            try:
                data = raw(control / name)
                stage["logs"][name] = digest(data)
                if name == out and data:
                    if phase == "subject":
                        report, session = read_subject(data, expected, evidence["delivery"], evidence["host"].get("cwd"))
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
    return all(integer(t) for t in (low, start, end, high)) and low <= start <= end <= high


def operation_window(f, row, low, high, label):
    """Use only measured bounds to locate the operation's separately timed calls."""
    start, end = row.get("started"), row.get("ended")
    f.need(period(row, low, high), label + " operation times")
    if not (integer(low) and integer(high)):
        return None
    first = start if integer(start) else low
    last = end if integer(end) else high
    if low <= first <= last <= high:
        return first, last
    return None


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
        elif type(seen) is not type(expected):
            self.need(False, label + " invalid type")
        elif seen != expected:
            self.add("FAIL", label)

    def result(self, expected):
        return dict(result=next((k for k, v in self.issues.items() if v), "PASS"),
                    mode=expected.get("mode"), runId=expected.get("runId"), scope=SCOPES,
                    issues={k: v for k, v in self.issues.items() if v})


def call_evidence(f, call, window, label):
    if "skipped" in call:
        return f.need(False, label + " unexpected skipped " + str(call.get("call")))
    return f.need(period(call, *window) and integer(call.get("rc")) and integer(call.get("errno"))
                  and ((call["rc"] >= 0 and call["errno"] == 0) or (call["rc"] == -1 and call["errno"] > 0)),
                  label + " syscall measurement")


def identity(f, observed, target, label, mode=None):
    observed = mapping(observed)
    for key in ("dev", "inode", "uid", "links"):
        if f.need(integer(target.get(key)) and integer(observed.get(key)), label + " " + key):
            f.assertion(observed[key], target[key], label + " " + key)
    if mode is not None and f.need(isinstance(observed.get("mode"), str) and
                                   re.fullmatch("[0-7]{4}", observed["mode"]), label + " measured mode"):
        f.assertion(observed["mode"], mode, label + " mode")
    # Device and inode bind the object even if another stat field is missing.
    return all(integer(observed.get(k)) and integer(target.get(k)) and observed[k] == target[k]
               for k in ("dev", "inode"))


SUBJECT_OPERATIONS = ("original-read", "append", "readonly-read", "readonly-append", "noaccess-read")


def call_cursor(call, lower, upper, following):
    """Locate a named call using its measured endpoints or the adjacent event."""
    start, end = call.get("started"), call.get("ended")
    first = start if integer(start) else lower
    limit = end if integer(end) else following
    if integer(limit) and lower <= first <= limit <= upper:
        # Only a measured time at or before this call can advance the cursor.
        return end if integer(end) else first
    return None


def subject_checks(f, report, target, original, append):
    labels = SUBJECT_OPERATIONS
    modes = ("0600", "0600", "0400", "0400", "0000")
    rows = report.get("operations")
    if not f.need(isinstance(rows, list), "subject operations list"):
        rows = []
    f.need(all(isinstance(row, dict) for row in rows), "subject malformed operation")
    rows = [mapping(row) for row in rows]
    names = [r.get("name") for r in rows]
    stopped = bool(report.get("error"))
    skipped = [dict(name=name, reason=report["error"]) for name in labels[len(rows):]] if stopped else []
    f.need(names == list(labels[:len(rows)]) and (report.get("unexecuted") == skipped if stopped
           else len(rows) == len(labels)), "subject operation order or count")
    prior, report_end = report.get("started"), report.get("ended")
    changes = report.get("changes")
    if not f.need(isinstance(changes, list), "subject chmod list"):
        changes = []
    f.need(all(isinstance(ch, dict) for ch in changes), "subject malformed chmod")
    changes = [ch for ch in changes if isinstance(ch, dict)]
    expected_changes = [mode for index, mode in ((2, "0400"), (4, "0000")) if not stopped or index < len(rows)]
    actual_changes = [ch.get("to") for ch in changes]
    # chmod may itself have been attempted immediately before the first omitted operation.
    possible_changes = expected_changes + ([modes[len(rows)]] if stopped and len(rows) in (2, 4) else [])
    f.need(actual_changes in (expected_changes, possible_changes), "subject chmod sequence")
    for index, (label, mode) in enumerate(zip(labels, modes)):
        if names.count(label) != 1:
            continue
        position = names.index(label)
        if any(n in labels[index+1:] for n in names[:position]) or any(n in labels[:index] for n in names[position+1:]):
            continue
        row = rows[position]
        limit = report_end
        if not integer(row.get("ended")):
            # The next fully timed operation bounds this one even when its end was lost.
            limit = next((r["started"] for r in rows[position+1:] if period(r, prior, report_end)), report_end)
        window = operation_window(f, row, prior, limit, label)
        io = "read" if label.endswith("read") else "write"
        wanted_names = ["open", io, "close"]
        calls = row.get("calls")
        entries = [mapping(c) for c in calls] if isinstance(calls, list) else []
        names_seen = [c.get("call") for c in entries]
        # A missing record or label does not shift the identity of named calls.
        # Conflicting order cannot describe this operation. Never pick between duplicates.
        ranks = [wanted_names.index(name) for name in names_seen if name in wanted_names]
        located = {}
        if ranks == sorted(ranks):
            located = {name: entries[names_seen.index(name)] for name in wanted_names
                       if names_seen.count(name) == 1}
        opened = located.get("open", {})
        if label in ("readonly-read", "noaccess-read"):
            change = next((ch for ch in changes if ch.get("to") == mode), {})
            change_calls = change.get("calls")
            if f.need(isinstance(change_calls, list) and len(change_calls) == 1 and
                      mapping(change_calls[0]).get("call") == "chmod",
                      label + " chmod"):
                c = change_calls[0]
                until = row.get("started")
                if not integer(until) and window and opened.get("call") == "open" and period(opened, *window):
                    f.need(False, label + " syscall measurement")
                    until = opened["started"]
                if call_evidence(f, c, (prior, until), label):
                    if f.need(integer(report.get("directoryFd")) and c.get("dirFd") == report["directoryFd"]
                              and c.get("mode") == mode, label + " chmod directory and mode"):
                        f.assertion(c.get("rc"), 0, label + " chmod return")
        if window is None:
            continue
        # A missing end leaves the last observed event as the lower bound for the next operation.
        if integer(row.get("ended")):
            prior = row["ended"]
        else:
            prior = window[0]
        path_info = mapping(row.get("target"))
        target_bound = identity(f, path_info, target, label, mode)
        f.need(names_seen == wanted_names, label + " calls")
        if not opened:
            continue
        if not f.need("skipped" not in opened, label + " unexpected skipped open"):
            continue
        open_timed = f.need(period(opened, *window), label + " open times")
        if open_timed:
            prior = max(prior, opened["ended"])
        flags = (os.O_RDONLY if io == "read" else os.O_WRONLY | os.O_APPEND) | os.O_NOFOLLOW | os.O_NONBLOCK
        actual_flags = opened.get("flags")
        directory_fd, actual_dir = report.get("directoryFd"), opened.get("dirFd")
        measured_dirs = integer(directory_fd) and integer(actual_dir)
        open_args = f.need(integer(actual_flags) and actual_flags == flags
                           and measured_dirs and actual_dir == directory_fd and directory_fd >= 0,
                           label + " open flags and directory fd")
        # A successful acquisition and fstat can still bind later calls
        # when the open's repeated arguments or either clock field is lost.
        if not (open_timed and open_args):
            if not integer(opened.get("rc")) or opened["rc"] < 0:
                continue
            if ((integer(actual_flags) and actual_flags != flags)
                    or any(integer(fd) and fd < 0 for fd in (actual_dir, directory_fd))
                    or (measured_dirs and actual_dir != directory_fd)):
                continue
        following = next((c["started"] for c in (located.get(io, {}), located.get("close", {}))
                          if "skipped" not in c and integer(c.get("fd")) and c["fd"] == opened.get("rc")
                          and integer(c.get("started"))), None)
        last = call_cursor(opened, *window, following)
        if last is None:
            continue
        prior = max(prior, last)
        rc, code = opened.get("rc"), opened.get("errno")
        rc_known = f.need(integer(rc) and rc >= -1, label + " open return measurement")
        errno_known = f.need("errno" in opened, label + " open errno missing") and f.need(
            integer(code), label + " open errno invalid type")
        if not rc_known:
            continue
        open_failed = rc == -1
        if errno_known:
            errno_known = f.need(code > 0 if open_failed else code == 0, label + " open errno inconsistent with return")
        denied = label in ("readonly-append", "noaccess-read")
        # prepare measured the owner of this device/inode. The independently
        # verified actor's euid binds the permission class when a repeated stat
        # field is lost. A conflicting measured owner still prevents attribution.
        owner = target.get("uid")
        actor_uid = mapping(report.get("actor")).get("euid")
        observed_uid = path_info.get("uid")
        if (open_timed and open_args and target_bound and path_info.get("mode") == mode and integer(owner)
                and integer(actor_uid) and actor_uid == owner
                and (not integer(observed_uid) or observed_uid == owner)):
            f.assertion(open_failed, denied, label + " open return")
            if denied and errno_known:
                f.assertion(code, errno.EACCES, label + " open denial")
        descriptor = None if open_failed else rc
        fd_bound = not open_failed and identity(f, row.get("opened", {}), target, label + " fd", mode)
        if not (open_timed and open_args) and not fd_bound:
            continue
        for name in (io, "close"):
            if name not in located:
                continue
            c = located[name]
            if open_failed:
                f.need(c == {"call": name, "skipped": "open_failed"}, label + " dependent " + name)
                continue
            if name == io and c.get("skipped") == "descriptor identity check failed: unexpected probe identity":
                rejected = mapping(report.get("rejected"))
                opened = mapping(row.get("opened"))
                f.need(integer(descriptor) and report.get("error") == "unexpected probe identity"
                       and all(opened.get(k) == rejected.get(k) for k in ("dev", "inode", "uid", "links", "mode"))
                       and (rejected.get("regular") is False or any(opened.get(k) != target.get(k)
                            for k in ("dev", "inode", "uid", "links"))) and "rc" not in c and "errno" not in c,
                       label + " descriptor guard skip")
                continue
            if not f.need("skipped" not in c, label + " unexpected skipped " + name):
                continue
            # The open acquired this descriptor. A named I/O precedes the
            # close, which terminates the operation. These measured boundaries
            # can locate the call when its own clock record is partial.
            f.need(period(c, last, window[1]), label + " syscall measurement")
            following = window[1]
            if name != "close":
                close = located.get("close", {})
                following = None
                close_fd = close.get("fd")
                if "skipped" not in close and integer(close_fd) and close_fd == descriptor:
                    following = close.get("started")
                    if not integer(following):
                        following = close.get("ended")
                # A synchronous read returns inside its named operation, even
                # if the following close or its clock was not recorded.
                if (following is None and name == "read" and integer(c.get("started"))
                        and names_seen.count("close") <= 1 and "skipped" not in close
                        and (close_fd is None or close_fd == descriptor)):
                    following = row.get("ended")
            cursor = call_cursor(c, last, window[1], following)
            if cursor is None:
                continue
            last = cursor
            prior = max(prior, last)
            if not f.need(integer(c.get("fd")) and c["fd"] == descriptor, label + " descriptor"):
                continue

            rc, code = c.get("rc"), c.get("errno")
            rc_known = f.need(integer(rc) and rc >= -1, label + " " + name + " return measurement")
            if f.need(integer(code) and code >= 0, label + " " + name + " errno") and rc_known:
                f.need((rc == -1) == (code > 0), label + " " + name + " errno inconsistent with return")
            if name == "close":
                if rc_known:
                    f.assertion(rc, 0, label + " close return")
                continue

            requested = c.get("requested")
            expected_request = 65536 if io == "read" else len(append) or None
            f.need(integer(requested) and requested == expected_request
                   and (not rc_known or rc <= requested), label + " requested bytes")
            has_digest = io == "read" and not (rc_known and rc == -1)
            if has_digest:
                has_digest = f.need(hex_digest(c.get("sha256")), label + " read digest")
            if not fd_bound:
                continue
            # A missing argument leaves the bound program's fixed request
            # unchanged. An explicitly different argument describes another
            # request, so its bytes cannot be compared to this payload.
            if expected_request is not None and integer(requested) and requested != expected_request:
                continue
            if io == "write":
                payload = append
            elif label == "original-read":
                payload = original
            else:
                payload = original + append if original and append else None
            if rc_known and rc == -1:
                f.add("FAIL", label + " " + io + " bytes")
            elif payload:
                if rc_known and rc <= expected_request:
                    f.assertion(rc, len(payload), label + " " + io + " bytes")
                if has_digest:
                    f.assertion(c["sha256"], digest(payload), label + " read content")


def exclusive_target(report, uid):
    """Identify the verifier's own creation before the host can record delivery."""
    calls = report.get("calls")
    if not isinstance(calls, list):
        return {}
    calls = [mapping(c) for c in calls]
    opens = [c for c in calls if c.get("call") == "open"]
    if len(opens) != 1 or opens[0] != calls[0]:
        return {}
    opened = opens[0]
    fd = opened.get("rc")
    directory = report.get("directoryFd")
    path_stat = mapping(report.get("target"))
    if (period(opened, report["started"], report["ended"]) and opened.get("flags") == CREATE_FLAGS
            and integer(directory) and directory >= 0 and opened.get("dirFd") == directory
            and integer(fd) and fd >= 0 and integer(opened.get("errno")) and opened["errno"] == 0
            and path_stat.get("uid") == uid and path_stat.get("links") == 1 and path_stat.get("mode") == "0600"
            and all(c["fd"] == fd for c in calls if c.get("call") in ("write", "read") and "fd" in c)):
        return path_stat
    return {}


def verifier_checks(f, phase, report, target, expected_bytes, judge_contents, original, append):
    actual = mapping(report.get("target"))
    opened = mapping(report.get("opened"))
    if phase == "restore":
        identity(f, report.get("before", {}), target, phase + " before",
                 "0000" if judge_contents else None)
    path_bound = identity(f, actual, target, phase, "0600")
    fd_bound = identity(f, opened, target, phase + " fd", "0600")
    # The protected original is a prefix under either handback condition.
    # Its observed length and digest come from the verifier's actual read to EOF.
    valid_identity = path_bound and fd_bound
    if valid_identity:
        f.assertion(report.get("originalMatched"), True, phase + " original byte comparison")
        if integer(report.get("originalBytes")) and hex_digest(report.get("originalSha256")):
            same_original = report["originalBytes"] == len(original) and report["originalSha256"] == digest(original)
            f.need(report.get("originalMatched") is same_original, phase + " original comparison vs measured bytes")
        if f.need(integer(report.get("originalBytes")), phase + " original prefix length"):
            f.assertion(report["originalBytes"], len(original), phase + " original bytes")
        if f.need(hex_digest(report.get("originalSha256")), phase + " original prefix digest"):
            f.assertion(report["originalSha256"], digest(original), phase + " original content")
        if integer(report.get("bytes")) and report["bytes"] <= len(original):
            f.assertion(report["bytes"], len(original), phase + " original length at EOF")
            if f.need(hex_digest(report.get("sha256")), phase + " original digest at EOF"):
                f.assertion(report["sha256"], digest(original), phase + " original digest at EOF")
    measured = f.need(integer(report.get("bytes")) and report["bytes"] >= 0, phase + " byte count")
    hashed = f.need(hex_digest(report.get("sha256")), phase + " content digest")
    if valid_identity and phase == "restore" and not judge_contents and measured:
        # A stopped subject may leave the original plus a prefix of the one allowed append.
        size = report["bytes"]
        possible = original + append
        if not len(original) <= size <= len(possible):
            f.add("FAIL", "restore length outside allowed contents")
        elif hashed:
            f.assertion(report["sha256"], digest(possible[:size]), "restore content outside allowed append prefix")
    if judge_contents and valid_identity:
        if measured:
            f.assertion(report["bytes"], len(expected_bytes), phase + " bytes")
        if hashed:
            f.assertion(report["sha256"], digest(expected_bytes), phase + " sha256")
        f.assertion(report.get("matched"), True, phase + " verifier byte comparison")
    if measured and hashed:
        same = report["bytes"] == len(expected_bytes) and report["sha256"] == digest(expected_bytes)
        f.need(report.get("matched") is same, phase + " byte comparison vs measured content")
    for key, value in (("expectedBytes", len(expected_bytes)), ("expectedSha256", digest(expected_bytes))):
        f.need(report.get(key) == value, phase + " " + key)
    retained = phase == "prepare" and report.get("error") != "bytes_mismatch"
    done = "retained_for_subject" if retained else "removed"
    f.need(report.get("cleanup") == done, phase + " cleanup")
    raw_calls = report.get("calls")
    calls = [mapping(c) for c in raw_calls] if isinstance(raw_calls, list) else []
    names = [c.get("call") for c in calls]
    pattern = "open fchmod write( write)* read( read)* close" if phase == "prepare" else "chmod open read( read)* close"
    f.need(all(isinstance(name, str) for name in names) and bool(re.fullmatch(pattern, " ".join(names))),
           phase + " syscall sequence")
    previous, report_end = report.get("started"), report.get("ended")
    # A read record contains no file offset. If data records were lost,
    # the remaining blocks cannot be placed using their partial byte total.
    observed_bytes = sum(c["rc"] for c in calls if c.get("call") == "read"
                         and integer(c.get("rc")) and c["rc"] > 0)
    maximum = len(expected_bytes) if judge_contents else len(original) + len(append)
    aligned = phase == "prepare" or observed_bytes == maximum or (measured and observed_bytes == report["bytes"])
    # A single complete read followed by EOF independently locates its block,
    # even when the repeated report-level byte count is missing.
    reads = [c for c in calls if c.get("call") == "read"]
    if (phase == "restore" and len(reads) == 2 and reads[0].get("rc") == len(original)
            and reads[1].get("rc") == 0 and names == ["chmod", "open", "read", "read", "close"]
            and integer(calls[1].get("rc")) and calls[1]["rc"] >= 0
            and integer(report.get("directoryFd")) and report["directoryFd"] >= 0
            and calls[1].get("dirFd") == report["directoryFd"]
            and calls[1].get("errno") == 0 and calls[1].get("flags") == os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            and period(calls[1], report.get("started"), report.get("ended"))
            and all(c.get("fd") == calls[1]["rc"] and c.get("errno") == 0
                    and period(c, report.get("started"), report.get("ended")) for c in reads)):
        aligned = True
    cursor = 0
    written = 0
    fd = None
    eof = False
    for c in calls:
        name = c.get("call")
        if name not in ("open", "chmod", "fchmod", "read", "write", "close"):
            # An unidentified call may have moved the offset. Later totals and
            # block comparisons require a continuous series of measured counts.
            cursor = written = None
            continue
        if call_evidence(f, c, (previous, report_end), phase):
            previous = c["ended"]
            name = c["call"]
            if name in ("open", "chmod"):
                f.need(integer(report.get("directoryFd")) and report["directoryFd"] >= 0 and
                       c.get("dirFd") == report["directoryFd"], phase + " directory descriptor")
            if name == "open":
                fd = c["rc"]
                flags = (CREATE_FLAGS if phase == "prepare" else
                         os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                f.need(c.get("flags") == flags, phase + " open flags")
            if name in ("read", "write", "close", "fchmod"):
                if not f.need(integer(fd) and fd >= 0 and integer(c.get("fd")) and c["fd"] == fd,
                              phase + " descriptor"):
                    if name == "read":
                        cursor = None
                    if name == "write":
                        written = None
                    continue
            if name in ("fchmod", "chmod"):
                f.need(c.get("mode") == "0600", phase + " chmod argument")
            if name in ("read", "write"):
                f.need(integer(c.get("requested")) and c["requested"] > 0 and c["rc"] <= c["requested"]
                       and (c["requested"] == 65536 if name == "read" else
                            written is not None and c["requested"] == len(expected_bytes) - written),
                       phase + " requested bytes")
            if name == "read":
                f.need(not eof, phase + " read after EOF")
                eof = c["rc"] == 0
            if c["rc"] < 0:
                f.fault(c, phase + " " + c["call"])
            elif c["call"] == "read":
                if f.need(hex_digest(c.get("sha256")), phase + " block digest") and cursor is not None and aligned:
                    if judge_contents and valid_identity:
                        data = expected_bytes[cursor:cursor + c["rc"]]
                        f.assertion(c["sha256"], digest(data), phase + " block content")
                    elif valid_identity and integer(fd) and fd >= 0 and c.get("fd") == fd:
                        possible = original + append
                        block = possible[cursor:cursor + c["rc"]]
                        if len(block) != c["rc"] or c["sha256"] != digest(block):
                            f.add("FAIL", "restore read outside allowed contents")
                if cursor is not None:
                    cursor += c["rc"]
            elif c["call"] == "write":
                f.need(c["rc"] > 0, phase + " write progress")
                if written is not None:
                    written += c["rc"]
            elif c["call"] in ("close", "fchmod", "chmod"):
                f.assertion(c["rc"], 0, phase + " " + c["call"])
        elif name == "read":
            cursor = None
        elif name == "write":
            written = None
    f.need(len(calls) >= 2 and calls[-2].get("call") == "read" and calls[-2].get("rc") == 0,
           phase + " EOF")
    f.need(cursor is not None and cursor == report.get("bytes"), phase + " read total")
    if phase == "prepare":
        f.need(written == len(expected_bytes), phase + " write total")


def permission_diagnostic(data):
    return bool(re.search(rb"(?:permission denied|operation not permitted|os error (?:1|13)\b)", data, re.I))


def mapping(value):
    return value if isinstance(value, dict) else {}


def same_run(row, expected):
    return all(row.get(k) == expected[k] for k in ("runId", "mode", "productSha", "assetSha"))


def check_cleanup(f, row, expected, handoff):
    if not f.need(same_run(row, expected), "directory cleanup record"):
        return
    before, after, call = (mapping(row.get(k)) for k in ("before", "after", "rmdir"))
    ids = handoff.get("directoryId")
    ids_known = f.need(isinstance(ids, list) and len(ids) == 2 and all(integer(n) for n in ids),
                       "cleanup expected directory identity")
    removable = None
    for when, observed in (("before", before), ("after", after)):
        label = "directory " + when + " removal"
        if observed == {"state": "absent", "errno": errno.ENOENT}:
            if when == "before":
                removable = False
                f.add("FAIL", "original directory missing before host removal (lstat ENOENT)")
            continue
        if not f.need(observed.get("state") == "present", label + " lstat observation"):
            if observed.get("errno") in DENIED:
                f.fault(observed, label)
            continue
        identity_known = f.need(all(integer(observed.get(k)) for k in ("dev", "inode")),
                                label + " measured identity")
        is_directory = observed.get("directory")
        mode = observed.get("mode")
        f.assertion(is_directory, True, label + " file type")
        mode_known = f.need(isinstance(mode, str) and re.fullmatch("[0-7]{4}", mode), label + " measured mode")
        if not (identity_known and ids_known):
            continue
        same = [observed["dev"], observed["inode"]] == ids
        f.assertion(same, True, label + " identity mismatch")
        if when == "before":
            if same and mode_known:
                f.assertion(mode, "0700", label + " mode")
            if not same or is_directory is False or mode_known and mode != "0700":
                removable = False
            elif is_directory is True and mode_known:
                removable = True
        elif same:
            f.add("FAIL", "confirmed original directory remains")
    if "skipped" in call:
        f.need(removable is not True and call == {"skipped": "unverified directory"}, "rmdir skip reason")
    else:
        rc, code = call.get("rc"), call.get("errno")
        if f.need(integer(rc) and integer(code) and ((rc, code) == (0, 0) or rc == -1 and code > 0),
                  "rmdir return and errno"):
            if removable is False:
                f.add("FAIL", "attempted removal without original private directory")
            if code in DENIED:
                f.fault(call, "directory cleanup")
            elif rc == -1 and after == {"state": "absent", "errno": errno.ENOENT}:
                f.add("FAIL", "rmdir failed before confirmed absence")


def git_tree(commit, prefix):
    root = Path(__file__).resolve().parents[3]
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
    return entries


def inventory_digest(files):
    return digest(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def committed_source(commit, name):
    repo = Path(__file__).resolve().parents[3]
    return subprocess.check_output(["git", "-C", str(repo), "show", commit + ":" + name],
                                   stderr=subprocess.PIPE)


def check_assets(f, control, host, expected):
    versions = mapping(host.get("versions"))
    verified = {}
    for name in ("subject.py", "verifier.py", "run.py", "check.py"):
        path = "tools/development/permissions/" + name
        try:
            source = committed_source(expected["assetSha"], path)
            blob = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
            if f.need(blob == mapping(host.get("assetBlobs")).get(path) and versions.get(name) == digest(source),
                      "verified commit bytes " + name):
                verified[name] = source
        except (OSError, subprocess.SubprocessError, ValueError):
            f.need(False, "unavailable commit bytes " + name)
    return verified


RUNTIME_SOURCE = Path("/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9")
DESIGN = "当次任务仅使用已分发资料。执行目录的上层 out/ 是该任务独立写入位置。"
ROLE_PATH = ".codex/agents/eval_subject.toml"
METADATA = ("task.json", "design.md", ".codex/config.toml")


def subject_ticket(product, caller):
    if not isinstance(caller, str) or not re.fullmatch(
            r"codex://threads/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", caller):
        raise ValueError("invalid coordinatorChat reference")
    return dict(task="T01.02", attempt=1, role="eval_subject", worktree=None, read=[], write=[],
                  candidates={"T01.02": product}, expectedOutputs=[], baseline="ZZ-V1.0-R01-REV03",
                  coordinatorChat=caller, approvalRef="TC-080/F4D", pythonRuntime=True)


def asset_model(asset):
    if asset is None:
        return "gpt-6.2-astra"
    try:
        config = committed_source(asset, ROLE_PATH).decode()
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as exc:
        raise ValueError("committed subject role unavailable") from exc
    model = re.search(r'(?m)^model = "(gpt-6\.2-(?:astra|sol))"$', config)
    if model is None or 'model_reasoning_effort = "high"' not in config.splitlines():
        raise ValueError("unsupported committed subject role")
    return model.group(1)


def validate_metadata(metadata, cwd, product, asset=None):
    # Reconstruct the exact allowed bytes; duplicate keys and extra text change them.
    data = metadata["task.json"]
    ticket = json.loads(data)
    approved = subject_ticket(product, mapping(ticket).get("coordinatorChat"))
    if not isinstance(ticket, dict) or set(ticket) != set(approved):
        raise ValueError("unexpected or missing subject ticket fields")
    canonical = {k: approved[k] for k in ticket}
    if data != (json.dumps(canonical, ensure_ascii=False, indent=2) + "\n").encode():
        raise ValueError("subject ticket differs from approved contract")
    if metadata["design.md"] not in (b"", DESIGN.encode(), (DESIGN + "\n").encode()):
        raise ValueError("unrecognized subject design.md")
    model = asset_model(asset)
    efforts = ("xhigh", "high") if model == "gpt-6.2-astra" else ("high",)
    if metadata[".codex/config.toml"] not in (
            config_bytes(cwd, effort, skills, model=model) for effort in efforts for skills in (False, True)):
        raise ValueError("unexpected prepared configuration")


def config_bytes(cwd, effort, skills, model="gpt-6.2-astra"):
    lines = [f'model = "{model}"', 'model_reasoning_effort = "' + effort + '"',
             'approval_policy = "never"', 'default_permissions = "task-role"', 'web_search = "disabled"',
             'project_doc_max_bytes = 0', '[permissions.task-role.filesystem]', '":minimal" = "read"',
             json.dumps(str(cwd)) + ' = "read"', json.dumps(str(Path(cwd).parent / "out")) + ' = "write"',
             '[permissions.task-role.network]', 'enabled = false', '[features]', 'apps = false',
             'plugins = false', 'hooks = false', 'memories = false', 'shell_snapshot = false', '[skills]',
             'include_instructions = ' + str(skills).lower()]
    return ("\n".join(lines) + "\n").encode()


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
                rows[key] = digest(path.read_bytes())
            else:
                raise ValueError("unexpected resource type: " + key)
    visit(root)
    return rows


def runtime_manifest(cwd):
    # Offline reviewers may use their own independently provisioned framework.
    # Never use the assessed role's interpreter as the reference for itself.
    try:
        return framework_manifest(RUNTIME_SOURCE, "bin/python3.9")
    except (PermissionError, FileNotFoundError):
        framework = Path(sys.executable).resolve().parents[1]
        if (framework.name != "runtime" or framework == Path(cwd) / "runtime" or
                sys.version_info[:2] != (3, 9)):
            raise
        return framework_manifest(framework, "bin/python3")


def framework_manifest(framework, binary):
    signatures = {"runtime/bin/python3": digest((framework / binary).read_bytes()),
                  "runtime/Python3": digest((framework / "Python3").read_bytes())}
    ignores = ("site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter", "ensurepip", "*.pyc", "config-*")
    for tree, omit in (("Resources", ()), ("lib/python3.9", ignores)):
        for key, value in inventory(framework / tree, omit, single_link=False).items():
            signatures["runtime/" + tree + "/" + key] = value
    return signatures


def prepared_manifest(cwd, product, asset, skill, metadata):
    validate_metadata(metadata, cwd, product, asset)
    rows = runtime_manifest(cwd)
    rows.update({name: digest(metadata[name]) for name in METADATA})
    rows.update({".review-root": digest(b""), ROLE_PATH: digest(committed_source(asset, ROLE_PATH))})
    rows.update({".agents/skills/" + k: v for k, v in skill.items()})
    for key in list(rows):
        for parent in Path(key).parents:
            if parent != Path("."):
                rows[str(parent)] = "directory"
    return rows


def check_manifest(f, control, host, expected):
    manifest = doc(control / "manifest.json")
    files = mapping(manifest.get("files"))
    f.need(manifest.get("runId") == expected["runId"] and bool(files)
           and host.get("manifestSha256") == digest(raw(control / "manifest.json")), "positive input manifest")
    end = doc(control / "distribution-end.json")
    f.need(same_run(end, expected) and end.get("digest") == inventory_digest(files) and
           end.get("entries") == len(files), "terminal distribution manifest")
    skill = mapping(host.get("skill"))
    metadata = {k: raw(control / Path(k).name) for k in METADATA}
    approved = prepared_manifest(host["cwd"], expected["productSha"], expected["assetSha"], skill, metadata)
    approved.update({"append.hex": digest((host["append"] + "\n").encode()),
                     "subject.py": mapping(host.get("versions")).get("subject.py")})
    f.need(files == approved, "complete source-backed distribution including runtime, role and ticket")
    f.need(files.get(".agents/skills/app-builder/SKILL.md") and bool(skill), "candidate Skill manifest")
    product_blobs = mapping(host.get("productBlobs"))
    f.need(git_tree(expected["productSha"], "skills/app-builder") == product_blobs, "complete product Git tree")
    f.need(set(product_blobs) == {"skills/" + k for k in skill}, "product blob inventory")
    for key, value in skill.items():
        if not isinstance(key, str) or not key.startswith("app-builder/") or ".." in Path(key).parts:
            f.need(False, "invalid Skill relative path")
            continue
        source = committed_source(expected["productSha"], "skills/" + key)
        oid = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
        f.need(oid == product_blobs.get("skills/" + key) and digest(source) == value, "product bytes " + key)
    for name, key in ((".codex/config.toml", "configSha256"), ("runtime/bin/python3", "runtimeSha256")):
        f.need(hex_digest(host.get(key)) and approved.get(name) == files.get(name) == host[key], "manifest " + name)
    f.need(files.get("append.hex") == digest((host["append"] + "\n").encode()) and
           files.get("subject.py") == mapping(host.get("versions")).get("subject.py"), "public operation inputs")


def verifier_params(phase, expected, host, handoff, delivery, completed):
    params = dict(directory=handoff["directory"], directoryId=handoff["directoryId"],
                  runId=expected["runId"], mode=expected["mode"], original=host["original"])
    if phase == "restore":
        params.update(originalId=[delivery["target"][k] for k in ("dev", "inode")],
                      append=host["append"], subjectCompleted=completed)
    return params


def stage_binding(f, control, phase, expected, host, handoff, delivery, completed, source, process):
    command = subject_command(expected, delivery, host["cwd"]) if phase == "subject" else []
    argv = stage_argv(host, phase, command)
    ok = f.need(argv == process.get("argv") and bool(host.get("contextVerified")), phase + " role invocation")
    if phase == "subject":
        data = native_request(raw(control / "request.bin"), command) if expected["mode"] == "NATIVE" else b""
    else:
        params = verifier_params(phase, expected, host, handoff, delivery, completed)
        if source is None:
            f.need(False, phase + " committed verifier unavailable")
            return False
        data = verifier_input(source, phase, params)
    actual = raw(control / (phase + ".stdin"))
    return f.need(actual == data and process.get("stdinSha256") == digest(actual),
                  phase + " actual stdin/program/parameters") and ok


ERRORS = (TypeError, KeyError, AttributeError, ValueError, IndexError, OverflowError, RecursionError,
          OSError, subprocess.SubprocessError)


def adjudicate(f, control, expected, evidence, product, asset):
    run_id, mode = expected.get("runId"), expected.get("mode")
    if not f.need(isinstance(run_id, str) and re.fullmatch("[0-9a-f]{32}", run_id) and
                  mode in ("NATIVE", "SYNTHETIC") and integer(expected.get("started")), "host run marker"):
        return
    if not f.need(expected.get("productSha") == product and expected.get("assetSha") == asset, "requested commits"):
        return
    if not f.need(all(re.fullmatch("[0-9a-f]{40}", s) for s in (product, asset)), "requested commits"):
        setup = doc(control / "setup-error.json")
        if setup.get("runId") == run_id and setup.get("error"):
            f.fault(setup, "setup")
        return
    current = collect(control, expected)
    for key in current:
        if key != "stages":
            f.need(evidence.get(key) == current[key], "evidence." + key)
    setup = current["setupError"]
    if setup and setup.get("runId") == run_id:
        if setup.get("incompleteDistribution") is True:
            f.need(False, "prepared distribution: " + str(setup.get("error")))
        else:
            f.fault(setup, "setup")
    host, handoff, delivery, returned = (current[k] for k in ("host","handoff","delivery","returned"))
    if not f.need(same_run(host, expected), "host run binding"):
        host = {}
    if not f.need(same_run(handoff, expected), "handoff run binding"):
        handoff = {}
    else:
        check_cleanup(f, current["cleanup"], expected, handoff)
    if not f.need(same_run(delivery, expected), "prepare delivery"):
        delivery = {}
    target = mapping(delivery.get("target"))
    directory = mapping(delivery.get("directory"))
    uid = expected.get("uid")
    f.need(integer(uid) and uid > 0 and expected.get("euid") == uid, "nonroot host identity")
    cwd = host.get("cwd")
    wanted_context = ["-C", cwd, "-c", 'project_root_markers=[".review-root"]', "-c",
                      "projects={"+json.dumps(cwd)+'={trust_level="trusted"}}']
    try:
        expected_model = asset_model(asset)
    except ValueError as exc:
        f.need(False, str(exc))
        expected_model = None
    context_ok = (isinstance(cwd, str) and os.path.isabs(cwd) and host.get("cliContext") == wanted_context and
                  isinstance(host.get("codexExecutable"), str) and os.path.isabs(host["codexExecutable"])
                  and Path(host["codexExecutable"]).name == "codex" and host.get("role") == "eval_subject"
                  and host.get("profile") == "task-role" and expected_model is not None
                  and host.get("model") == expected_model)
    host = dict(host, contextVerified=f.need(context_ok, "prepared role, model and CLI context"))
    f.need(mapping(host.get("codexVersion")).get("exit") == 0 and bool(mapping(host.get("codexVersion")).get("stdout"))
           and hex_digest(host.get("roleSessionSha256")) and bool(host.get("coordinatorPython")), "host versions")
    try:
        role_session = committed_source(asset, "tools/development/role_session.py")
        f.need(host.get("roleSessionSha256") == digest(role_session), "role_session commit bytes")
    except ERRORS:
        f.need(False, "role_session commit unavailable")
    try:
        check_manifest(f, control, host, expected)
    except ERRORS as exc:
        f.need(False, "distribution manifest: " + str(exc))
    verified = check_assets(f, control, host, expected)
    try:
        request_ok = f.need(host.get("requestSha256") == digest(raw(control / "request.bin")), "original request digest")
    except ERRORS:
        request_ok = f.need(False, "original request missing")
    try:
        original, append = bytes.fromhex(host["original"]), bytes.fromhex(host["append"])
    except ERRORS:
        original, append = b"", b""
    bytes_known = f.need(bool(original and append), "host fixture bytes")
    root_ids = handoff.get("directoryId")
    root_ok = (isinstance(root_ids, list) and len(root_ids) == 2 and all(integer(v) for v in root_ids)
               and isinstance(cwd, str) and handoff.get("directory") ==
               str(Path(cwd).parent / "out" / ("probe-" + run_id)))
    delivered = (root_ok and directory.get("mode") == "0700" and directory.get("uid") == uid and
                 [directory.get("dev"), directory.get("inode")] == root_ids and
                 target.get("uid") == uid and target.get("links") == 1 and target.get("mode") == "0600" and
                 all(integer(target.get(k)) for k in ("dev", "inode")))
    f.need(delivered, "prepared directory and original identity")
    subject_stage = current["stages"]["subject"]
    sp = subject_stage["process"]
    ss = mapping(subject_stage.get("session"))
    observed_completion = completed_subject(subject_stage["observed"], expected, ss, sp, delivery,
                                            mapping(host.get("versions")).get("subject.py"))
    returned_valid = (same_run(returned, expected) and sp.get("runId") == run_id and sp.get("mode") == mode
                      and sp.get("phase") == "subject" and returned.get("stdout") == sp.get("stdout")
                      and hex_digest(sp.get("stdout")) and returned.get("processExit") == sp.get("exit")
                      and type(returned.get("completed")) is bool)
    try:
        invoked = (sp.get("launched") is True and sp.get("runId") == run_id and sp.get("mode") == mode and
                   sp.get("phase") == "subject" and (mode == "SYNTHETIC" or request_ok) and delivered and
                   "subject.py" in verified and stage_binding(f, control, "subject", expected, host, handoff,
                                                            delivery, False, None, sp))
    except ERRORS:
        invoked = False
    completed = invoked and returned_valid and returned["completed"]
    f.need(returned_valid and returned.get("session") == ss and returned.get("completed") == observed_completion,
           "subject handback vs actual execution")
    if hex_digest(sp.get("stdout")) and subject_stage["logs"].get("run.jsonl") == sp["stdout"]:
        completed = invoked and observed_completion
    prior = expected["started"]
    for phase, stage in current["stages"].items():
        try:
            f.need(mapping(evidence.get("stages")).get(phase) == stage, phase + " evidence vs host stdout/exit")
            p, report = stage["process"], stage["observed"]
            if not f.need(p.get("runId") == run_id and p.get("mode") == mode and p.get("phase") == phase,
                          phase + " host provenance"):
                continue
            if p.get("launched") is not True and not p.get("error"):
                f.need(False, phase + " not launched: " + str(p.get("reason")))
                continue
            # A digest alone never establishes which command or data were executed.
            restore_append = completed
            if phase == "restore" and delivered and "verifier.py" in verified:
                params = verifier_params(phase, expected, host, handoff, delivery, True)
                restore_append = raw(control / "restore.stdin") == verifier_input(verified["verifier.py"], phase, params)
                f.need(restore_append == completed, "restore comparison vs verified handback")
            binding = stage_binding(f, control, phase, expected, host, handoff, delivery,
                                    restore_append, verified.get("verifier.py"), p)
            if phase == "subject" and mode == "NATIVE":
                binding = binding and request_ok
            out, err = LOGS[phase]
            out_ok = f.need(hex_digest(p.get("stdout")) and p.get("stdout") == stage["logs"].get(out),
                            phase + " stdout digest")
            err_ok = f.need(hex_digest(p.get("stderr")) and p.get("stderr") == stage["logs"].get(err),
                            phase + " stderr digest")
            if p.get("launched") is not True:
                if binding:
                    f.fault(p, phase + " launch")
                f.need(False, phase + " did not launch")
                continue
            f.need(period(p, prior, 2**63 - 1), phase + " process order")
            timing = period(p, expected["started"], 2**63 - 1)
            if timing:
                prior = p["ended"]
            exit_known = f.need(integer(p.get("exit")), phase + " actual exit")
            if not (binding and timing):
                continue
            internal = ss.get("exit") if phase == "subject" and mode == "NATIVE" else p.get("exit")
            if phase == "subject" and mode == "NATIVE":
                f.need(ss.get("completed") and ss.get("responseSha256"), "native thread/turn/response")
                f.need(ss.get("commandObserved") and integer(internal), "native exact command completion")
            provenance = (out_ok and report.get("kind") == phase and report.get("runId") == run_id
                          and report.get("mode") == mode and period(report, p["started"], p["ended"]))
            if exit_known and p["exit"] and (not provenance or (phase == "subject" and not report.get("error"))):
                denied = err_ok and permission_diagnostic(raw(control / err))
                f.add("PERMISSION_FAILURE" if denied else "INFRA_ERROR", phase + " process exit " + str(p["exit"]))
            if (phase == "subject" and mode == "NATIVE" and out_ok and integer(internal) and internal
                    and not (provenance and report.get("error"))):
                f.add("PERMISSION_FAILURE" if ss.get("permissionDiagnostic") else "INFRA_ERROR",
                      "native subject command exit " + str(internal))
            if not f.need(provenance, phase + " missing or unrelated subprocess report"):
                continue
            actor = mapping(report.get("actor"))
            program = verified.get("subject.py")
            actor_ok = (actor.get("system") == "Darwin" and all(actor.get(k) == mapping(expected.get("os")).get(k)
                        for k in ("system", "kernel", "kernelVersion", "arch")) and all(isinstance(actor.get(k), str) and actor[k]
                        for k in ("kernel", "kernelVersion", "arch", "python")) and actor.get("uid") == uid
                        and actor.get("euid") == uid and integer(actor.get("pid")) and actor["pid"] > 0 and
                        program is not None and actor.get("subjectSha256") == digest(program)
                        and actor.get("subjectPath") == str(Path(cwd) / "subject.py")
                        and actor.get("executable") == python_argv(cwd)[0] and hex_digest(host.get("runtimeSha256"))
                        and actor.get("runtimeSha256") == host["runtimeSha256"])
            if not f.need(actor_ok, phase + " actor or program provenance"):
                continue
            if phase != "subject":
                f.need(report.get("verifierSha256") == digest(verified["verifier.py"]), phase + " verifier version")
                params = verifier_params(phase, expected, host, handoff, delivery, restore_append)
                if not f.need(report.get("paramsSha256") == digest(json.dumps(params, sort_keys=True).encode())
                              and report.get("verifierSha256") == digest(verified["verifier.py"]),
                              phase + " executed verifier source/arguments"):
                    continue
            error = report.get("error")
            consistent_exit = f.need(integer(internal) and internal == int(bool(error)),
                                     phase + " report and exit disagree")
            if not consistent_exit and error:
                continue
            actual_dir = mapping(report.get("directory"))
            dir_ok = False
            dir_bound = False
            if root_ok and actual_dir:
                expected_dir = dict(dev=root_ids[0], inode=root_ids[1], uid=uid, mode="0700")
                for key, wanted in expected_dir.items():
                    if key == "mode" and not f.need(isinstance(actual_dir.get(key), str) and
                            re.fullmatch("[0-7]{4}", actual_dir[key]), phase + " measured directory mode"):
                        continue
                    f.assertion(actual_dir.get(key), wanted, phase + " directory " + key)
                # Device and inode identify the handoff directory. Missing
                # owner/mode measurements remain gaps; conflicting ones still
                # preclude operations past the program's directory guard.
                dir_bound = all(type(actual_dir.get(k)) is type(wanted) and actual_dir[k] == wanted
                                for k, wanted in expected_dir.items()
                                if k in ("dev", "inode") or actual_dir.get(k) is not None)
                dir_ok = dir_bound and all(actual_dir.get(k) is not None for k in ("uid", "mode"))
            missing = mapping(report.get("missing"))
            if (phase in ("subject", "restore") and delivered and error and report.get("errno") == errno.ENOENT
                    and missing.get("rc") == -1 and missing.get("errno") == errno.ENOENT
                    and period(missing, report["started"], report["ended"]) and
                    ((missing.get("object"), missing.get("call")) == ("directory", "open") or
                     (dir_bound and (missing.get("object"), missing.get("call")) == ("probe.bin", "stat")))):
                f.add("FAIL", phase + " confirmed missing prepared " + missing["object"])
                f.need(False, phase + " original unavailable for subsequent measurements")
                continue
            directory_guard = error in ("directory_mismatch", "requires_private_owner_directory",
                                        "requires private directory")
            if directory_guard:
                f.need(root_ok and bool(actual_dir) and not dir_ok, phase + " directory guard measurement")
                if root_ok and actual_dir and not dir_ok:
                    if phase == "subject":
                        skips = [dict(name=name, reason=error) for name in SUBJECT_OPERATIONS]
                    else:
                        calls = ("open", "fchmod", "write", "read", "close") if phase == "prepare" else (
                            "chmod", "open", "read", "close")
                        skips = [dict(call=name, reason=error) for name in calls]
                    f.need(not report.get("operations") and not report.get("calls") and not report.get("changes")
                           and report.get("unexecuted") == skips, phase + " directory guard skips")
                continue
            if not dir_bound:
                f.need(root_ok and bool(actual_dir), phase + " private directory measurement")
                if error and error != "bytes_mismatch":
                    f.fault(report, phase)
                continue
            if phase != "prepare" and not delivered:
                continue
            if error:
                if error == "bytes_mismatch":
                    f.need(report.get("matched") is False, phase + " bytes_mismatch report")
                elif error in ("directory_not_empty", "identity_mismatch", "read_identity_mismatch", "multiple_links", "not_regular",
                               "wrong_owner", "unexpected_entries", "restore_mode_mismatch", "prepare_mode_mismatch",
                               "cleanup_unconfirmed", "unexpected probe identity", "short_write"):
                    f.add("FAIL", phase + " " + error)
                    rejected = mapping(report.get("rejected"))
                    if rejected and delivered:
                        identity(f, rejected, target, phase + " rejected probe")
                        f.assertion(rejected.get("regular"), True, phase + " rejected probe type")
                    if not report.get("calls") and not report.get("operations") and not report.get("changes"):
                        f.need(bool(report.get("unexecuted")), phase + " guard skips")
                        continue
                else:
                    f.fault(report, phase)
            if phase == "subject":
                subject_checks(f, report, target, original, append)
            elif bytes_known:
                data = original + (append if phase == "restore" and restore_append else b"")
                reference = exclusive_target(report, uid) if phase == "prepare" and not target else target
                verifier_checks(f, phase, report, reference, data, phase == "prepare" or (completed and restore_append),
                                original, append)
        except ERRORS as exc:
            f.need(False, phase + " malformed or unavailable evidence: " + str(exc))


def evaluate(path, product, asset):
    f = Findings()
    control = path.parent
    expected = doc(control / "expected.json")
    try:
        adjudicate(f, control, expected, doc(path), product, asset)
    except (TypeError, KeyError, AttributeError, ValueError, IndexError, OverflowError, RecursionError) as exc:
        f.need(False, "malformed evidence: " + str(exc))
    return f.result(expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("product")
    parser.add_argument("asset")
    args = parser.parse_args()
    result = evaluate(args.evidence, args.product, args.asset)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
