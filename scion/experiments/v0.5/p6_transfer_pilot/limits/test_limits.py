"""Deterministic fault replays. No subprocess or network in these tests."""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from pilot_plan import plan

from . import (
    RULES,
    check_argv,
    check_plan,
    check_slot,
    no_run,
    storage_stop,
    tally,
)
from .fixtures import PROBE, campaign


def change(path, **values):
    data = json.loads(path.read_bytes())
    path.write_text(json.dumps(data | values))


@pytest.mark.parametrize(
    "field",
    [
        "--isolate-formal",
        "--stop-on-proxy-unavailable",
        "--provider-call-cap",
        "--formal-stage-limit",
        "--provider-transient-retries",
        "--outer-hardwall-sec",
    ],
)
def test_no_relaxation_at_slot_12(tmp_path, field):
    data = plan(tmp_path)
    check_plan(data)
    argv = data["sequential_runs"][-1]["argv"]
    if field in argv[-2:]:
        argv.remove(field)
    else:
        argv[argv.index(field) + 1] = "2"
    with pytest.raises(ValueError):
        check_plan(data)


def test_config_before_health(tmp_path):
    data = plan(tmp_path)
    argv = data["sequential_runs"][0]["argv"]
    for arg in ("--provider-transient-retries", "--isolate-formal", "--stop-on-proxy-unavailable"):
        with pytest.raises(ValueError):
            check_argv(argv[:-2] + [arg, "0"] + argv[-2:])
    for field in ("scion_redispatch", "sdk_retries"):
        with pytest.raises(ValueError):
            check_plan(data | {"model_policy": data["model_policy"] | {field: True}})
    data["sequential_runs"][0]["budget"]["formal_evaluated_rounds"] = True
    with pytest.raises(ValueError):
        check_plan(data)


@pytest.mark.parametrize("phase,floor", [("prelaunch", 14), ("slot", 9.5), ("running", 8)])
def test_floors(monkeypatch, phase, floor):
    stat = SimpleNamespace(f_favail=100_000, f_bavail=int(floor * 2**30), f_frsize=1)
    monkeypatch.setattr("os.statvfs", lambda _: stat)
    assert not storage_stop(".", phase)
    stat.f_bavail -= 1
    assert storage_stop(".", phase) == "storage_floor"
    stat.f_bavail += 1
    stat.f_favail -= 1
    assert storage_stop(".", phase) == "inode_floor"


