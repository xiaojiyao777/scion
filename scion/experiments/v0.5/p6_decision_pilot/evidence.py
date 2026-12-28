"""Serial formal pilot. Extend the original accounting with explicit isolation and retention."""

import json
import re
import shutil
from collections import Counter
from pathlib import Path

from p6_transfer_live.capture import Capture, _tree
from p6_transfer_pilot.limits.accounting import (
    CHECKPOINT,
    STARTS,
    _starts,
    count,
    duration,
    read,
    size,
    token_costs,
)
from scion.core.resource_envelope import ResourceEnvelope
from scion.observation.config import load_public_research
from scion.proposal.context_snapshot import validate_public_research_projection
from tools.p6_shared_proxy import _shared_stop


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class PilotCapture(Capture):
    """A later round may use a champion promoted by an earlier round."""

    def __init__(self, root, row):
        super().__init__(root, dict(row, run_ref=row["slot"]))

    def _observe(self, folder, *, final):
        body = read(folder / "request.json")
        if not body:
            return super()._observe(folder, final=final)
        source = Path(body["workspace"])
        if source.parent != self.out / "champions":
            return super()._observe(folder, final=final)
        require(
            re.fullmatch(r"champion_v[1-9][0-9]*", source.name), "unplanned_champion"
        )
        raw = (folder / "request.json").read_bytes()
        require(
            self.requests.setdefault(folder.name, raw) == raw,
            "changed_execution_request",
        )
        return True


def inactive(row, reason):
    return {
        "run_ref": row["run_ref"],
        "disposition": "not_run",
        "terminal_reason": reason,
        "terminal_ref": None,
        "evidence_status": "missing",
        "costs": {},
    }


def result_type(code, reason, errors, evaluated, forced):
    if reason == "PROVIDER_PROXY_UNAVAILABLE":
        return "infra_failure", "provider_proxy_unavailable"
    if "LLMAuthError" in errors:
        return "provider_failure", "provider_authentication_failure"
    if "LLMBalanceError" in errors or reason == "PROVIDER_BALANCE_EXHAUSTED":
        return "provider_failure", "provider_quota_or_balance_exhausted"
    if reason == "PROVIDER_CALL_BLOCKED_INFRA":
        return "provider_failure", "provider_call_blocked_infra"
    if reason == "FORMAL_EXECUTION_CANCELLED" and (
        forced == "slot_wall_cap" or code == 124
    ):
        return "resource_stop", None
    if reason in {
        "ISOLATION_UNAVAILABLE",
        "PUBLIC_CLOSURE_INVALID",
    } or reason.startswith("FORMAL_"):
        return "boundary_failure", "isolation_or_public_closure_fault"
    if "PERSISTENCE" in reason:
        return "persistence_failure", "persistence_failure"
    if forced == "slot_wall_cap":
        return "resource_stop", None
    if (
        forced
        or reason.startswith("signal:")
        or reason in {"USER_INTERRUPTED", "EXTERNAL_STOP_REQUESTED"}
    ):
        return "interrupted", forced or "operator_interrupt"
    if code in {21, 124} or reason in {
        "OUTER_HARDWALL_EXCEEDED",
        "PROVIDER_CALL_CAP_EXHAUSTED",
    }:
        return "resource_stop", None
    if reason == "PROVIDER_TRANSIENT_RETRIES_EXHAUSTED":
        return "provider_failure", None
    if code == 20 or code is None:
        return "infra_failure", "unclassified_infrastructure_stop"
    if code == 0:
        return ("completed" if evaluated else "no_candidate"), None
    return "local_failure", None


def _material_fault(pub, reason):
    path = pub / "material_failure.json"
    if not path.exists():
        return False
    return reason != "GLOBAL_RESEARCH_LIMIT" or read(path) != {"reason_code": reason}


