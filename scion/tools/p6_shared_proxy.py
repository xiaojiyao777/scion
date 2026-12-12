"""Shared-route stop policy for prospectively frozen serial P6 carriers.

Use guarded_options in the carrier's normal per-row audit and run_guarded_batch
in place of its final run_batch call. The carrier still owns allocation, route
preflight, launch, cost accounting, source retention and all not_run records.
"""
from __future__ import annotations

import json
from pathlib import Path

from scion.core.execution_outcome import PROVIDER_PROXY_UNAVAILABLE


STOP_FLAG = "--stop-on-proxy-unavailable"


def guarded_options(argv):
    """Parse the native P6 form with one explicit switch after all value pairs."""
    if (argv[1:5] != ["-B", "-m", "scion.cli.main", "run"]
            or argv[-1:] != [STOP_FLAG] or argv.count(STOP_FLAG) != 1):
        raise ValueError("expected the native P6 run with the shared proxy stop enabled")
    flags, values = argv[5:-1:2], argv[6:-1:2]
    options = dict(zip(flags, values, strict=True))
    if (len(options) != len(flags) or any(not f.startswith("--") or "=" in f for f in flags)
            or any(v.startswith("--") for v in values)
            or options.get("--provider-transient-retries") != "0"):
        raise ValueError("expected unique native options and zero Scion redispatches")
    return options


def _terminal(path):
    try:
        payload = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    result = payload.get("run_result") if isinstance(payload, dict) else None
    if (isinstance(result, dict) and isinstance(result.get("stop_reason"), str)
            and result["stop_reason"].strip()):
        return result
    return None


def _shared_stop(campaign):
    # Trace writes are best effort. The typed native outcome survives a lost
    # trace. Never parse provider prose or infer quota from the proxy status.
    status = _terminal(campaign / "status.json")
    summary = _terminal(campaign / "campaign_summary.json")
    if status and summary and status != summary:
        return "formal_terminal_conflict"
    result = summary or status
    if not result:
        return "formal_terminal_unavailable"
    outcome = result.get("last_execution_outcome")
    if outcome is None and not result["stop_reason"].startswith("execution_"):
        return None  # e.g. hardwall before the first completed attempt
    if not isinstance(outcome, dict) or not isinstance(outcome.get("reason_code"), str):
        return "formal_terminal_unavailable"
    reason = outcome.get("reason_code")
    if reason == PROVIDER_PROXY_UNAVAILABLE:
        return "provider_proxy_unavailable"
    if reason == "PROVIDER_BALANCE_EXHAUSTED":
        return "provider_quota_or_balance_exhausted"
    if reason == "PROVIDER_CALL_BLOCKED_INFRA":
        # The native run_result omits exception types. When the carrier has
        # no auth trace, preserve the typed block without inferring its cause.
        return "provider_call_blocked_infra"
    return None


def run_guarded_batch(run_batch, plan, log_dir, key, *, launch, preflight, collect, preserve):
    """Apply the frozen shared stop before the serial carrier admits another row."""
    policy = plan["model_policy"]
    if policy["sdk_retries"] != 0 or policy["scion_redispatch"] != 0:
        raise ValueError("P6 requires zero SDK retries and Scion redispatches")
    for row in plan["sequential_runs"]:
        guarded_options(row["argv"])

    def collect_guarded(row, code, elapsed, forced):
        record, evidence, metrics, stop = collect(row, code, elapsed, forced)
        if not stop:
            stop = _shared_stop(Path(row["campaign_dir"]))
            if stop == "provider_proxy_unavailable":
                record["disposition"] = "infra_failure"
                record["terminal_reason"] = PROVIDER_PROXY_UNAVAILABLE
            elif stop in {"provider_call_blocked_infra", "provider_quota_or_balance_exhausted"}:
                record["disposition"] = "provider_failure"
        return record, evidence, metrics, stop

    return run_batch(plan, log_dir, key, launch=launch, preflight=preflight,
                     collect=collect_guarded, preserve=preserve)
