"""Reconcile slot files and produce a full-allocation batch terminal. No scheduling."""

import re
from collections import Counter
from pathlib import Path

from .accounting import (
    LIMITS,
    TOKENS,
    admitted_calls,
    count,
    duration,
    mapping,
    public_costs,
    read,
    size,
    token_costs,
)
from .policy import BUDGET, CEILING, ENVELOPE, MODEL, RULES, SLOTS, _matches

NORMAL = {"evaluated", "research_concluded", "resource_stop"}
CALLS = "physical_calls"
ROUNDS = "formal_evaluated_rounds"
BOUND = "admitted_dispatch_accounting_upper_bound"
STAGES = "formal_stage_upper_bound"
WALL = "outer_wall_seconds"


def _terminal(result, code, calls, errors, issues):
    stop, last = result.get("stop_reason"), mapping(result.get("last_execution_outcome"))
    reason, outcome = last.get("reason_code"), last.get("outcome")
    rounds = result.get("evaluated_rounds")
    if "OUTER_HARDWALL_EXCEEDED" in (stop, reason) or code == 124:
        return "interrupted", "native_hardwall"
    if (
        reason in ("USER_INTERRUPTED", "EXTERNAL_STOP_REQUESTED")
        or str(stop).startswith("signal:")
        or outcome == "interrupted"
    ):
        return "interrupted", "operator_interrupt"
    if reason == "PROVIDER_PROXY_UNAVAILABLE":
        return "infra_failure", "provider_proxy_unavailable"
    if "LLMAuthError" in errors:
        return "provider_failure", "provider_authentication_failure"
    if reason == "PROVIDER_BALANCE_EXHAUSTED" or "LLMBalanceError" in errors:
        return "provider_failure", "provider_quota_or_balance_exhausted"
    if reason == "PROVIDER_CALL_BLOCKED_INFRA":
        return "provider_failure", "provider_call_blocked_infra"
    if reason in ("ISOLATION_UNAVAILABLE", "PUBLIC_CLOSURE_INVALID") or str(reason).startswith(
        "FORMAL_"
    ):
        return "boundary_failure", "isolation_or_public_closure_fault"
    if reason == "PERSISTENCE_ERROR":
        return "persistence_failure", "persistence_failure"
    if not _matches(
        result, {"run_intent": "investigation", "formal_stage_limit": 1, "unknown_outcome_count": 0}
    ) or result.get("terminal_exception"):
        issues.append("invalid_investigation_terminal")
    signature = code, result.get("status"), stop, outcome, reason
    if (
        signature == (0, "completed", "formal_stage_limit_reached", "evaluated", "EVALUATION_COMPLETED")
        and rounds == 1
    ):
        return "evaluated", None
    if (
        signature == (0, "completed", "research_concluded", "research_concluded", "RESEARCH_CONCLUDED")
        and rounds == 0
    ):
        return "research_concluded", None
    if (
        signature
        == (
            21,
            "stopped",
            "execution_resource_exhausted",
            "resource_exhausted",
            "PROVIDER_CALL_CAP_EXHAUSTED",
        )
        and calls == BUDGET[CALLS]
    ):
        return "resource_stop", None
    return "infra_failure", "unexpected_terminal"


def _stages(results, metrics, issues):
    values = [d.get("evaluated_rounds") for d in results]
    n = values[0] if all(map(count, values)) and values[0] == values[1] else None
    if n not in (0, 1):
        issues.append("formal_count_unavailable_or_exceeded")
    elif any(
        not _matches(r.get("protocol_stage_counts"), {"screening": n, "validation": 0, "frozen": 0})
        for r in results
    ):
        issues.append("inconsistent_stage_count")
    if n != len(metrics) or any(m.get("stage") != "screening" for m in metrics):
        issues.append("missing_or_unexpected_formal_metrics")
    upper = max([len(metrics), *[v for v in values if count(v)], 1 if n is None else 0])
    return n, upper


def _conclusion(root, ref):
    if type(ref) is not str or not re.fullmatch(r"materials/\d+\.note", ref):
        return False
    return read(root / ref).get("operation") == "research_conclusion"


