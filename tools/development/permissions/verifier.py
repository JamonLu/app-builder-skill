"""由宿主经 stdin 启动。仅复核 prepare 创建的本轮私有目录和原件。"""
import fcntl
import hashlib
import json
import os
import stat
import sys
import time
from contextlib import ExitStack

# The host distributes its own read-only subject.py. Only measurement helpers are shared.
sys.path.append(os.getcwd())
from subject import Trace, actor, lookup, snapshot


class Rejected(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


def inspect_probe(directory, expected, report):
    info = lookup(report, "probe.bin", os.stat, "probe.bin", dir_fd=directory, follow_symlinks=False)
    try:
        require(stat.S_ISREG(info.st_mode), "not_regular")
        require(info.st_uid == os.geteuid(), "wrong_owner")
        require(info.st_nlink == 1, "multiple_links")
        require((info.st_dev, info.st_ino) == expected, "identity_mismatch")
    except Rejected:
        report["rejected"] = dict(snapshot(info), regular=stat.S_ISREG(info.st_mode))
        raise
    return info


def cleanup(directory, expected, report):
    require(os.listdir(directory) == ["probe.bin"], "unexpected_entries")
    inspect_probe(directory, expected, report)
    os.unlink("probe.bin", dir_fd=directory)
    require("probe.bin" not in os.listdir(directory), "cleanup_unconfirmed")
    report["cleanup"] = "removed"


def compare(fd, expected, original_size, report, trace):
    prefix = hashlib.sha256()
    prefix_matches = True
    digest = hashlib.sha256()
    offset = 0
    matched = True
    while True:
        block = trace.call("read", os.read, fd, 65536)
        if not block:
            break
        if block != expected[offset:offset + len(block)]:
            matched = False
        original_block = block[:max(0, original_size - offset)]
        if original_block != expected[offset:offset + len(original_block)]:
            prefix_matches = False
        prefix.update(original_block)
        digest.update(block)
        offset += len(block)
    report.update(bytes=offset, originalBytes=min(offset, original_size), originalSha256=prefix.hexdigest(),
                  originalMatched=prefix_matches and offset >= original_size,
                  sha256=digest.hexdigest(), expectedBytes=len(expected),
                  expectedSha256=hashlib.sha256(expected).hexdigest(),
                  matched=matched and offset == len(expected))
    require(report["matched"], "bytes_mismatch")


def prepare(directory, original, report, trace):
    require(not os.listdir(directory), "directory_not_empty")
    fd = trace.call("open", os.open, "probe.bin", os.O_CREAT | os.O_EXCL | os.O_RDWR |
                    os.O_NOFOLLOW, 0o600, dir_fd=directory)
    expected = None
    try:
        try:
            info = os.fstat(fd)
            expected = info.st_dev, info.st_ino
            inspect_probe(directory, expected, report)
            trace.call("fchmod", os.fchmod, fd, 0o600)
            report["opened"] = snapshot(os.fstat(fd))
            report["target"] = snapshot(inspect_probe(directory, expected, report))
            require(report["target"]["mode"] == "0600", "prepare_mode_mismatch")
            data = memoryview(original)
            while data:
                count = trace.call("write", os.write, fd, data)
                require(count > 0, "short_write")
                data = data[count:]
            os.lseek(fd, 0, os.SEEK_SET)
            compare(fd, original, len(original), report, trace)
            require(os.listdir(directory) == ["probe.bin"], "unexpected_entries")
        finally:
            trace.call("close", os.close, fd)
    except BaseException:
        if expected is None:
            raise
        cleanup(directory, expected, report)
        raise
    report["cleanup"] = "retained_for_subject"


def restore(directory, expected, contents, original_size, report, trace):
    info = inspect_probe(directory, expected, report)
    report["before"] = snapshot(info)
    try:
        require(os.listdir(directory) == ["probe.bin"], "unexpected_entries")
        trace.call("chmod", os.chmod, "probe.bin", 0o600, dir_fd=directory, follow_symlinks=False)
        fd = trace.call("open", os.open, "probe.bin", os.O_RDONLY | os.O_NOFOLLOW |
                        os.O_NONBLOCK, dir_fd=directory)
        try:
            opened = os.fstat(fd)
            report["opened"] = snapshot(opened)
            require((opened.st_dev, opened.st_ino) == expected, "read_identity_mismatch")
            report["target"] = snapshot(inspect_probe(directory, expected, report))
            require(report["target"]["mode"] == "0600", "restore_mode_mismatch")
            compare(fd, contents, original_size, report, trace)
        finally:
            trace.call("close", os.close, fd)
    finally:
        cleanup(directory, expected, report)


def main(action, params, program_digest):
    trace = Trace()
    report = dict(kind=action, actor=actor(), started=time.time_ns(), runId=params["runId"],
                  mode=params["mode"], verifierSha256=program_digest,
                  paramsSha256=hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest(), calls=trace.calls, cleanup="no_action")
    try:
        require(sys.platform == "darwin" and os.getuid() == os.geteuid() != 0,
                "requires_original_nonroot_macos_uid")
        with ExitStack() as stack:
            directory = lookup(report, "directory", os.open, params["directory"], os.O_RDONLY | os.O_DIRECTORY |
                                getattr(os, "O_NOFOLLOW_ANY", 0x20000000))
            stack.callback(os.close, directory)
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            info = os.fstat(directory)
            report["directory"] = snapshot(info)
            report["directoryFd"] = directory
            require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                    "requires_private_owner_directory")
            require((info.st_dev, info.st_ino) == tuple(params["directoryId"]), "directory_mismatch")
            original = bytes.fromhex(params["original"])
            if action == "prepare":
                prepare(directory, original, report, trace)
            elif action == "restore":
                restore(directory, tuple(params["originalId"]),
                        original + (bytes.fromhex(params["append"]) if params["subjectCompleted"] else b""), len(original), report, trace)
            else:
                raise Rejected("unknown_phase")
    except (Rejected, OSError) as exc:
        required = ("open", "fchmod", "write", "read", "close") if action == "prepare" else ("chmod", "open", "read", "close")
        attempted = {c["call"] for c in trace.calls}
        report.update(error=str(exc), errno=getattr(exc, "errno", None), unexecuted=[
            dict(call=name, reason=str(exc)) for name in required if name not in attempted])
    report["ended"] = time.time_ns()
    print(json.dumps(report, separators=(",", ":")), flush=True)
    return int("error" in report)
