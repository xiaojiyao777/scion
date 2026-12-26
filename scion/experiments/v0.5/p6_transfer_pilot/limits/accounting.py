"""Read campaign counters, never prompts or provider wording for classification."""

import json
import math
from collections import Counter

from .policy import BUDGET, MODEL

TOKENS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "reasoning_tokens": "reasoning_output_tokens",
    "cache_tokens": "cache_read_input_tokens",
}
STARTS = {"subject": "started_subjects", "analysis": "started_analyses", "checker": "started_checkers"}
CHECKPOINT = {
    **{v: v for v in STARTS.values()},
    "wall_seconds": "research_wall_seconds",
    "cpu_seconds": "research_cpu_seconds",
}
LIMITS = {
    **{v: BUDGET[f"public_{k}_runs"] for k, v in STARTS.items()},
    "research_wall_seconds": BUDGET["public_wall_seconds"],
    "research_cpu_seconds": BUDGET["public_cpu_seconds"],
}
LIMITS.update(
    {
        k: BUDGET[k]
        for k in (
            "physical_calls",
            "formal_evaluated_rounds",
            "outer_wall_seconds",
            "public_storage_bytes",
        )
    }
)


def count(v):
    return type(v) is int and v >= 0


def duration(v):
    return count(v) or (type(v) is float and math.isfinite(v) and v >= 0)


def mapping(v):
    return v if isinstance(v, dict) else {}


def read(path):
    try:
        if not path.is_symlink():
            return mapping(json.loads(path.read_bytes()))
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def size(directory):
    try:
        if directory.is_dir():
            return sum(
                f.stat().st_size for f in directory.rglob("*") if not f.is_symlink() and f.is_file()
            )
    except OSError:
        pass
    return None


def token_costs(usage, admitted):
    result = {}
    for key, name in TOKENS.items():
        values = [mapping(t).get(name) for t in usage]
        result[key] = sum(values) if len(values) == admitted and all(map(count, values)) else None
    return result


def admitted_calls(docs, traces, issues):
    ledgers = [mapping(mapping(d.get("proposal_runtime")).get("provider_calls")) for d in docs]
    raw = [d.get("budget_admitted") for d in ledgers]
    kinds = Counter(t.get("request_kind") for t in traces if type(t.get("request_kind")) is str)
    admitted = raw[0] if all(map(count, raw)) and raw[0] == raw[1] else None
    if not admitted or admitted != len(traces):
        issues.append("terminal_or_trace_gap")
    for d in ledgers:
        by_kind = mapping(d.get("by_request_kind"))
        if (
            d.get("cap") != BUDGET["physical_calls"]
            or not count(d.get("remaining"))
            or admitted is None
            or d["remaining"] + admitted != BUDGET["physical_calls"]
            or not all(map(count, by_kind.values()))
            or kinds != Counter(by_kind)
            or sum(kinds.values()) != len(traces)
        ):
            issues.append("provider_accounting_invalid")
    if any(
        t.get("model") != MODEL or mapping(t.get("llm_usage")).get("model", MODEL) != MODEL
        for t in traces
    ):
        issues.append("recorded_request_model_drift")
    if any(not count(t.get("attempt_index")) or t["attempt_index"] for t in traces):
        issues.append("unexpected_redispatch")
    if any(type(t.get("ok")) is not bool for t in traces):
        issues.append("incomplete_dispatch_trace")
    return admitted, raw


def _starts(root):
    """Only count a process that actually started, even when its action failed."""
    starts = Counter()
    for directory in sorted(root.glob("observation-*")):
        record = read(directory / "record.json")
        raw = mapping(record.get("usage"))
        public = mapping(read(directory / "public.json").get("usage"))
        allowed = {"analysis"} if record.get("mode") == "analysis" else {"subject", "checker"}
        if (
            record.get("mode") not in ("analysis", "subject_run")
            or not duration(raw.get("total_wall_seconds"))
            or set(raw) - allowed - {"total_wall_seconds"}
        ):
            return None
        for stage, field in STARTS.items():
            flag = mapping(raw[stage]).get("started") if stage in raw else False
            if type(flag) is not bool or not count(public.get(field)) or public[field] != flag:
                return None
            starts[field] += int(flag)
    return starts


def public_costs(root, traces, issues):
    indexes = [read(p) for p in root.glob("session-*-index.json")]
    if (
        (root / "material_failure.json").exists()
        or not indexes
        or not isinstance(read(root / "continuity/index.json").get("entries"), list)
    ):
        issues.append("persistence_failure")
    usage = [mapping(index.get("usage")) for index in indexes]
    for t in traces:
        ctx = mapping(t.get("structured_context"))
        usage.append(mapping(mapping(ctx.get("public_observation")).get("usage")))
    checkpoints, costs = {}, {}
    starts = _starts(root)
    for name, key in CHECKPOINT.items():
        numeric = count if name in STARTS.values() else duration
        values = [u[name] for u in usage if numeric(u.get(name))]
        value = checkpoints[key] = max(values, default=None)
        if value is None or len(values) != len(usage):
            issues.append("public_checkpoint_unavailable")
        elif value > LIMITS[key]:
            issues.append("public_budget_exceeded")
        if name in STARTS.values():
            if starts is None or starts[name] != value:
                issues.append("public_start_accounting_gap")
                costs[key] = None
            else:
                costs[key] = value
        else:
            costs[key] = None  # Publication can occur after the last checkpoint.
    costs["public_storage_bytes"] = size(root)
    return costs, checkpoints
