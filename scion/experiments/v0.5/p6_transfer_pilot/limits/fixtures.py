"""Synthetic campaign projections for offline fault injection in empty test directories."""

import json
from pathlib import Path

from .policy import BUDGET, ENVELOPE, MODEL

USAGE = {
    "input_tokens": 10,
    "output_tokens": 8,
    "reasoning_output_tokens": 3,
    "cache_read_input_tokens": 2,
}
PROBE = {"model": MODEL, "dispatches_upper_bound": 1, "success": True, "usage": USAGE}


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream)


def campaign(row, case="evaluated"):
    root = Path(row["campaign_dir"])
    public = root / "public_research"
    code, stop, outcome, reason = {
        "evaluated": (0, "formal_stage_limit_reached", "evaluated", "EVALUATION_COMPLETED"),
        "concluded": (0, "research_concluded", "research_concluded", "RESEARCH_CONCLUDED"),
        "cap": (21, "execution_resource_exhausted", "resource_exhausted", "PROVIDER_CALL_CAP_EXHAUSTED"),
        "proxy": (20, "execution_blocked_infra", "blocked_infra", "PROVIDER_PROXY_UNAVAILABLE"),
        "balance": (
            21,
            "execution_resource_exhausted",
            "resource_exhausted",
            "PROVIDER_BALANCE_EXHAUSTED",
        ),
        "wall": (124, "OUTER_HARDWALL_EXCEEDED", "interrupted", "OUTER_HARDWALL_EXCEEDED"),
    }[case]
    n = int(case == "evaluated")
    calls = BUDGET["physical_calls"] if case == "cap" else 1
    kind = "hypothesis_research_turn"
    result = {
        "status": "completed" if not code else "stopped",
        "stop_reason": stop,
        "run_intent": "investigation",
        "formal_stage_limit": 1,
        "evaluated_rounds": n,
        "protocol_stage_counts": {"screening": n, "validation": 0, "frozen": 0},
        "last_execution_outcome": {"outcome": outcome, "reason_code": reason},
        "unknown_outcome_count": 0,
    }
    _save(root / "resource_envelope.json", ENVELOPE)
    if n:
        _save(root / "metrics/screening.json", {"stage": "screening"})
    if case == "concluded":
        result["conclusion_ref"] = "materials/000001.note"
        _save(public / result["conclusion_ref"], {"operation": "research_conclusion", "reason": "test"})
    native = {
        "run_result": result,
        "proposal_runtime": {
            "provider_calls": {
                "budget_admitted": calls,
                "cap": 144,
                "remaining": 144 - calls,
                "by_request_kind": {kind: calls},
            }
        },
    }
    for f in ("status.json", "campaign_summary.json"):
        _save(root / f, native)
    usage = {
        "started_subjects": 0,
        "started_analyses": 0,
        "started_checkers": 0,
        "wall_seconds": 0.1,
        "cpu_seconds": 0.1,
    }
    _save(public / "session-000001-index.json", {"usage": usage, "entries": []})
    _save(public / "continuity/index.json", {"schema_version": 1, "entries": []})
    for i in range(calls):
        _save(
            root / f"llm_traces/{i:03d}.json",
            {
                "model": MODEL,
                "attempt_index": 0,
                "request_kind": kind,
                "structured_context": {"public_observation": {"usage": usage}},
                "llm_usage": USAGE,
                "ok": not code or case == "cap",
            },
        )
    return code, 1.0, None
