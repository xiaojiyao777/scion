"""Linux process tests for stop propagation, reaping and exclusive logs."""

import json
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from supervisor import supervise


def launch(root, source, *, poll=lambda: None, on_start=None):
    return supervise(
        [sys.executable, "-I", "-S", "-c", source],
        cwd=root,
        env={"STUDY": "correct"},
        log=root / "run.log",
        poll=poll,
        on_start=on_start,
    )


def test_exact_command_exit_and_log(tmp_path, monkeypatch):
    monkeypatch.setenv("UNRELATED", "private")
    started = []
    cmd = """
import os, sys
print(os.getpid(), os.getsid(0), os.getcwd(), os.environ['STUDY'], flush=True)
assert 'UNRELATED' not in os.environ
print("stderr", file=sys.stderr)
sys.exit(21)
"""
    assert launch(tmp_path, cmd, on_start=started.append) == (21, None)
    (pid,) = started
    assert pid > 0 and not Path(f"/proc/{pid}").exists()
    log = tmp_path / "run.log"
    expected = f"{pid} {pid} {tmp_path} correct\nstderr\n"
    assert log.read_text() == expected and log.stat().st_mode & 0o777 == 0o600
    assert launch(tmp_path, cmd, on_start=started.append) == (None, "executor_failure")
    assert started == [pid] and log.read_text() == expected


def test_cancel_and_missing_executable(tmp_path):
    started = []
    assert launch(
        tmp_path, "pass", poll=lambda: "storage_floor", on_start=started.append
    ) == (None, "storage_floor")
    assert not (tmp_path / "run.log").exists()
    assert supervise(
        ["/does-not-exist"],
        cwd=tmp_path,
        env={},
        log=tmp_path / "run.log",
        poll=lambda: None,
        on_start=started.append,
    ) == (None, "executor_failure")
    assert started == []


# A live grandchild detaches from the leader and ignores TERM.
TREE = """
from pathlib import Path
import os, time, signal
signal.signal(signal.SIGTERM, signal.SIG_IGN)
child = os.fork()
if child == 0:
    os.setsid()
    branch = os.fork()
    if branch == 0:
        os.setsid()
        Path('leaf').write_text(str(os.getpid()))
    while True:
        time.sleep(1)
while not Path('leaf').exists(): time.sleep(.01)
print("partial output", flush=True)
Path('branch').write_text(str(child))
"""


@pytest.mark.parametrize("mode", ["deadline", "operator", "lost_poll", "survivor"])
def test_detached_descendants(tmp_path, mode):
    timeout = time.monotonic() + 8

    def check():
        if time.monotonic() >= timeout:
            return "test_timeout"
        if (tmp_path / "branch").exists():
            if mode == "lost_poll":
                raise RuntimeError("lost callback")
            return {"deadline": "slot_wall_cap", "operator": "operator_interrupt"}.get(
                mode
            )
        return None

    started = []
    extra = "" if mode == "survivor" else "time.sleep(60)"
    with subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"]
    ) as unrelated:
        try:
            code, stop = launch(
                tmp_path, TREE + extra, poll=check, on_start=started.append
            )
            assert unrelated.poll() is None
        finally:
            unrelated.kill()
    assert (
        stop
        == {
            "deadline": "slot_wall_cap",
            "operator": "operator_interrupt",
            "lost_poll": "supervisor_poll_failure",
            "survivor": "orphan_process",
        }[mode]
    )
    assert code == (0 if mode == "survivor" else -signal.SIGKILL)
    (leader,) = started
    for pid in (
        leader,
        int((tmp_path / "branch").read_text()),
        int((tmp_path / "leaf").read_text()),
    ):
        assert not Path(f"/proc/{pid}").exists()
    assert (tmp_path / "run.log").read_text() == "partial output\n"


def test_zombie_only_is_not_a_leak(tmp_path):
    source = """
import os, time
pid=os.fork()
if pid==0:
    os._exit(0)
print(pid,flush=True)
os.waitid(os.P_PID,pid,os.WEXITED|os.WNOWAIT)
"""
    assert launch(tmp_path, source) == (0, None)
    child = int((tmp_path / "run.log").read_text())
    assert not Path(f"/proc/{child}").exists()