def check_slot(row, code, elapsed, forced=None):
    """Return (disposition, evidence, metric objects, batch stop). Keep all observed facts."""
    root = Path(row["campaign_dir"])
    paths = root / "status.json", root / "campaign_summary.json"
    docs = [read(p) for p in paths]
    results = [mapping(d.get("run_result")) for d in docs]
    result = results[1] or results[0]
    native = result.get("stop_reason")
    issues = []
    if not all(results) or not native:
        issues.append("formal_terminal_unavailable")
    elif results[0] != results[1]:
        issues.append("formal_terminal_conflict")
    envelope = read(root / "resource_envelope.json")
    if envelope != ENVELOPE or not _matches(envelope, ENVELOPE):
        issues.append("resource_envelope_drift")
    # Verification may leave V8 diagnostics even when screening never started.
    files = sorted((root / "metrics").glob("*.json"))
    diagnostics = [p for p in files if re.fullmatch(r"v8_failure_\d+\.json", p.name)]
    metric_paths = [p for p in files if p not in diagnostics]
    metrics = [read(p) for p in metric_paths]
    rounds, stage_upper = _stages(results, metrics, issues)
    trace_paths = sorted((root / "llm_traces").glob("*.json"))
    traces = [read(p) for p in trace_paths]
    admitted, raw = admitted_calls(docs, traces, issues)
    errors = sorted({t["error_type"] for t in traces if type(t.get("error_type")) is str})
    disposition, native_fault = _terminal(result, code, admitted, errors, issues)
    if any(d.get("balance_exhausted") is True for d in docs):
        issues.append("provider_quota_or_balance_exhausted")
    public = root / "public_research"
    if disposition == "research_concluded" and not _conclusion(public, result.get("conclusion_ref")):
        issues.append("publication_unavailable")
    costs, checkpoints = public_costs(public, traces, issues)
    costs.update(token_costs([t.get("llm_usage") for t in traces], admitted))
    wall = elapsed if duration(elapsed) else None
    costs.update(
        physical_calls=admitted,
        formal_evaluated_rounds=rounds,
        outer_wall_seconds=wall,
        total_wall_seconds=wall,
        storage_bytes=size(root),
        formal_wall_seconds=None,
        test_wall_seconds=None,
    )
    if wall is None or wall >= BUDGET[WALL]:
        issues.append("slot_wall_cap")
    if costs["public_storage_bytes"] is None or costs["storage_bytes"] is None:
        issues.append("storage_accounting_unavailable")
    if any(costs[k] is not None and costs[k] > limit for k, limit in LIMITS.items()):
        issues.append("slot_budget_exceeded")
    missing = {k: "unavailable or incomplete" for k, v in costs.items() if v is None}
    for k in ("research_wall_seconds", "research_cpu_seconds"):
        missing[k] = "public work checkpoints may precede final session publication"
    if native_fault:
        if native_fault != "unexpected_terminal":
            issues.insert(0, native_fault)
        else:
            issues.append(native_fault)
    if forced:
        issues.insert(0, forced)
    issues = list(dict.fromkeys(issues))
    stop = issues[0] if issues else None
    complete = (
        admitted
        and len(traces) == admitted
        and all(traces)
        and "provider_accounting_invalid" not in issues
        and "resource_envelope_drift" not in issues
        and all(results)
        and results[0] == results[1]
        and native
    )
    upper = max([len(traces), *[v for v in raw if count(v)], 0 if complete else BUDGET[CALLS]])
    if not complete:
        stage_upper = max(stage_upper, 1)
    evidence = {
        "original_status": str(paths[0]) if docs[0] else None,
        "original_summary": str(paths[1]) if docs[1] else None,
        "terminal_projection_matches": all(results) and results[0] == results[1],
        "native_stop_reason": native,
        "metric_refs": list(map(str, metric_paths)),
        "verification_diagnostic_refs": list(map(str, diagnostics)),
        "trace_count": len(traces),
        "trace_budget_matches": len(traces) == admitted,
        "raw_admitted": [v if count(v) else None for v in raw],
        "public_usage_checkpoints": checkpoints,
        "recorded_provider_errors": errors,
        "backend_model_revision_verified": False,
        "provider_currency_cost": None,
        "issues": issues,
    }
    reason = mapping(result.get("last_execution_outcome")).get("reason_code")
    record = {
        "run_ref": row["run_ref"],
        "disposition": disposition,
        "terminal_reason": (native if code == 0 else reason) or native or stop,
        "terminal_ref": evidence["original_summary"] or evidence["original_status"],
        "trace_refs": list(map(str, trace_paths)),
        "evidence_status": "incomplete" if stop else "usable",
        "costs": costs,
        "missing_costs": missing,
        BOUND: upper,
        STAGES: stage_upper,
        "batch_stop": stop,
    }
    return record, evidence, metrics, stop


