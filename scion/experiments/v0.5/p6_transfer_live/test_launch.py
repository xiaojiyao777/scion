"""Faults with real child processes, isolated from credentials and research data."""

import json
import os
import signal
import sys
from pathlib import Path
from types import SimpleNamespace

import launch
import pytest
from limits.fixtures import PROBE
from pilot_plan import plan
from status import snapshot

FAKE = b"only-for-offline-rehearsal"

HEALTH = """import json,sys
probe = sys.argv[1]=="--probe"
if probe and FAIL=="lost":
    raise SystemExit(1)
output=REPLY if probe else {"success":FAIL!="route", "dispatches_upper_bound":0}
if probe and FAIL=="probe":
    output["success"]=False
print(json.dumps(output))
"""

SLOT = """import os,sys,json,time
from pathlib import Path
from limits.fixtures import campaign
row=json.loads(sys.argv[1])
assert os.environ['SCION_API_KEY']=="only-for-offline-rehearsal"
code,_,_=campaign(row,sys.argv[2])
folder=Path(row["campaign_dir"])
fault=sys.argv[3]
if fault in ("interrupt","disk","expires","stop","slotclock","inodes","unreadable","observe"):
    import subprocess
    child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],start_new_session=True)
    (folder/"child").write_text(str(child.pid))
    time.sleep(30)
if fault=="missing":
    (folder/"status.json").unlink()
if fault=="predecessor":
    (folder/"public_research/continuity/index.json").unlink()
if fault=="drift":
    (folder.parents[1]/"inputs/frozen").write_text("changed")
raise SystemExit(code)
"""


class Trial(launch.Batch):
    def command(self, row):
        fault = self.fault if row["sequence"] == 1 else ""
        kind = (
            fault if fault in ("balance", "proxy", "cap", "concluded") else "evaluated"
        )
        return [sys.executable, "-B", "-c", SLOT, json.dumps(row), kind, fault], {
            "PYTHONPATH": str(
                Path(__file__).resolve().parent.parent / "p6_transfer_pilot"
            ),
            "SCION_API_KEY": self.key,
        }

    def poll(self, phase="running", until=None, reason="slot_wall_cap"):
        if not self.stop and (self.root / "runs/slot-01/child").exists():
            if self.fault == "stop":
                (self.logs / "stop-batch").touch()
            if self.fault == "interrupt":
                os.kill(os.getpid(), signal.SIGTERM)
            if self.fault == "expires":
                self.deadline = 0
            if self.fault == "slotclock":
                until = 0
        return super().poll(phase, until, reason)