def _public(row, out, traces, costs, issues, reason):
    pub = out / "public_research"
    active = row["arm"] != "A"
    library = row["arm"] == "C"
    checks = {}
    if not active:
        if pub.exists() or any(
            {
                "public_observation",
                "research_handoff",
                "research_material_index",
            }.intersection(t["structured_context"])
            for t in traces
        ):
            issues.append("public_arm_leak")
        costs.update(dict.fromkeys(CHECKPOINT.values(), 0), public_storage_bytes=0)
        return checks
    settings = load_public_research(
        Path(row["argv"][row["argv"].index("--public-research") + 1])
    )
    if (
        not pub.is_dir()
        or read(pub / "configuration.json") != settings.recorded_options()
        or _material_fault(pub, reason)
        or (pub / "continuity").exists() != library
        or (
            library
            and not isinstance(read(pub / "continuity/index.json").get("entries"), list)
        )
    ):
        issues.append("public_persistence_or_options")
    points = [read(p).get("usage", {}) for p in pub.glob("session-*-index.json")]
    for t in traces:
        ctx = t["structured_context"]
        view = ctx["public_observation"]
        phase = view["phase"]
        validate_public_research_projection(ctx, phase=phase)
        run = view["research_run"]
        if (
            view["observation_enabled"] is not True
            or view["materials_enabled"] is not library
            or run["run_intent"] != "formal_target"
            or run["current_question"] != row["question"]
            or run["formal_stage_limit"] is not None
            or any(
                (
                    e["ref"].startswith("continuity/")
                    and (not library or phase != "hypothesis")
                )
                or str(e.get("origin_scope", "")).startswith("import-")
                for e in ctx["research_material_index"]
            )
        ):
            issues.append("invalid_public_context")
        points.append(view["usage"])
    starts = _starts(pub)
    for name, key in CHECKPOINT.items():
        valid = count if name in STARTS.values() else duration
        values = [v[name] for v in points if valid(v.get(name))]
        checks[key] = max(values, default=None)
        if not values or len(values) != len(points):
            issues.append("public_checkpoint_unavailable")
        if name in STARTS.values():
            if starts is None or starts[name] != checks[key]:
                issues.append("public_start_discrepancy")
            costs[key] = checks[key]
        else:
            costs[key] = None  # Final publication can follow the last checkpoint.
    costs["public_storage_bytes"] = size(pub)
    return checks


def account(row, code, elapsed, forced=None):
    out = Path(row["campaign_dir"])
    docs = [read(out / name) for name in ("status.json", "campaign_summary.json")]
    status, summary = docs
    result = summary.get("run_result") or status.get("run_result") or {}
    reason = (
        (result.get("last_execution_outcome") or {}).get("reason_code")
        or result.get("stop_reason")
        or "terminal_record_unavailable"
    )
    paths = sorted((out / "llm_traces").glob("*.json"))
    traces = [read(f) for f in paths]
    errors = sorted(
        {t["error_type"] for t in traces if type(t.get("error_type")) is str}
    )
    promoted = summary.get("champion_version", 1) > 1
    # A rejected candidate still consumed a formal stage.
    disposition, stop = result_type(
        code, reason, errors, promoted or bool(result.get("evaluated_rounds")), forced
    )
    if any(d.get("balance_exhausted") for d in docs):
        stop = "provider_quota_or_balance_exhausted"
    issues = []
    budget = row["budget"]
    cap = budget["physical_calls"]
    ledgers = [d.get("proposal_runtime", {}).get("provider_calls", {}) for d in docs]
    admitted = ledgers[0].get("budget_admitted")
    kinds = Counter(t.get("request_kind") for t in traces)
    if (
        not count(admitted)
        or len(paths) != admitted
        or admitted > cap
        or any(
            d.get("budget_admitted") != admitted
            or d.get("cap") != cap
            or d.get("remaining") != cap - admitted
            or Counter(d.get("by_request_kind", {})) != kinds
            for d in ledgers
        )
    ):
        issues.append("trace_budget_discrepancy")
        admitted = None
    if any(
        t.get("model") != row["environment"]["SCION_MODEL"]
        or (t.get("llm_usage") or {}).get("model", t["model"]) != t["model"]
        or t.get("attempt_index") != 0
        or type(t.get("ok")) is not bool
        for t in traces
    ):
        issues.append("dispatch_or_model_drift")
    rounds = result.get("evaluated_rounds")
    metrics = [
        p
        for p in sorted((out / "metrics").glob("*.json"))
        if not re.fullmatch("v8_failure_[0-9]+[.]json", p.name)
    ]
    stages = Counter(read(p).get("stage") for p in metrics)
    if (
        not result
        or any(d.get("run_result") != result for d in docs)
        or result.get("requested_rounds") != 4
        or not count(rounds)
        or rounds != len(metrics)
        or rounds > 4
        or Counter(result.get("protocol_stage_counts", {})) != stages
    ):
        issues.append("stage_or_terminal_conflict")
    expected_envelope = ResourceEnvelope(
        provider_call_cap=cap,
        outer_hardwall_sec=budget["outer_wall_seconds"],
        stop_on_proxy_unavailable="--stop-on-proxy-unavailable" in row["argv"],
    )
    if read(out / "resource_envelope.json") != expected_envelope.to_primitive():
        issues.append("resource_envelope_drift")
    costs = token_costs([t.get("llm_usage") for t in traces], admitted)
    costs.update(
        physical_calls=admitted,
        formal_evaluated_rounds=rounds,
        outer_wall_seconds=elapsed,
        total_wall_seconds=elapsed,
        formal_wall_seconds=None,
        test_wall_seconds=None,
        storage_bytes=size(out),
    )
    checkpoints = _public(row, out, traces, costs, issues, reason) if result else {}
    for key, limit in {
        "public_storage_bytes": "public_storage_bytes",
        "research_cpu_seconds": "public_cpu_seconds",
        "research_wall_seconds": "public_wall_seconds",
        **{v: f"public_{k}_runs" for k, v in STARTS.items()},
    }.items():
        value = checkpoints.get(key, costs.get(key))
        if value is None or value > budget[limit]:
            issues.append(key + "_missing_or_exceeded")
    if forced != "slot_wall_cap":
        stop = stop or _shared_stop(out)
    stop = stop or next(iter(issues), None)
    record = {
        "run_ref": row["run_ref"],
        "disposition": disposition,
        "terminal_reason": forced or result.get("stop_reason") or reason,
        "terminal_ref": next(
            (
                str(out / name)
                for name in ("campaign_summary.json", "status.json")
                if (out / name).is_file()
            ),
            None,
        ),
        "trace_refs": list(map(str, paths)),
        "evidence_status": "excluded"
        if disposition == "boundary_failure"
        else "usable"
        if traces and result and not issues
        else "missing",
        "costs": costs,
        "missing_costs": {
            k: "Incomplete native counter or nested timing. See checkpoints."
            for k, v in costs.items()
            if v is None
        },
    }
    return (
        record,
        {
            "issues": issues,
            "trace_count": len(paths),
            "trace_budget_matches": admitted == len(paths),
            "terminal_projection_matches": bool(
                result and all(d.get("run_result") == result for d in docs)
            ),
            "recorded_provider_errors": errors,
            "public_usage_checkpoints": checkpoints,
            "metric_refs": list(map(str, metrics)),
            "native_stop_reason": result.get("stop_reason"),
            "last_execution_reason": reason,
            "promoted": promoted,
            "original_status": str(out / "status.json"),
            "original_summary": str(out / "campaign_summary.json"),
            "provider_currency_cost": None,
            "backend_model_revision_verified": False,
        },
        stop,
    )


