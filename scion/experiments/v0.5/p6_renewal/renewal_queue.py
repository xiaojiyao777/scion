"""Wait for the separate four-slot diagnostic to exit, then check formal admission."""

import os
import select
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pacing import gate, quota, read, save

HERE = Path(__file__).resolve().parent
INTERPRETER = "/home/clawd/miniconda3/envs/claw/bin/python"
STUDIES = Path("/home/clawd/research/scion-experiments")
ROOT = STUDIES / "v05-p6-formal-renewal-sol62-20261214"
CHOICE = STUDIES / "v05-p6-choice-sol62-20261214"
PRIOR = CHOICE / "operator/execution"
OP = ROOT / "operator"
REQUIRED = 39_213_492_148  # 10% compressed allocation, historical high by stratum and arm


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def now():
    return datetime.now(timezone.utc).isoformat()


def wait_for_carrier(pid):
    """No polling of provider calls, re-runs or passive consumption of the formal budget."""
    if (PRIOR / "batch-terminal.json").exists():
        return
    try:
        args = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
        require(
            any(arg.endswith(b"/p6_choice_live/launch_choice.py") for arg in args)
            and b"run" in args,
            "unexpected_choice_process",
        )
        require(hasattr(os, "pidfd_open"), "use_system_python_for_wait")
        fd = os.pidfd_open(pid)
    except (ProcessLookupError, FileNotFoundError):
        require((PRIOR / "batch-terminal.json").exists(), "missing_choice_process")
        return
    try:
        events = select.poll()
        events.register(fd, select.POLLIN)
        require(events.poll((4 * 3600 + 300) * 1000), "choice_carrier_timeout")
    finally:
        os.close(fd)


def terminal():
    batch = read(PRIOR / "batch-terminal.json")
    require(not (PRIOR / "active-slot.json").exists(), "active_choice")
    require(
        batch["started"] == 4
        and batch["stop_reason"] is None
        and 0 <= batch["admitted_dispatch_accounting_upper_bound"] <= 576,
        "prior_shared_stop",
    )
    data = read(PRIOR / "results.json")
    slots = data["dispositions"]
    require(
        not data["study_issues"]
        and [r["run_ref"] for r in slots] == [f"slot-{i:02}" for i in range(1, 5)]
        and all(r["disposition"] != "not_run" for r in slots),
        "incomplete_choice_dispositions",
    )
    return batch["finished_utc"]


def readiness():
    require(
        not (OP / "execution").exists() and not any((ROOT / "campaigns").iterdir()),
        "formal_not_fresh",
    )
    require(not (OP / "stop-before-start").exists(), "operator_interrupt")
    require(read(ROOT / "freeze.json")["launch_authorized"] is True, "missing_freeze")
    report = read(OP / "capacity.json")
    estimate = report["projections"]["maximum_per_cell"]["scenarios"]["source_trees_10pct"]
    require(
        report["target"] == str(ROOT)
        and report["raw_slots_sampled"] == 195
        and estimate["peak_with_native_packet"] == REQUIRED,
        "unverified_projection",
    )
    examples = read(OP / "ratios.json")["rows"]
    require(
        len({r["cell"] for r in examples}) == 12 and all(0 < r["ratio"] <= 0.1 for r in examples),
        "unverified_archive_sizing",
    )
    fs = os.statvfs(ROOT)
    free = fs.f_frsize * fs.f_bavail
    require(
        free >= REQUIRED and fs.f_favail >= 200000 and not fs.f_flag & os.ST_RDONLY,
        "formal_storage_preflight",
    )
    cached = quota()
    require(not gate(cached, time.time()), "low_headroom_before_start")
    return {
        "available_bytes": free,
        "required_bytes": REQUIRED,
        "available_inodes": fs.f_favail,
        "supply": cached,
        "sampled_utc": now(),
    }


def start(pid):
    save(OP / "queued.json", {"wait_for": str(CHOICE), "pid": pid, "utc": now()})
    try:
        wait_for_carrier(pid)
        finished = terminal()
        result = readiness()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error) as exc:
        reason = (
            str(exc) if type(exc) is ValueError and str(exc).isidentifier() else type(exc).__name__
        )
        save(OP / "not-started.json", {"utc": now(), "reason": reason, "formal_slots_started": 0})
        return 1
    save(OP / "admission.json", {"choice_ended_utc": finished, **result})
    os.execv(INTERPRETER, [INTERPRETER, "-B", str(HERE / "carrier.py"), "run"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    os.umask(0o077)
    if sys.argv[1:] == ["check"]:
        print(readiness())
    elif len(sys.argv) == 3 and sys.argv[1] == "arm" and int(sys.argv[2]) > 0:
        raise SystemExit(start(int(sys.argv[2])))
    else:
        raise SystemExit("check | arm CHOICE_CARRIER_PID")
