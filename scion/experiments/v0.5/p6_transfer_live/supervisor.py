"""One Linux study process tree per private, single-threaded subreaper.

The controller owns the stop policy. Its pipe closes on a stop or controller
death. Detached sandbox descendants are adopted by the helper, or by
the dedicated batch launcher itself if the helper is killed unexpectedly.
No process search by name or UID.
"""

import ctypes
import json
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

_PR_SET_CHILD_SUBREAPER = 36
_INTERVAL = 0.1
_GRACE = 1.0
_CHILDREN = Path("/proc/thread-self/children")
_BATCH_PID = None


def _exclusive():
    return (
        len(list(Path("/proc/self/task").iterdir())) == 1
        and not _CHILDREN.read_text().strip()
        and signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
    )


def enable_batch_reaper():
    """Opt in once in the single-purpose launcher, never a shared caller.

    The launcher and its callbacks must not create other children during a
    supervised request. Do not enable this from a shared process or test host.
    """
    global _BATCH_PID
    if (
        not _exclusive()
        or ctypes.CDLL(None).prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0
    ):
        raise RuntimeError("dedicated Linux batch reaper unavailable")
    _BATCH_PID = os.getpid()


def _collect_adopted(leader):
    """After helper loss, do not allow another dispatch or leave zombies."""
    found = False
    code = None
    while children := _CHILDREN.read_text().split():
        found = True
        # The only child before the loss was the helper. Kill each adopted
        # generation, then reap by PID before enumerating the next one.
        for child in children:
            _send(int(child), signal.SIGKILL)
        for child in children:
            pid, status = os.waitpid(int(child), 0)
            if pid == leader:
                code = os.waitstatus_to_exitcode(status)
    return found, code


def _send(target, sig):
    try:
        os.kill(target, sig)
    except ProcessLookupError:
        pass


def _drain():
    """Reap dead adoptees first. Only a remaining live child forces a stop."""
    orphan = False
    deadline = time.monotonic() + _GRACE
    while True:
        try:
            if os.waitpid(-1, os.WNOHANG)[0]:
                continue
        except ChildProcessError:
            return orphan
        # Only this helper's children. The single reaper cannot recycle a PID
        # between reading it and signalling it without a further waitpid.
        orphan = True
        sig = signal.SIGKILL if time.monotonic() >= deadline else signal.SIGTERM
        for child in _CHILDREN.read_text().split():
            _send(int(child), sig)
        time.sleep(0.025)


def _worker(log_fd):
    interrupted = False

    def stop(*_):
        nonlocal interrupted
        interrupted = True

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    # A failed Linux prerequisite is an unstarted command.
    if (
        ctypes.CDLL(None).prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0
        or _CHILDREN.read_text().strip()
    ):
        return None, "executor_failure"
    print("ready", flush=True)
    line = sys.stdin.buffer.readline()
    if not line or interrupted or select.select([0], [], [], 0)[0]:
        return None, "operator_interrupt"
    argv, cwd, env = json.loads(line)
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=log_fd,
            stderr=subprocess.STDOUT,
        )
    except (OSError, ValueError):
        return None, "executor_failure"
    try:
        print(process.pid, flush=True)
        while process.poll() is None:
            if interrupted or select.select([0], [], [], _INTERVAL)[0]:
                interrupted = True
                break
    finally:
        # Do not signal a process group after the leader PID has been reaped.
        if process.poll() is None:
            _send(-process.pid, signal.SIGTERM)
            try:
                process.wait(_GRACE)
            except subprocess.TimeoutExpired:
                _send(-process.pid, signal.SIGKILL)
                process.wait()
        orphan = _drain()
    if interrupted:
        return process.returncode, "operator_interrupt"
    return process.returncode, "orphan_process" if orphan else None


def _check(poll):
    try:
        return poll()
    except KeyboardInterrupt:
        return "operator_interrupt"
    except Exception:  # noqa: BLE001 - any external policy error must stop the tree.
        return "supervisor_poll_failure"


def supervise(argv, *, cwd, env, log, poll, on_start=None):
    """Run with the supplied environment, reporting actual exit and first stop.

    on_start receives the command PID, or None if a lost worker makes launch
    uncertain. A definite prelaunch failure never calls on_start. The caller
    supplies poll() returning None or its latched reason for stopping.
    """
    reason = _check(poll)
    if reason:
        return None, reason

    guarded = _BATCH_PID == os.getpid()
    if guarded and not _exclusive():
        return None, "executor_failure"
    try:
        request = (
            json.dumps(([str(arg) for arg in argv], str(cwd), dict(env))).encode()
            + b"\n"
        )
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb"):
            worker = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    str(Path(__file__).resolve()),
                    str(fd),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={},
                pass_fds=(fd,),
                start_new_session=True,
            )
    except (OSError, TypeError, ValueError):
        return None, "executor_failure"

    submitted = False
    result = None
    code = pid = None
    with worker:
        try:
            # A fresh check after subreaper setup precedes releasing the command.
            # Read raw bytes so a buffered second line cannot stall select().
            data = b""
            while True:
                if select.select([worker.stdout], [], [], _INTERVAL)[0]:
                    chunk = os.read(worker.stdout.fileno(), 1024)
                    if not chunk:
                        break
                    data += chunk
                    if data.startswith(b"ready\n") and not submitted:
                        data = data[len(b"ready\n") :]
                        reason = reason or _check(poll)
                        if not reason:
                            submitted = True
                            worker.stdin.write(request)
                            worker.stdin.flush()
                    if pid is None and b"\n" in data and not data.startswith(b"["):
                        first, data = data.split(b"\n", 1)
                        pid = int(first)
                        if on_start:
                            try:
                                on_start(pid)
                            except KeyboardInterrupt:
                                reason = reason or "operator_interrupt"
                            except Exception:  # noqa: BLE001 - preserve exit code when PID recording fails.
                                reason = reason or "supervisor_start_failure"
                reason = reason or _check(poll)
                if reason and not worker.stdin.closed:
                    worker.stdin.close()
            code, forced = json.loads(data)
            if worker.wait() == 0 and (pid is None) == (code is None):
                result = code, reason or forced
        except KeyboardInterrupt:
            reason = reason or "operator_interrupt"
        except (OSError, ValueError):
            reason = reason or "executor_failure"
        finally:
            try:
                worker.stdin.close()
            except BrokenPipeError:
                pass
            worker.wait()
            if guarded:
                found, actual = _collect_adopted(pid)
                if found:
                    result = None
                    reason = reason or "executor_failure"
                    code = actual if actual is not None else code

    if result is not None:
        return result
    if submitted and pid is None and on_start:
        on_start(None)
    return code, reason or "executor_failure"


if __name__ == "__main__":
    print(json.dumps(_worker(int(sys.argv[1]))), flush=True)
