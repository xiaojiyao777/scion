import json

import pytest
from health_loop import snapshot


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value))


def setup_logs(root):
    budget = {"physical_calls": 144, "formal_evaluated_rounds": 1}
    plan = [
        {"sequence": n, "run_ref": f"slot-{n:02}", "budget": budget}
        for n in range(1, 9)
    ]
    rows = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in plan]
    save(root / "run-plan.json", {"sequential_runs": plan})
    save(root / "operator/initial-dispositions.json", rows)
    save(
        root / "operator/freeze.json",
        {"rules": {"min_free_bytes": 1, "min_free_inodes": 1}},
    )
    return root / "operator/execution", rows


def test_active_is_not_settled_or_skipped(tmp_path):
    logs, _ = setup_logs(tmp_path)
    save(logs / "active-slot.json", {"run_ref": "slot-01", "started_utc": "t0"})
    save(
        tmp_path / "runs/slot-01/llm_traces/01.json",
        {"ok": True, "user_prompt": "private"},
    )
    view = snapshot(tmp_path)
    assert view["settled"] == 0 and view["not_run"] is None
    assert view["active"]["trace_records"] == 1 and view["active"]["latest"]["ok"]
    assert "private" not in json.dumps(view)


def test_shared_stop_and_mismatched_ledger(tmp_path):
    logs, rows = setup_logs(tmp_path)
    rows[0].update(
        disposition="infra_failure",
        costs={"physical_calls": 0, "formal_evaluated_rounds": 0},
    )
    save(
        logs / "01.json",
        {
            "disposition": rows[0],
            "evidence": {
                "trace_budget_matches": True,
                "terminal_projection_matches": True,
                "request_audit": {"exception": "FirstTraceUnavailable"},
            },
        },
    )
    save(logs / "results.json", {"dispositions": rows})
    terminal = {"started": 1, "dispositions": {"infra_failure": 1, "not_run": 7}}
    save(logs / "batch-terminal.json", terminal)
    view = snapshot(tmp_path)
    assert view["settled"] == 1 and view["not_run"] == 7
    assert len(view["issues"]) == 2
    terminal["started"] = 0
    save(logs / "batch-terminal.json", terminal)
    with pytest.raises(ValueError, match="terminal"):
        snapshot(tmp_path)


def test_retention_gaps_and_budget(tmp_path):
    logs, rows = setup_logs(tmp_path)
    rows[0].update(
        disposition="evaluated",
        costs={"physical_calls": 52, "formal_evaluated_rounds": 1},
    )
    save(
        logs / "01.json",
        {
            "disposition": rows[0],
            "evidence": {
                "trace_budget_matches": True,
                "terminal_projection_matches": True,
            },
        },
    )
    save(logs / "dispositions-progress.json", {"dispositions": rows})
    save(logs / "capture.json", {"missing": ["candidate"]})
    save(
        logs / "01.source.json",
        {
            "retention_status": "recorded",
            "source_capture_ref": str(logs / "capture.json"),
        },
    )
    view = snapshot(tmp_path)
    assert (
        view["captures"]
        == view["missing_capture_items"]
        == view["formal_stages_known"]
        == 1
    )
    assert not view["issues"] and view["settled_calls_known"] == 52
