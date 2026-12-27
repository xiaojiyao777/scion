"""Synthetic children in fresh directories. No credentials or real provider."""

import json
import os
import signal
import sys
from collections import Counter
from pathlib import Path

import execution as live
import pytest
from inquiry_plan import plan, save
from limits.fixtures import PROBE
from stop_policy import check_plan

FAKE = "offline-test-value"
HEALTH = """
import json, sys
probe = sys.argv[1] == "--probe"
if probe and fault == "lost":
    raise SystemExit(1)
if probe:
    response["success"] = fault != "probe"
    print(json.dumps(response))
else:
    print(json.dumps({"success": fault != "route", "dispatches_upper_bound": 0}))
"""

SLOT = """
import os,sys,json,time
from pathlib import Path
from stop_policy import BUDGET
from _p6_inquiry_limits.fixtures import campaign

row = json.loads(sys.argv[1])
assert os.environ["SCION_API_KEY"] == "offline-test-value"
fault = sys.argv[2]
kind = fault if fault in ("cap", "concluded", "balance", "proxy") else "evaluated"
code, _, _ = campaign(row, kind)
folder = Path(row["campaign_dir"])
# This old synthetic fixture embeds a 144-call ledger even under new limits.
for name in ("status.json", "campaign_summary.json"):
    p = folder / name
    native = json.loads(p.read_bytes())
    calls = native["proposal_runtime"]["provider_calls"]
    calls["cap"] = BUDGET["physical_calls"]
    calls["remaining"] = calls["cap"] - calls["budget_admitted"]
    p.write_text(json.dumps(native))
if fault in ("term", "stop", "disk", "inode", "slotclock", "expires", "capture", "unreadable"):
    import subprocess
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(12)"], start_new_session=True)
    (folder / "child").write_text(str(child.pid))
    time.sleep(12)
if fault == "missing":
    (folder / "status.json").unlink()
if fault == "gap":
    (folder / "llm_traces/000.json").unlink()
if fault == "drift":
    (folder.parents[1] / "inputs/frozen").write_text("drift")
raise SystemExit(code)
"""


class Trial(live.Batch):
    def command(self, row):
        fault = self.fault if row["sequence"] == 1 else ""
        if self.fault == "full":
            fault = "cap"
        if self.fault == "last" and row["sequence"] == 16:
            fault = "gap"
        return [sys.executable, "-B", "-c", SLOT, json.dumps(row), fault], {
            "PYTHONPATH": str(live.HERE),
            "SCION_API_KEY": self.key,
        }

    def poll(self, phase="running", until=None, reason="slot_wall_cap"):
        if not self.stop and (self.root / "runs/slot-01/child").exists():
            if self.fault == "stop":
                (self.logs / "stop-batch").touch()
            if self.fault == "term":
                os.kill(os.getpid(), signal.SIGTERM)
            if self.fault == "expires":
                self.deadline = 0
            if self.fault == "slotclock":
                until = 0
        return super().poll(phase, until, reason)


def fresh(root):
    root.mkdir(mode=0o700)
    for name in ("inputs", "fixtures", "source", "questions", "private"):
        (root / name).mkdir()
    (root / "inputs/frozen").write_text("fixed")
    schedule = plan(root)
    save(root / "run-plan.json", schedule)
    return schedule, live.Originals(root)


