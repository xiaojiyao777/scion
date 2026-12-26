"""Synthetic operator ledgers only."""

import json

import health_segment as h
import pytest


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def settle(logs, states, n):
    state = states[n - 1]
    state.update(
        disposition="completed",
        terminal_reason="completed",
        trace_refs=["one"],
        costs={
            "physical_calls": 1,
            "formal_evaluated_rounds": 2,
            "public_storage_bytes": 0,
        },
    )
    ev = {
        "trace_budget_matches": True,
        "terminal_projection_matches": True,
        "trace_count": 1,
        "recorded_provider_errors": [],
    }
    save(logs / f"{n:02}.json", {"disposition": state, "evidence": ev})
    capture = logs / f"{n:02}.capture.json"
    save(capture, {"missing": []})
    save(
        logs / f"{n:02}.source.json",
        {"retention_status": "recorded", "source_capture_ref": str(capture)},
    )


def test_segment_lifecycle(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    prior, logs = old / h.LOG, new / h.LOG
    clock = {
        "start_monotonic": 10,
        "deadline_monotonic": 1_350_010,
        "started_utc": "2026-12-14T14:50:54+00:00",
    }
    save(prior / "batch-clock.json", clock)
    assert h.snapshot(old, new)["phase"] == "awaiting_original_terminal"
    save(
        prior / "batch-terminal.json",
        {"started": 165, "stop_reason": "operator_interrupt"},
    )
    rows = [
        {
            "sequence": n,
            "run_ref": f"slot-{n}",
            "campaign_dir": str(old / str(n)),
            "budget": {
                "physical_calls": 2,
                "formal_evaluated_rounds": 4,
                "public_storage_bytes": 100,
            },
        }
        for n in range(1, 301)
    ]
    states = [
        {
            "run_ref": r["run_ref"],
            "disposition": "not_run",
            "terminal_reason": "operator_interrupt",
        }
        for r in rows
    ]
    save(old / "run-plan.json", {"sequential_runs": rows})
    for n in range(1, 166):
        settle(prior, states, n)
    save(prior / "results.json", {"dispositions": states})
    assert h.snapshot(old, new)["phase"] == "awaiting_segment_start"
    save(logs / "batch-start.json", {"planned_rows": 135})
    save(
        new / "operator/original-batch-clock.json",
        dict(clock, deadline_monotonic=1_350_011),
    )
    with pytest.raises(ValueError, match="different original clock"):
        h.snapshot(old, new)
    save(new / "operator/original-batch-clock.json", clock)
    tail = [
        dict(
            row,
            original_sequence=row["sequence"],
            sequence=i,
            campaign_dir=str(new / str(i)),
        )
        for i, row in enumerate(rows[165:], 1)
    ]
    save(new / "run-plan.json", {"sequential_runs": tail})
    save(logs / "active-slot.json", {"run_ref": "slot-166"})
    assert h.snapshot(old, new)["phase"] == "awaiting_first_trace"
    traces = new / "1/llm_traces"
    save(traces / "1.json", {"ok": True, "finished_at": "first"})
    save(traces / "2.json", {"ok": False, "finished_at": "last"})
    live = h.snapshot(old, new)
    assert (
        live["active"]["last_success_at"] == "first"
        and live["active"]["last_success"] is False
    )
    assert (
        live["active"]["original_sequence"] == 166
        and live["active"]["dispatch_records"] == 2
    )
    assert live["phase"] == "dispatch_observed" and live["total_settled"] == 165
    (logs / "active-slot.json").unlink()
    settled = states[165:]
    settle(logs, settled, 1)
    save(logs / "results.json", {"dispositions": settled})
    save(
        logs / "batch-terminal.json",
        {"started": 1, "stop_reason": "provider_proxy_unavailable"},
    )
    stopped = h.snapshot(old, new)
    assert stopped["phase"] == "segment_stopped" and stopped["original_not_run"] == 135
    assert stopped["total_settled_costs"]["physical_calls"] == 166
    assert stopped["segment"]["settled_costs"]["physical_calls"] == 1
    assert stopped["original"]["retention"]["captures"] == 165
    (old / "166").mkdir()
    with pytest.raises(ValueError, match="duplicate execution"):
        h.snapshot(old, new)
    (old / "166").rmdir()
    save(logs / "batch-terminal.json", {"started": 1, "stop_reason": None})
    with pytest.raises(ValueError, match="partial terminal"):
        h.snapshot(old, new)
    tail[0]["run_ref"] = tail[1]["run_ref"]
    save(new / "run-plan.json", {"sequential_runs": tail})
    with pytest.raises(ValueError, match="unexpected segment allocation"):
        h.snapshot(old, new)