@pytest.mark.parametrize(
    "fault,n,stop",
    [
        ("ok", 12, None),
        ("cap", 12, None),
        ("concluded", 12, None),
        ("route", 0, "route_unavailable"),
        ("probe", 0, "generation_route_preflight_failed"),
        ("lost", 0, "generation_route_preflight_failed"),
        ("space", 0, "storage_floor"),
        ("disk", 1, "storage_floor"),
        ("inodes", 1, "inode_floor"),
        ("unreadable", 1, "storage_unavailable"),
        ("interrupt", 1, "operator_interrupt"),
        ("stop", 1, "operator_interrupt"),
        ("slotclock", 1, "slot_wall_cap"),
        ("expires", 1, "batch_wall_cap"),
        ("proxy", 1, "provider_proxy_unavailable"),
        ("balance", 1, "provider_quota_or_balance_exhausted"),
        ("missing", 1, "formal_terminal_unavailable"),
        ("predecessor", 1, "persistence_failure"),
        ("drift", 1, "allocation_or_source_drift"),
        ("capture", 1, "retention_failure"),
        ("late", 5, "predecessor_unavailable"),
        ("admission", 1, "source_missing"),
        ("observe", 1, "retention_failure"),
        ("verify", 1, "retention_failure"),
        ("settle", 1, "settlement_failure"),
    ],
)
def test_serial(tmp_path, monkeypatch, fault, n, stop):
    root = tmp_path / "exercise"
    root.mkdir(mode=0o700)
    for name in ("inputs", "fixtures", "source", "questions", "private"):
        (root / name).mkdir()
    (root / "inputs/frozen").write_text("fixed")
    (root / "run-plan.json").write_bytes(launch.encode(plan(root)))
    fake = tmp_path / "program"
    fake.mkdir()
    (fake / "health.py").write_text(
        HEALTH.replace("FAIL", repr(fault)).replace("REPLY", repr(PROBE))
    )
    monkeypatch.setattr(launch, "HERE", fake)
    monkeypatch.setattr(launch, "PYTHON", sys.executable)

    # Commands deliberately use this interpreter, not the frozen research interpreter.
    def disk(_, phase):
        if fault == "space" or (
            (root / "runs/slot-01/child").exists() and fault == "disk"
        ):
            return "storage_floor"
        if fault == "inodes" and (root / "runs/slot-01/child").exists():
            return "inode_floor"
        return None

    if fault == "unreadable":
        statvfs = os.statvfs

        def failed(path):
            if path != root:
                return statvfs(path)
            # Give the fake queue a readable disk through admission. This
            # scenario exercises loss of the reading after a child has started.
            if (root / "runs/slot-01/child").exists():
                raise OSError
            return SimpleNamespace(f_frsize=4096, f_bavail=2**22, f_favail=200_000)

        monkeypatch.setattr(os, "statvfs", failed)
    else:
        monkeypatch.setattr(launch, "storage_stop", disk)

    def retain(root, row, record, evidence, metrics):
        if fault == "late" and row["sequence"] == 5:
            (root / "runs/slot-04/public_research/continuity/index.json").unlink()
        if fault == "capture":
            raise OSError(FAKE.decode())
        return {"retained": True}, "source_missing" if fault == "admission" else None

    def broken(*_):
        raise ValueError(FAKE.decode())

    if fault == "observe":

        def on_child(_):
            if (root / "runs/slot-01/child").exists():
                broken()

        monkeypatch.setattr(launch.Capture, "poll", on_child)
    if fault == "verify":
        monkeypatch.setattr(launch.Capture, "finish", broken)
    if fault == "settle":
        monkeypatch.setattr(launch, "check_slot", broken)

    batch = Trial(root, plan(root), FAKE.decode(), launch.Originals(root), retain)
    batch.fault = fault
    previous = signal.signal(signal.SIGTERM, batch.interrupt)
    try:
        terminal = batch.run()
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert terminal == json.loads((batch.logs / "batch-terminal.json").read_bytes())
    assert terminal["started"] == n and terminal["stop_reason"] == stop, terminal
    assert terminal["status"] == ("incomplete" if stop else "complete")
    assert terminal["probe"]["dispatches_upper_bound"] == int(
        fault not in {"route", "space"}
    )
    results = json.loads((batch.logs / "results.json").read_bytes())["dispositions"]
    assert [r["run_ref"] for r in results] == [f"slot-{i:02}" for i in range(1, 13)]
    assert all(
        r["disposition"] == "not_run" and r["terminal_reason"] == stop
        for r in results[n:]
    )
    view = snapshot(root)
    assert view["status"] == terminal["status"] and view["settled"] == n
    assert view["stop_reason"] == stop
    assert "active" not in view
    assert len(list((root / "runs").glob("slot-*"))) == n
    assert not (batch.logs / "active-slot.json").exists()
    if n:
        assert results[0]["disposition"] != "not_run"
        assert (batch.logs / "01.json").is_file()
    if fault == "unreadable":
        assert (
            json.loads((batch.logs / "01.json").read_bytes())["settled"]["free_bytes"]
            is None
        )
    if fault in ("missing", "settle"):
        assert terminal["generation_upper_bound"] == 145
    if fault == "cap":
        assert terminal["generation_upper_bound"] == 156
    if fault == "interrupt":
        assert terminal["signal"] == "SIGTERM"
    child = root / "runs/slot-01/child"
    if child.is_file():
        assert not Path("/proc", child.read_text()).exists()
    for p in batch.logs.glob("*"):
        assert FAKE not in p.read_bytes()
    with pytest.raises((ValueError, FileExistsError)):
        batch.run()
