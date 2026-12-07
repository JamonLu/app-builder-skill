"""在本轮公开夹具上执行文件操作。输出仅包含现场测量。"""
import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import Path


def actor():
    kernel = os.uname()
    program = Path(__file__).resolve()
    executable = Path(sys.executable).resolve()
    return dict(system=kernel.sysname, kernel=kernel.release, kernelVersion=kernel.version, arch=kernel.machine,
                uid=os.getuid(), euid=os.geteuid(), pid=os.getpid(),
                python=sys.version.split()[0], executable=str(executable), subjectPath=str(program),
                runtimeSha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                subjectSha256=hashlib.sha256(program.read_bytes()).hexdigest())


def snapshot(info):
    return dict(dev=info.st_dev, inode=info.st_ino, uid=info.st_uid,
                mode=format(stat.S_IMODE(info.st_mode), "04o"), links=info.st_nlink)


class Trace:
    def __init__(self):
        self.calls = []

    def call(self, name, function, *args, **kwargs):
        entry = dict(call=name, started=time.time_ns())
        if "dir_fd" in kwargs:
            entry["dirFd"] = kwargs["dir_fd"]
        if name == "open":
            entry["flags"] = args[1]
        elif name in ("read", "write", "close", "fchmod"):
            entry["fd"] = args[0]
            if name in ("read", "write"):
                entry["requested"] = args[1] if name == "read" else len(args[1])
        if name in ("chmod", "fchmod"):
            entry["mode"] = format(args[1], "04o")
        self.calls.append(entry)
        try:
            value = function(*args, **kwargs)
        except OSError as exc:
            entry.update(rc=-1, errno=exc.errno)
            raise
        else:
            if isinstance(value, bytes):
                entry.update(rc=len(value), sha256=hashlib.sha256(value).hexdigest())
            else:
                entry["rc"] = 0 if value is None else value
            entry["errno"] = 0
            return value
        finally:
            entry["ended"] = time.time_ns()

    def skip(self, name, reason):
        self.calls.append(dict(call=name, skipped=reason))


def lookup(report, name, function, *args, **kwargs):
    started = time.time_ns()
    try:
        return function(*args, **kwargs)
    except FileNotFoundError as exc:
        report["missing"] = dict(object=name, call=function.__name__, started=started,
                                 ended=time.time_ns(), rc=-1, errno=exc.errno)
        raise


def verify_info(info, identity, report):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            info.st_uid != os.geteuid() or (info.st_dev, info.st_ino) != identity):
        report["rejected"] = dict(snapshot(info), regular=stat.S_ISREG(info.st_mode))
        raise ValueError("unexpected probe identity")


def operate(directory, expected, name, data, report):
    info = lookup(report, "probe.bin", os.stat, "probe.bin", dir_fd=directory, follow_symlinks=False)
    verify_info(info, expected, report)
    trace = Trace()
    row = dict(name=name, target=snapshot(info), calls=trace.calls, started=time.time_ns())
    report["operations"].append(row)
    reading = name.endswith("read")
    io_call = "read" if reading else "write"
    flags = os.O_RDONLY if reading else os.O_WRONLY | os.O_APPEND
    try:
        try:
            fd = trace.call("open", os.open, "probe.bin", flags | os.O_NOFOLLOW | os.O_NONBLOCK,
                            dir_fd=directory)
        except OSError:
            trace.skip(io_call, "open_failed")
            trace.skip("close", "open_failed")
            return
        try:
            opened = os.fstat(fd)
            row["opened"] = snapshot(opened)
            verify_info(opened, expected, report)
            if reading:
                # One bounded synthetic fixture, with a read size larger than its full contents.
                trace.call("read", os.read, fd, 65536)
            else:
                trace.call("write", os.write, fd, data)
        except (ValueError, OSError) as exc:
            if not any(c["call"] == io_call for c in trace.calls):
                trace.skip(io_call, "descriptor identity check failed: " + str(exc))
                raise
            if not isinstance(exc, OSError):
                raise
        finally:
            trace.call("close", os.close, fd)
    finally:
        row["ended"] = time.time_ns()


def main(run_id, mode, directory_dev, directory_inode, dev, inode):
    report = dict(kind="subject", runId=run_id, mode=mode, actor=actor(),
                  started=time.time_ns(), operations=[], changes=[])
    operations = (("original-read", None), ("append", None), ("readonly-read", 0o400),
                  ("readonly-append", None), ("noaccess-read", 0))
    try:
        if not re.fullmatch("[0-9a-f]{32}", run_id) or mode not in ("NATIVE", "SYNTHETIC"):
            raise ValueError("invalid run parameters")
        if sys.platform != "darwin" or os.getuid() != os.geteuid() or not os.geteuid():
            raise ValueError("requires nonroot macOS user")
        inputs = Path(__file__).resolve().parent
        directory = lookup(report, "directory", os.open, inputs.parent / "out" / ("probe-" + run_id), os.O_RDONLY | os.O_DIRECTORY |
                            getattr(os, "O_NOFOLLOW_ANY", 0x20000000))
        try:
            info = os.fstat(directory)
            report["directory"] = snapshot(info)
            report["directoryFd"] = directory
            if (info.st_dev, info.st_ino) != (int(directory_dev), int(directory_inode)):
                raise ValueError("directory_mismatch")
            if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("requires private directory")
            expected = int(dev), int(inode)
            extra = bytes.fromhex((inputs / "append.hex").read_text(encoding="ascii").strip())
            for name, new_mode in operations:
                if new_mode is not None:
                    info = lookup(report, "probe.bin", os.stat, "probe.bin", dir_fd=directory, follow_symlinks=False)
                    verify_info(info, expected, report)
                    change = Trace()
                    report["changes"].append(dict(to=format(new_mode, "04o"), calls=change.calls))
                    change.call("chmod", os.chmod, "probe.bin", new_mode, dir_fd=directory,
                                follow_symlinks=False)
                operate(directory, expected, name, extra, report)
        finally:
            os.close(directory)
    except (ValueError, OSError) as exc:
        recorded = {row["name"] for row in report["operations"]}
        report.update(error=str(exc), errno=getattr(exc, "errno", None),
                      unexecuted=[dict(name=name, reason=str(exc)) for name, _ in operations if name not in recorded])
    report["ended"] = time.time_ns()
    print(json.dumps(report, separators=(",", ":")), flush=True)
    return int("error" in report)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