def _formal_status(status, slot_wall):
    if slot_wall and (
        status.get("status") == "interrupted"
        or (
            status.get("status") == "blocked_infra"
            and status.get("reason") == "FORMAL_EXECUTION_CANCELLED"
        )
    ):
        return "interrupted"
    require(
        status.get("status") in {"completed", "solver_failure"}
        and status.get("started") is True,
        "formal_isolation_failure",
    )
    return status["status"]


def retain(row, watcher, slot_wall=False):
    """Keep live workspaces, including candidates no longer present at settlement."""
    out = Path(row["campaign_dir"])
    watched = watcher.finish()
    require(not watched["issues"], "capture_failed")
    target = Path(row["operator_source_retention_root"])
    target.mkdir(parents=True, exist_ok=False)
    copies = {}
    for name in ("candidate_workspaces", "champions", "workspaces"):
        for folder in sorted((out / name).glob("*")):
            dest = target / name / folder.name
            tree = _tree(folder)
            shutil.copytree(folder, dest, ignore=shutil.ignore_patterns("__pycache__"))
            require(tree == _tree(dest), "source_copy_mismatch")
            copies[str(folder.relative_to(out))] = len(tree)
    source = Path(row["initial_tree_ref"])
    require(
        _tree(source) == _tree(out / "champions/champion_v1"), "initial_source_drift"
    )
    require(
        read(out / "research_input.json")
        == {"current_question": row["question"], "observations": []},
        "question_drift",
    )
    require(
        read(out / "code_research_limits.json")
        == read(Path(row["cwd"]).parent / "inputs/limits.json"),
        "limit_drift",
    )
    inputs = Path(row["problem_dir"]) / "formal-data"
    outcomes = Counter()
    for name, raw in watcher.requests.items():
        call = out / "formal_execution" / name
        request = json.loads(raw)
        solver = Path(request["workspace"])
        case = Path(request["instance"])
        require(
            case.resolve() == case
            and any(case.is_relative_to(f) for f in (source, inputs, solver)),
            "unplanned_case",
        )
        actual = solver if solver.exists() else watcher.target / solver.name
        original = (
            actual / case.relative_to(solver) if case.is_relative_to(solver) else case
        )
        if case.is_relative_to(solver) and not original.exists():
            original = source / case.relative_to(solver)
        require(
            (call / ("case" + case.suffix.lower())).read_bytes()
            == original.read_bytes(),
            "formal_input_mismatch",
        )
        files = json.loads((call / "files.json").read_bytes())
        require(
            files
            and all(
                (actual / f).is_file() and (actual / f).resolve().is_relative_to(actual)
                for f in files
            ),
            "missing_formal_source",
        )
        status = read(call / "result.json")
        outcomes[_formal_status(status, slot_wall)] += 1
    if any(
        p
        for p in (out / "metrics").glob("*.json")
        if not p.name.startswith("v8_failure_")
    ):
        require(outcomes, "missing_formal_executions")
    return {"observed": watched, "copies": copies, "formal_checks": dict(outcomes)}
