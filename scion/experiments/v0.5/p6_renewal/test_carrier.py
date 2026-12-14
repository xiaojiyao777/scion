"""Offline allocation regressions. All callbacks below operate on temporary files."""

import json
import random
import urllib.request
from collections import Counter
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

if not Path(
    "/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json"
).is_file():
    pytest.skip("local renewal allocation required", allow_module_level=True)

import carrier as c
from tools.p6_shared_proxy import run_guarded_batch


@pytest.fixture
def plan():
    return c.read(c.ROOT / "run-plan.json")


def test_new_allocation_and_blinding(plan):
    rows = plan["sequential_runs"]
    ids = [r["run_ref"] for r in rows]
    assert len(ids) == len(set(ids)) == 300
    assert all(r.startswith(c.prep.STUDY + "/") for r in ids)
    assert set(Counter((r["stratum"], r["arm"]) for r in rows).values()) == {25}
    assert set(ids).isdisjoint(r["run_ref"] for r in c.read(c.prep.PRIOR / "assignment.json")["runs"])
    assert c.sizing()["24"]["C-B"] > 0.20 > c.sizing()["25"]["C-B"]
    for i in range(0, 300, 3):
        block = rows[i : i + 3]
        assert {r["arm"] for r in block} == set("ABC")
        assert len({(r["block_ref"], r["task_ref"], r["initial_tree_ref"]) for r in block}) == 1
    assert [r["campaign_ref"] for r in c.read(c.ROOT / "initial-p7-handoff.json")["research_rows"]] == ids
    random.Random(c.prep.BLIND_SEED).shuffle(ids)
    mapping = c.read(c.ROOT / "private/blind-slot-allocation.json")
    assert [r["run_ref"] for r in mapping] == ids
    assert len({r["blind_ref"] for r in mapping}) == 300
    policy = c.read(c.ROOT / "private/review-policy.json")
    assert len(policy["reviewer_slots"]) == 2
    assert c.read(c.ROOT / "declaration.json")["require_semantic_reconciliation"] is True


def test_p7_no_substitutions(plan):
    expected = []
    for problem in ("warehouse", "cvrp"):
        rows = [r for r in plan["sequential_runs"] if r["stratum"] == problem + "/open"]
        expected.extend(r["run_ref"] for r in rows[:3])
    frozen = c.read(c.ROOT / "p7-preallocation.json")
    assert [r["campaign_ref"] for r in frozen["reservations"]] == expected
    assert frozen["confirmation_caps"]["solver_subprocesses"] == 1620
    assert frozen["actual_confirmations"] == 0
    assert all(r["actual_terminal_nomination_ref"] is None for r in frozen["reservations"])


def test_real_switches_not_stripped_from_launch(plan):
    before = json.dumps(plan)
    original_options = c.verify_slot_options(plan)
    assert all(r["argv"][-1] != c.prep.STOP_FLAG for r in original_options["sequential_runs"])
    assert json.dumps(plan) == before


@pytest.mark.parametrize("fault", ["no-stop", "retry", "env", "treatment", "extra-flag"])
def test_reject_changed_cli(plan, fault):
    row = plan["sequential_runs"][0]
    argv = row["argv"]
    if fault == "no-stop":
        argv.pop()
    if fault == "retry":
        argv[argv.index("--provider-transient-retries") + 1] = "1"
    if fault == "env":
        row["environment"]["SCION_MODEL"] = "different"
    if fault == "treatment":
        argv[argv.index("--public-research") + 1] = str(c.ROOT / "inputs/research-config/diagnostic-C.json")
    if fault == "extra-flag":
        argv[-1:-1] = ["--extra", "true"]
    with pytest.raises(ValueError):
        c.verify_slot_options(plan)


def test_guard_first_block_and_dynamic_floor(plan, tmp_path):
    guard = c.old.legacy.StorageGuard(tmp_path, c.storage_policy())
    assert guard.floor + guard.reserve_for(plan["sequential_runs"][:3]) == 22 * c.GIB
    guard.blind_bytes = 12 * c.GIB
    assert guard.floor + guard.reserve_for(plan["sequential_runs"][3:6]) == 27 * c.GIB


def test_capacity_binding(plan):
    if not (c.ROOT / "operator/capacity.json").is_file():
        pytest.skip("capacity sampling not complete")
    assert set(c.capacity_check(plan)) == {"operator/capacity.json", "operator/ratios.json"}
    plan["ceiling"]["physical_calls"] += 1
    with pytest.raises(ValueError, match="capacity"):
        c.capacity_check(plan)


def test_run_requires_exact_queue_end_and_current_storage(monkeypatch):
    import renewal_queue

    sample = {
        "choice_ended_utc": "fixture",
        "required_bytes": renewal_queue.REQUIRED,
        "available_bytes": renewal_queue.REQUIRED,
        "available_inodes": 200_000,
    }
    monkeypatch.setattr(c, "read", lambda _: sample)
    monkeypatch.setattr(renewal_queue, "terminal", lambda: "other")
    monkeypatch.setattr(renewal_queue, "readiness", lambda: pytest.fail("premature readiness"))
    with pytest.raises(ValueError, match="queue admission"):
        c.confirm_admission()
    monkeypatch.setattr(renewal_queue, "terminal", lambda: "fixture")
    monkeypatch.setattr(renewal_queue, "readiness", lambda: "second-check")
    assert c.confirm_admission() == "second-check"
    sample["available_bytes"] -= 1
    with pytest.raises(ValueError, match="queue admission"):
        c.confirm_admission()


