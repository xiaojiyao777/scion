"""No provider, no original run. Use driver.sh's operator search path."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import scope_batch as carrier
import scope_plan as study
from limits import policy as historical

policy, settle = study.policy, study.settle
fixtures = importlib.import_module(policy.__package__ + ".fixtures")


def campaign(row, case):
    # The previous synthetic fixtures hardcode 144 in both native ledgers.
    args = fixtures.campaign(row, case)
    for name in ("status.json", "campaign_summary.json"):
        path = Path(row["campaign_dir"]) / name
        doc = json.loads(path.read_bytes())
        ledger = doc["proposal_runtime"]["provider_calls"]
        ledger["cap"] = 64
        ledger["remaining"] -= 80
        path.write_text(json.dumps(doc))
    return args


def test_allocation_is_fresh_and_exposes_only_the_assigned_condition(tmp_path):
    schedule = study.plan(tmp_path)
    rows = schedule["sequential_runs"]
    assert [r["pair"] for r in rows] == ["cv-O", "wh-X", "cv-S", "wh-S", "cv-X", "wh-O"]
    assert {r["arm"] for r in rows} == {"11"}
    assert schedule["framework_git_revision"] == study.REV
    assert historical.SLOTS == 12 and historical.BUDGET["physical_calls"] == 144
    assert settle.LIMITS["physical_calls"] == 64
    assert settle.LIMITS["public_storage_bytes"] == 2**28
    assert schedule["ceiling"]["outer_wall_seconds"] == 10800
    assert schedule["rules"]["total_generation_ceiling"] == 385
    for block in (rows[::2], rows[1::2]):
        assert len({r["initial_tree_ref"] for r in block}) == 1
        assert len({r["question"] for r in block}) == 3
        assert {r["arm"] for r in block} == {"11"}
        for r in block:
            module = study.cases(r["pair"][:2])
            assert r["question"].startswith(module.question("O"))
            for k in ("S", "X"):
                assert (module.followup(k) in r["question"]) == (r["assignment"] == k)
            opts = policy.check_argv(r["argv"])
            assert not r["imported"] and "--research-materials" not in opts
            assert opts["--code-research-limits"].endswith(f"limits-{r['arm'][0]}.json")
            assert opts["--public-research"].endswith(r["arm"] + ".json")
            assert not r["previous_library"] and "SCION_API_KEY" not in r["environment"]
    schedule["sequential_runs"][5]["argv"].pop()
    with pytest.raises(ValueError):
        policy.check_plan(schedule)


def test_cap_counted_in_full_and_deadline_exclusive(tmp_path):
    records = []
    for row in study.plan(tmp_path)["sequential_runs"]:
        result, _, _, fault = settle.check_slot(row, *campaign(row, "cap"))
        assert not fault and result["disposition"] == "resource_stop"
        records.append(result)
    terminal = settle.tally(records, fixtures.PROBE, 10799)
    assert (
        terminal["status"] == "complete" and terminal["generation_upper_bound"] == 385
    )
    assert (
        settle.tally(records, fixtures.PROBE, 10800)["stop_reason"] == "batch_wall_cap"
    )
    assert settle.tally(records, {}, 1)["status"] == "incomplete"
    assert settle.tally(records[::-1], fixtures.PROBE, 1)["status"] == "incomplete"


@pytest.mark.parametrize("fault", ["balance", "proxy", "wall", "absent"])
def test_incomplete_and_unused_tail(tmp_path, fault):
    rows = study.plan(tmp_path)["sequential_runs"]
    args = (1, 1.0, None) if fault == "absent" else campaign(rows[0], fault)
    result, _, _, stop = settle.check_slot(rows[0], *args)
    assert stop
    records = [result] + [settle.no_run(r, stop) for r in rows[1:]]
    summary = settle.tally(records, fixtures.PROBE, 3.0, stop)
    assert summary["status"] == "incomplete"
    assert summary["started"] == 1 and summary["dispositions"]["not_run"] == 5
    if fault == "absent":
        assert summary["generation_upper_bound"] == 65


def test_disk_and_inode_floors(monkeypatch):
    st = SimpleNamespace(f_favail=100_000, f_frsize=1)
    monkeypatch.setattr(policy.os, "statvfs", lambda p: st)
    for phase, floor in [("prelaunch", 4.75), ("slot", 3.75), ("running", 3)]:
        st.f_bavail = int(floor * study.GIB)
        assert policy.storage_stop("/", phase) is None
        st.f_bavail -= 1
        assert policy.storage_stop("/", phase) == "storage_floor"
    st.f_favail -= 1
    assert policy.storage_stop("/", "running") == "inode_floor"


@pytest.mark.parametrize("mode", ["drift", "interrupt", "route", "probe"])
def test_no_dispatch_after_halt(tmp_path, monkeypatch, mode):
    root = tmp_path / "operator-test"
    root.mkdir(mode=0o700)
    study.save(root / "run-plan.json", study.plan(root))
    for name in ("inputs", "source", "private", "fixtures", "questions"):
        (root / name).mkdir()
    original = carrier.Originals(root)
    original.program = {}
    batch = carrier.native.Batch(root, study.plan(root), "offline", original, None)
    seen = []

    def supply(which):
        seen.append(which)
        if mode == which:
            batch.halt(which + "_unavailable")
        elif which == "probe":
            batch.probe = fixtures.PROBE
            if mode == "drift":
                (root / "run-plan.json").write_text("{}")
            else:
                (batch.logs / "stop-batch").touch()

    monkeypatch.setattr(batch, "supply", supply)
    monkeypatch.setattr(batch, "slot", lambda row: pytest.fail("unplanned dispatch"))
    terminal = batch.run()
    assert terminal["dispositions"] == {"not_run": 6}
    assert seen == (["route"] if mode == "route" else ["route", "probe"])
    assert (
        terminal["stop_reason"]
        == {
            "drift": "allocation_or_source_drift",
            "interrupt": "operator_interrupt",
            "route": "route_unavailable",
            "probe": "probe_unavailable",
        }[mode]
    )
    with pytest.raises(FileExistsError):
        batch.run()


def test_missing_credential_retains_every_position(tmp_path, monkeypatch):
    root = tmp_path / "without-credential"
    root.mkdir(mode=0o700)
    study.save(root / "run-plan.json", study.plan(root))
    for name in ("inputs", "source", "private", "fixtures", "questions"):
        (root / name).mkdir()
    original = carrier.Originals(root)
    original.program = {}
    batch = carrier.Live(root, study.plan(root), None, original, None)

    def bad_config():
        raise ValueError("sensitive-message")

    monkeypatch.setattr(carrier.launch, "credential", bad_config)
    monkeypatch.setattr(
        carrier.native.Batch, "supply", lambda *a: pytest.fail("unexpected request")
    )
    end = batch.run()
    assert end["dispositions"] == {"not_run": 6} and end["generation_upper_bound"] == 0
    assert end["stop_reason"] == "credential_unavailable" and end["started"] == 0
    for p in batch.logs.glob("*.json"):
        assert "sensitive-message" not in p.read_text()