def no_run(row, reason):
    return {
        "run_ref": row["run_ref"],
        "disposition": "not_run",
        "terminal_reason": reason,
        "terminal_ref": None,
        "trace_refs": [],
        "evidence_status": "missing",
        "costs": {},
        "missing_costs": {},
        BOUND: 0,
        STAGES: 0,
    }


def _probe_cost(probe):
    # None means dispatch was definitely not attempted. {} means lost evidence.
    p = mapping(probe)
    bound = p.get("dispatches_upper_bound")
    valid = (
        count(bound)
        and bound == 1
        and p.get("model") == MODEL
        and mapping(p.get("usage")).get("model", MODEL) == MODEL
        and p.get("success") is True
    )
    upper = 0 if probe is None else max(1, bound if count(bound) else 0)
    return {
        "dispatches_upper_bound": upper,
        "success": valid,
        "usage": token_costs([p.get("usage")], upper),
    }


def tally(records, probe, elapsed, stop=None):
    """Summarize twelve final dispositions, including every unstarted row."""
    health = _probe_cost(probe)
    active = [r for r in records if r["disposition"] != "not_run"]
    expected = [f"slot-{seq:02}" for seq in range(1, SLOTS + 1)]
    if [r["run_ref"] for r in records] != expected or records[: len(active)] != active:
        stop = stop or "allocation_incomplete_or_reordered"
    if any(r.get("batch_stop") for r in active[:-1]):
        stop = stop or "dispatch_after_stop"
    if not health["success"]:
        stop = stop or "generation_route_preflight_failed"
    if not duration(elapsed) or elapsed >= CEILING[WALL]:
        stop = stop or "batch_wall_cap"
    fields = {*LIMITS, *TOKENS, "test_wall_seconds", "formal_wall_seconds", "storage_bytes"}
    costs, missing = {}, {}
    for field in sorted(fields):
        values = [(r["run_ref"], r["costs"].get(field)) for r in active]
        valid = duration if field.endswith("_seconds") else count
        gaps = [ref for ref, v in values if not valid(v)]
        if gaps:
            missing[field] = {"run_refs": gaps, "known_sum": sum(v for _, v in values if valid(v))}
        costs[field] = None if gaps else sum(v for _, v in values)
    admitted, stages = 0, 0
    for r in active:
        stop = stop or r.get("batch_stop")
        if r["disposition"] not in NORMAL or r.get("evidence_status") != "usable":
            stop = stop or "incomplete_slot"
        for k, limit in LIMITS.items():
            value = r["costs"].get(k)
            if value is None and k in ("research_wall_seconds", "research_cpu_seconds"):
                continue
            if not (duration if k.endswith("_seconds") else count)(value) or value > limit:
                stop = stop or "slot_budget_unavailable_or_exceeded"
        admitted += _reserve(r, CALLS, BOUND)
        stages += _reserve(r, ROUNDS, STAGES)
    if len(active) != SLOTS:
        stop = stop or "allocation_incomplete"
    generation = admitted + health["dispatches_upper_bound"]
    if (
        admitted > CEILING[CALLS]
        or stages > CEILING[ROUNDS]
        or generation > RULES["total_generation_ceiling"]
    ):
        stop = stop or "batch_budget_exceeded"
    return {
        "status": "incomplete" if stop else "complete",
        "stop_reason": stop,
        "started": len(active),
        "dispositions": dict(Counter(r["disposition"] for r in records)),
        "elapsed_seconds": elapsed if duration(elapsed) else None,
        BOUND: admitted,
        STAGES: stages,
        "probe": health,
        "generation_upper_bound": generation,
        "costs": costs,
        "missing_costs": missing,
    }


def _reserve(record, field, key):
    actual, upper = record["costs"].get(field), record.get(key)
    return max(actual if count(actual) else BUDGET[field], upper if count(upper) else BUDGET[field])