@pytest.mark.parametrize(
    "fault, n, stop",
    [
        ("ok", 16, None),
        ("full", 16, None),
        ("concluded", 16, None),
        ("route", 0, "route_unavailable"),
        ("probe", 0, "generation_route_preflight_failed"),
        ("lost", 0, "generation_route_preflight_failed"),
        ("prelaunch", 0, "storage_floor"),
        ("admission", 0, "storage_floor"),
        ("disk", 1, "storage_floor"),
        ("inode", 1, "inode_floor"),
        ("unreadable", 1, "storage_unavailable"),
        ("term", 1, "operator_interrupt"),
        ("stop", 1, "operator_interrupt"),
        ("slotclock", 1, "slot_wall_cap"),
        ("expires", 1, "batch_wall_cap"),
        ("proxy", 1, "provider_proxy_unavailable"),
        ("balance", 1, "provider_quota_or_balance_exhausted"),
        ("missing", 1, "formal_terminal_unavailable"),
        ("drift", 1, "allocation_or_source_drift"),
        ("capture", 1, "retention_failure"),
        ("verify", 1, "retention_failure"),
        ("settle", 1, "settlement_failure"),
        ("late", 12, "predecessor_unavailable"),
        ("during", 5, "predecessor_unavailable"),
        ("last", 16, "terminal_or_trace_gap"),
    ],
)
def test_full_ledger_after_process_cleanup(tmp_path, monkeypatch, fault, n, stop):
    root = tmp_path / "synthetic"
    schedule, originals = fresh(root)
    fake = tmp_path / "only-synthetic"
    fake.mkdir()
    (fake / "health.py").write_text(
        f"fault = {fault!r}\nresponse = {PROBE!r}\n" + HEALTH
    )
    monkeypatch.setattr(live.launch, "HERE", fake)
    monkeypatch.setattr(live.launch, "PYTHON", sys.executable)

    child = root / "runs/slot-01/child"

    def disk(_, phase):
        if fault == "prelaunch" or (fault == "admission" and phase == "slot"):
            return "storage_floor"
        if child.exists():
            return {
                "disk": "storage_floor",
                "inode": "inode_floor",
                "unreadable": "storage_unavailable",
            }.get(fault)
        return None

    monkeypatch.setattr(live, "storage_stop", disk)

    def retain(root, row, *_):
        if (fault, row["sequence"]) in (("late", 12), ("during", 5)):
            (root / "runs/slot-01/public_research/continuity/index.json").unlink()
        return {"retained": True}, None

    def broken(*_):
        raise ValueError(FAKE)

    if fault == "capture":
        monkeypatch.setattr(
            live.Capture, "poll", lambda _: broken() if child.exists() else None
        )
    if fault == "verify":
        monkeypatch.setattr(live.Capture, "finish", broken)
    if fault == "settle":
        monkeypatch.setattr(live, "check_slot", broken)

    batch = Trial(root, schedule, FAKE, originals, retain)
    batch.fault = fault
    previous = signal.signal(signal.SIGTERM, batch.interrupt)
    try:
        terminal = batch.run()
    finally:
        signal.signal(signal.SIGTERM, previous)
    assert terminal == live.read(batch.logs / "batch-terminal.json")
    assert terminal["started"] == n and terminal["stop_reason"] == stop, terminal
    assert terminal["status"] == ("incomplete" if stop else "complete")
    assert terminal["probe"]["dispatches_upper_bound"] == int(
        fault not in ("route", "prelaunch")
    )
    rows = live.read(batch.logs / "results.json")["dispositions"]
    assert [r["run_ref"] for r in rows] == [f"slot-{i:02}" for i in range(1, 17)]
    assert all(
        r["disposition"] == "not_run" and r["terminal_reason"] == stop for r in rows[n:]
    )
    summary = live.snapshot(root)
    assert summary["status"] == terminal["status"] and summary["settled"] == n
    assert summary["stop_reason"] == stop and "active" not in summary
    assert len(list((root / "runs").glob("slot-*"))) == n
    assert not (batch.logs / "active-slot.json").exists()
    start = live.read(batch.logs / "start.json")
    assert start["deadline_monotonic"] == start["start_monotonic"] + 32400
    if n:
        assert rows[0]["disposition"] != "not_run"
        deadline = live.read(batch.logs / "01.json")["start"]["deadline_monotonic"]
        assert 2700 <= deadline - start["start_monotonic"] < 2710
    if fault in ("missing", "settle", "last"):
        assert terminal["generation_upper_bound"] == 112 + n
    if fault == "full":
        assert terminal["generation_upper_bound"] == 1793
        assert terminal["dispositions"] == {"resource_stop": 16}
    if fault == "ok":
        assert terminal["formal_stage_upper_bound"] == 16
    if fault == "term":
        assert terminal["signal"] == "SIGTERM"
    if child.is_file():
        assert not Path("/proc", child.read_text()).exists()
    assert all(FAKE.encode() not in p.read_bytes() for p in batch.logs.glob("*"))
    with pytest.raises((ValueError, FileExistsError)):
        batch.run()