def test_controller_shutdown(tmp_path):
    script = """
import sys, os, signal
from pathlib import Path
from supervisor import supervise
signal.signal(signal.SIGTERM,lambda *_: sys.exit(3))
def start(pid):
    Path('leader').write_text(str(pid))
supervise([sys.executable,"-I","-S","-c",sys.argv[1]],cwd=Path.cwd(),env={},log=Path('run.log'),poll=lambda:None,on_start=start)
"""
    with subprocess.Popen(
        [sys.executable, "-B", "-c", script, TREE + "time.sleep(60)"],
        cwd=tmp_path,
        env={"PYTHONPATH": str(Path(__file__).resolve().parent)},
    ) as controller:
        try:
            deadline = time.monotonic() + 5
            while not all(
                (tmp_path / k).exists() for k in ("leaf", "leader", "branch")
            ):
                assert time.monotonic() < deadline and controller.poll() is None
                time.sleep(0.025)
            controller.terminate()
            assert controller.wait(7) == 3
        finally:
            if controller.poll() is None:
                controller.kill()
    for k in ("leaf", "leader", "branch"):
        assert not Path(f"/proc/{int((tmp_path / k).read_text())}").exists()


def test_start_failure_still_reaps(tmp_path):
    pids = []

    def failed_write(pid):
        pids.append(pid)
        raise OSError("cannot retain pid")

    result = launch(tmp_path, "import time; time.sleep(60)", on_start=failed_write)
    assert result == (-signal.SIGTERM, "supervisor_start_failure")
    (pid,) = pids
    assert pid and not Path(f"/proc/{pid}").exists()


def test_term_flushes_shutdown_output(tmp_path):
    source = """
from pathlib import Path
import signal, time
def finish(*_):
    print("saved",flush=True)
    raise SystemExit(9)
signal.signal(signal.SIGTERM, finish)
Path("active").touch()
time.sleep(30)
"""
    deadline = time.monotonic() + 5

    def poll():
        if time.monotonic() >= deadline:
            return "test_timeout"
        if (tmp_path / "active").exists():
            return "storage_floor"
        return None

    assert launch(tmp_path, source, poll=poll) == (9, "storage_floor")
    assert (tmp_path / "run.log").read_text() == "saved\n"


def test_deadline_during_reaper_startup(tmp_path):
    attempts = []
    calls = iter([None, "batch_wall_cap"])
    rc = launch(
        tmp_path,
        "open('began','w').close()",
        poll=lambda: next(calls),
        on_start=attempts.append,
    )
    assert rc == (None, "batch_wall_cap")
    assert not attempts and not (tmp_path / "began").exists()


def test_batch_reaps_if_helper_is_killed(tmp_path):
    # Run the real opt-in in its own process. Keep an independent process
    # alive in the test host and check that no sibling was killed or reaped.
    script = """
import json, sys, os, signal
from pathlib import Path
from supervisor import enable_batch_reaper, supervise
enable_batch_reaper()
pids = []
def poll():
    if Path("branch").exists() and not Path("interrupted").exists():
        Path("interrupted").touch()
        helper=int(Path("helper").read_text())
        assert helper == int(Path("/proc/thread-self/children").read_text())
        os.kill(helper, signal.SIGKILL)
result = supervise([sys.executable,"-I","-S","-c",sys.argv[1]],cwd=Path.cwd(),env={},log=Path('run.log'),
                   poll=poll,on_start=pids.append)
assert result==(-signal.SIGKILL, 'executor_failure'), result
assert not Path("/proc/thread-self/children").read_text().strip()
assert len(pids) == 1
print(json.dumps(pids))
"""
    tree = TREE.replace(
        "child = os.fork()",
        "Path('helper').write_text(str(os.getppid()))\nchild = os.fork()",
    )
    with subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(30)"]
    ) as unrelated:
        try:
            out = subprocess.run(
                [sys.executable, "-B", "-c", script, tree + "time.sleep(30)"],
                env={"PYTHONPATH": str(Path(__file__).resolve().parent)},
                cwd=tmp_path,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            assert unrelated.poll() is None
        finally:
            unrelated.kill()
    assert out.returncode == 0, out.stderr
    pids = json.loads(out.stdout) + [
        int((tmp_path / name).read_text()) for name in ("helper", "branch", "leaf")
    ]
    assert all(not Path(f"/proc/{pid}").exists() for pid in pids)


def test_batch_cannot_take_ownership_of_unrelated_children():
    from supervisor import enable_batch_reaper

    with subprocess.Popen(
        [sys.executable, "-c", "import time;time.sleep(30)"]
    ) as unrelated:
        try:
            with pytest.raises(RuntimeError, match="dedicated"):
                enable_batch_reaper()
            assert unrelated.poll() is None
        finally:
            unrelated.kill()