@pytest.mark.parametrize(
    "case,expected",
    [
        ("proxy", "provider_proxy_unavailable"),
        ("balance", "provider_quota_or_balance_exhausted"),
        ("wall", "native_hardwall"),
        ("forced", "operator_interrupt"),
        ("storage", "storage_floor"),
        ("lost", "formal_terminal_unavailable"),
        ("gap", "terminal_or_trace_gap"),
        ("empty_proxy", "provider_proxy_unavailable"),
        ("model", "recorded_request_model_drift"),
        ("conflict", "formal_terminal_conflict"),
        ("redispatch", "unexpected_redispatch"),
        ("formal", "missing_or_unexpected_formal_metrics"),
        ("no_public", "persistence_failure"),
        ("isolation", "isolation_or_public_closure_fault"),
        ("auth", "provider_authentication_failure"),
        ("early", "unexpected_terminal"),
        ("slot_wall", "slot_wall_cap"),
        ("material", "persistence_failure"),
        ("bad_public", "public_budget_exceeded"),
        ("publication", "publication_unavailable"),
        ("admitted", "terminal_or_trace_gap"),
        ("over", "formal_count_unavailable_or_exceeded"),
    ],
)
def test_stop_on_second_slot_preserves_prefix_and_suffix(tmp_path, case, expected):
    rows = plan(tmp_path)["sequential_runs"]
    first, *_ = check_slot(rows[0], *campaign(rows[0]))
    before = deepcopy(first)
    row = rows[1]
    fixture = {"empty_proxy": "proxy", "publication": "concluded"}.get(
        case, case if case in ("wall", "proxy", "balance") else "evaluated"
    )
    code, elapsed, forced = campaign(row, fixture)
    root = Path(row["campaign_dir"])
    trace, public = root / "llm_traces/000.json", root / "public_research"
    if case in ("forced", "storage"):
        forced = expected
    elif case == "slot_wall":
        elapsed = 3600
    elif case == "lost":
        (root / "status.json").unlink()
    elif case == "conflict":
        change(root / "status.json", run_result={"stop_reason": "conflict"})
    elif case in ("gap", "empty_proxy"):
        trace.unlink()
    elif case == "model":
        change(trace, model="other")
    elif case == "redispatch":
        change(trace, attempt_index=1)
    elif case == "auth":
        change(trace, error_type="LLMAuthError")
    elif case == "formal":
        (root / "metrics/screening.json").unlink()
    elif case == "material":
        (public / "material_failure.json").touch()
    elif case == "no_public":
        (public / "session-000001-index.json").unlink()
    elif case == "publication":
        (public / "materials/000001.note").unlink()
    elif case == "bad_public":
        change(public / "session-000001-index.json", usage={"started_subjects": 49})
    elif case in ("over", "admitted", "early", "isolation"):
        for name in ("status.json", "campaign_summary.json"):
            p = root / name
            doc = json.loads(p.read_bytes())
            if case == "over":
                doc["run_result"]["evaluated_rounds"] = 2
            elif case == "admitted":
                doc["proposal_runtime"]["provider_calls"]["budget_admitted"] = 145
            elif case == "early":
                doc["run_result"]["stop_reason"] = "unexpected"
            else:
                doc["run_result"]["last_execution_outcome"]["reason_code"] = "ISOLATION_UNAVAILABLE"
            p.write_text(json.dumps(doc))
    record, evidence, _, stop = check_slot(row, code, elapsed, forced)
    assert stop == expected and stop in evidence["issues"]
    records = [first, record, *[no_run(r, stop) for r in rows[2:]]]
    terminal = tally(records, PROBE, 4000)
    assert terminal["status"] == "incomplete" and terminal["stop_reason"] == expected
    assert terminal["started"] == 2 and terminal["dispositions"]["not_run"] == 10
    assert first == before and first["disposition"] == "evaluated"
    assert [r["run_ref"] for r in rows] == [r["run_ref"] for r in records]
    if case in ("lost", "gap", "conflict", "empty_proxy"):
        assert terminal["generation_upper_bound"] == 1 + 144 + 1
    if case == "admitted":
        assert terminal["generation_upper_bound"] == 1 + 145 + 1
    if case == "over":
        assert terminal["formal_stage_upper_bound"] == 3


@pytest.mark.parametrize(
    "probe,bound",
    [(None, 0), ({}, 1), (PROBE | {"success": False}, 1), (PROBE | {"dispatches_upper_bound": 2}, 2)],
)
def test_preflight_keeps_twelve_rows(tmp_path, probe, bound):
    records = [no_run(r, "probe") for r in plan(tmp_path)["sequential_runs"]]
    final = tally(records, probe, 0)
    assert final["generation_upper_bound"] == bound and final["started"] == 0
    assert final["dispositions"] == {"not_run": 12} and final["status"] == "incomplete"


def test_missing_initial_trace_never_clears_typed_proxy_fault(tmp_path):
    row = plan(tmp_path)["sequential_runs"][0]
    args = campaign(row, "proxy")
    root = Path(row["campaign_dir"])
    (root / "llm_traces/000.json").unlink()
    for name in ("status.json", "campaign_summary.json"):
        change(
            root / name,
            proposal_runtime={
                "provider_calls": {
                    "budget_admitted": 0,
                    "by_request_kind": {},
                    "cap": 144,
                    "remaining": 144,
                }
            },
        )
    record, evidence, _, stop = check_slot(row, *args)
    assert stop == "provider_proxy_unavailable" and "terminal_or_trace_gap" in evidence["issues"]
    assert record["admitted_dispatch_accounting_upper_bound"] == 144