def test_three_independent_imports_for_each_prior(tmp_path):
    rows = plan(tmp_path)["sequential_runs"]
    sources = Counter()
    for row in rows:
        slot = live.allocation(tmp_path, row)
        if row["sequence"] <= 4:
            assert slot.imported is None
        else:
            sources[slot.imported] += 1
    assert sources == {
        tmp_path / f"runs/slot-{n:02}/public_research/continuity": 3
        for n in range(1, 5)
    }
    with pytest.raises(ValueError):
        live.allocation(
            tmp_path, rows[-1] | {"previous_library": rows[-2]["previous_library"]}
        )


@pytest.mark.parametrize(
    "option",
    [
        "--provider-call-cap",
        "--provider-transient-retries",
        "--outer-hardwall-sec",
        "--formal-stage-limit",
        "--isolate-formal",
        "--stop-on-proxy-unavailable",
    ],
)
def test_last_slot_drift_rejected_before_probe(tmp_path, option):
    schedule = plan(tmp_path)
    argv = schedule["sequential_runs"][-1]["argv"]
    if option in argv[-2:]:
        argv.remove(option)
    else:
        argv[argv.index(option) + 1] = "2"
    with pytest.raises(ValueError):
        check_plan(schedule)


def test_exercise_never_reads_credentials_and_uses_scripted_children(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(live, "CHECK", tmp_path)
    root = tmp_path / "carrier01"
    schedule, originals = fresh(root)
    batch = live.Exercise(root, schedule, "offline", originals, live.retain)
    batch.supply("route")
    batch.supply("probe")
    assert batch.probe == PROBE
    for row in schedule["sequential_runs"]:
        cmd, env = batch.command(row)
        assert Path(cmd[2]) == live.HERE / "exercise.py"
        assert cmd[3:5] == ["carrier01", row["run_ref"]]
        assert ("--formal" in cmd) == (row["sequence"] <= 2)
        assert (
            env["SCION_BASE_URL"] == "http://127.0.0.1:1"
            and env["SCION_API_KEY"] == "offline"
        )
        assert "SCION_API_KEY" not in row["environment"]


def test_same_length_edit_to_both_prior_copies_stops_later_import(tmp_path):
    root = tmp_path / "synthetic"
    schedule, originals = fresh(root)
    batch = Trial(root, schedule, FAKE, originals, live.retain)
    with_history = [schedule["sequential_runs"][i] for i in (4, 8, 12)]
    library = Path(with_history[0]["previous_library"])
    entry = {
        "kind": "note",
        "phase": "hypothesis",
        "session": 1,
        "bytes": 3,
        "source_condition": None,
        "origin_ref": "materials/000001.note",
        "ref": "files/set-000001/000000.bin",
    }
    files = library.parent / entry["origin_ref"], library / entry["ref"]
    for path in files:
        save(path, b"abc")
    save(library / "index.json", {"schema_version": 1, "entries": [entry]})
    before = live._published(library)
    assert before is not None
    batch.libraries["cv-base"] = (library, before)
    assert all(batch.library_intact(row) for row in with_history)
    for path in files:
        path.write_bytes(b"xyz")
    assert not batch.library_intact(with_history[-1])


def test_preexisting_operator_refused_before_any_launch(tmp_path):
    root = tmp_path / "synthetic"
    schedule, originals = fresh(root)
    (root / "operator").mkdir()
    batch = Trial(root, schedule, FAKE, originals, live.retain)
    with pytest.raises(FileExistsError):
        batch.run()
    assert not batch.logs.exists() and batch.probe is None


@pytest.mark.parametrize(
    "action", ["finalize_hypothesis", "select_hypothesis_candidate"]
)
def test_group_selector_follows_each_offered_export(action):
    observe = {"properties": {"action": {"enum": ["observe"]}, "match_ref": {}}}
    # H can run a measurement before the first permitted export, as in carrier01.
    live._handoff_schema({"oneOf": [observe]}, True)
    export = {"properties": {"action": {"enum": [action]}, "handoff_refs": {}}}
    schema = {"oneOf": [observe, export]}
    live._handoff_schema(schema, False)
    with pytest.raises(ValueError):
        live._handoff_schema(schema, True)
    export["properties"]["handoff_observations"] = {}
    live._handoff_schema(schema, True)
    with pytest.raises(ValueError):
        live._handoff_schema(schema, False)
    # No selector on any other action, even if an export also has the field.
    observe["properties"]["handoff_observations"] = {}
    with pytest.raises(ValueError):
        live._handoff_schema(schema, True)