def test_no_key_stops_before_route(tmp_path):
    assert c.probe(tmp_path, None) is False
    assert c.read(tmp_path / "route-error.json") == {"error_type": "missing_operator_key"}


def test_empty_route_uses_supplied_log_root_and_no_study_id(tmp_path, monkeypatch):
    def reject_empty(request, timeout):
        assert request.data == b"{}" and timeout == 10
        assert request.full_url == "http://127.0.0.1:8080/v1/chat/completions"
        raise HTTPError(
            request.full_url, 400, "fixture", {}, BytesIO(b'{"error":{"code":"invalid_request"}}')
        )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=reject_empty))
    assert c.old.carrier.probe_route(tmp_path, "offline-only")
    assert c.read(tmp_path / "provider-preflight.json")["generation_requests"] == 0


def test_guarded_activation_with_simulated_group_wait(plan, tmp_path, monkeypatch):
    import pacing

    # Exercise the actual callback chain, substituting clock, quota and final process spawn.
    row = plan["sequential_runs"][0]
    row["campaign_dir"] = str(tmp_path / "mock")
    row["argv"][-2] = row["campaign_dir"]
    c.prep.render.save(tmp_path, "run-plan.json", plan)
    cases = c.old.check_case_ledger(c.ROOT, {"source_revision": c.prep.REV})
    guard = c.old.legacy.StorageGuard(tmp_path, c.storage_policy())
    monkeypatch.setattr(guard, "sample", lambda: {"available_bytes": 23 * c.GIB, "available_inodes": 250_000})
    ticks = iter([0, 7200, 7200])
    monkeypatch.setattr(pacing, "time", SimpleNamespace(monotonic=lambda: next(ticks)))

    def admit(_, logs, *_args):
        c.prep.render.save(logs, "01.quota-1.json", {"cached": {"measured": 1}})

    def stub(slot, _logs, _key, deadline, stop):
        assert deadline == 1_350_000 and stop() is None
        assert slot["argv"][-1] == "--stop-on-proxy-unavailable"
        return 0, None

    monkeypatch.setattr(pacing, "before_group", admit)
    bindings = {row["run_ref"]: {}}
    launch, collect, _ = c.old.callbacks(plan, guard, cases, bindings, native_spawn=stub)
    launch, collect = pacing.wrap_callbacks(launch, collect, tmp_path, guard)
    assert launch(row, tmp_path, None, 1_350_000, lambda: None) == (0, None)
    assert c.read(tmp_path / "01.storage.json")["required_available_bytes"] == 22 * c.GIB
    record, evidence, _, _ = collect(row, 0, 7215, None)
    assert record["costs"]["outer_wall_seconds"] == record["costs"]["total_wall_seconds"] == 15
    assert evidence["group_preparation_seconds"] == 7200


@pytest.mark.parametrize("fault", ["rejected_preflight", "shared_proxy", "missing_terminal"])
def test_serial_stops_and_preserves_every_unstarted_id(plan, tmp_path, fault):
    # No real campaign path, no runnable CLI, no live preflight, no operator credentials.
    rows = plan["sequential_runs"]
    for row in rows:
        row["campaign_dir"] = str(tmp_path / f"fixture-{row['sequence']}")
        row["argv"][0] = "disabled"
    launches = []

    def fake(row, *_):
        assert not launches
        launches.append(row["run_ref"])
        case = Path(row["campaign_dir"])
        case.mkdir()
        if fault == "shared_proxy":
            c.prep.render.save(
                case,
                "status.json",
                {
                    "run_result": {
                        "stop_reason": "execution_blocked",
                        "last_execution_outcome": {"reason_code": "PROVIDER_PROXY_UNAVAILABLE"},
                    }
                },
            )
        return 20, None

    def collect(row, *_):
        return (
            {
                "run_ref": row["run_ref"],
                "disposition": "infra_failure",
                "terminal_reason": "fixture",
                "costs": {"physical_calls": 1},
            },
            {"trace_budget_matches": True},
            [],
            None,
        )

    logs = tmp_path / "logs"
    result = run_guarded_batch(
        c.old.carrier.run_batch,
        plan,
        logs,
        None,
        launch=fake,
        preflight=lambda *_: fault != "rejected_preflight",
        collect=collect,
        preserve=lambda *_: None,
    )
    assert [r["run_ref"] for r in result] == [r["run_ref"] for r in rows]
    expected = {
        "rejected_preflight": "generation_route_preflight_failed",
        "shared_proxy": "provider_proxy_unavailable",
        "missing_terminal": "formal_terminal_unavailable",
    }[fault]
    assert len(launches) == (fault != "rejected_preflight")
    assert all(
        d["disposition"] == "not_run" and d["terminal_reason"] == expected for d in result[len(launches) :]
    )
    assert c.read(logs / "batch-terminal.json")["stop_reason"] == expected