def test_failed_local_action_and_missing_usage(tmp_path):
    row = plan(tmp_path)["sequential_runs"][0]
    args = campaign(row, "concluded")
    root = Path(row["campaign_dir"])
    (root / "metrics").mkdir()
    (root / "metrics/v8_failure_123.json").write_text('{"error":"local rejection"}')
    change(
        root / "llm_traces/000.json",
        llm_usage={"output_tokens": 3},
        error="PROVIDER_PROXY_UNAVAILABLE",
        error_type="LLMRateLimitError",
    )
    public = root / "public_research"
    usage = {"started_subjects": 1, "started_analyses": 0, "started_checkers": 0}
    check = public / "session-000001-index.json"
    change(check, usage=usage | {"wall_seconds": 2, "cpu_seconds": 1})
    loc = public / "observation-000001"
    loc.mkdir()
    (loc / "record.json").write_text(
        json.dumps(
            {
                "mode": "subject_run",
                "reason_code": "OUTPUT_LIMIT",
                "usage": {"subject": {"started": True}, "total_wall_seconds": 1.2},
            }
        )
    )
    (loc / "public.json").write_text(json.dumps({"usage": usage}))
    row["arm"] = "A"
    record, evidence, metrics, stop = check_slot(row, *args)
    assert not stop and not metrics and evidence["verification_diagnostic_refs"]
    assert record["costs"]["research_cpu_seconds"] is None
    assert evidence["public_usage_checkpoints"]["research_cpu_seconds"] == 1
    assert record["costs"]["input_tokens"] is None and record["costs"]["output_tokens"] == 3
    assert record["costs"]["started_subjects"] == 1 and record["costs"]["started_checkers"] == 0
    change(loc / "public.json", usage=usage | {"started_checkers": 1})
    assert check_slot(row, *args)[-1] == "public_start_accounting_gap"


def test_exhaustion_and_completed_stage_are_both_preserved(tmp_path):
    rows = plan(tmp_path)["sequential_runs"]
    args = campaign(rows[0], "cap")
    root = Path(rows[0]["campaign_dir"])
    for name in ("status.json", "campaign_summary.json"):
        p = root / name
        result = json.loads(p.read_bytes())["run_result"]
        result["evaluated_rounds"] = result["protocol_stage_counts"]["screening"] = 1
        change(p, run_result=result)
    (root / "metrics").mkdir()
    (root / "metrics/step.json").write_text('{"stage":"screening"}')
    record, _, metrics, stop = check_slot(rows[0], *args)
    assert not stop and record["disposition"] == "resource_stop" and len(metrics) == 1
    records = [record | {"run_ref": r["run_ref"]} for r in rows]
    final = tally(records, PROBE, 43_199)
    assert final["status"] == "complete" and not final["stop_reason"]
    assert final["generation_upper_bound"] == RULES["total_generation_ceiling"] == 1729
    assert final["formal_stage_upper_bound"] == 12 and final["costs"]["physical_calls"] == 1728
    assert tally(records, PROBE, 43_200)["stop_reason"] == "batch_wall_cap"
    assert tally(records[:-1], PROBE, 13)["status"] == "incomplete"
    assert tally(records[::-1], PROBE, 13)["status"] == "incomplete"
    records[0]["batch_stop"] = "operator_interrupt"
    assert tally(records, PROBE, 13)["stop_reason"] == "dispatch_after_stop"
    records[0]["batch_stop"] = None
    records[1] = no_run(rows[1], "missing")
    assert tally(records, PROBE, 13)["stop_reason"] == "allocation_incomplete_or_reordered"
