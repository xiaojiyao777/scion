"""Audit P7's frozen assignment and fixed-funnel artifacts without running them.

Usage: python scion/tools/p7_confirmation_audit.py SHEET --evidence-root ROOT
The sheet contains research_rows, comparison_plans, confirmation_outputs and
max_confirmations. Paths may be absolute within a declared evidence root or
relative to the first root. Both exposure_record_ref and planned_exposure_record_ref
point to JSON lists of case_ref, origin, exposure_kind and evidence_ref entries.
Case and evidence references use the same path rules. A clear comparison of
recorded cases still needs a review of catalog completeness and visibility. The claim_status
field describes the original Protocol evidence. An interrupted output may cite
orphaned native metrics in observed_metrics_refs. The optional campaign_allocations
list binds campaign_ref to a campaign_dir_ref from the frozen operator allocation.
A comparison may cite comparator_origin_ref, a JSON object with comparator_kind
and source_tree_ref.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

SCION_ROOT = Path(__file__).resolve().parents[1]
if str(SCION_ROOT) not in sys.path:
    sys.path.insert(0, str(SCION_ROOT))

from run_fixed_candidate_funnel import sources_equal
from scion.config.protocol_config import ProtocolConfig
from scion.config.split_manifest import SplitManifest
from scion.core.decision import _PROTOCOL_ACTIONS
from scion.core.models import Decision, PairwiseCaseFeedback
from scion.core.public_refs import public_case_ref
from scion.protocol.experiment.feedback import _aggregate_pairs_to_case_level
from scion.protocol.experiment.selection import resolve_case_path_details
from scion.protocol.stats import compute_eval_stats

STAGES = {
    "canary": "canary",
    "expanded_screening": "screening",
    "validation": "validation",
    "frozen": "frozen",
    "retained": "frozen",
}
FIXED_FUNNEL_DECISIONS = {
    "expanded_screening": "queue_validate",
    "validation": "queue_frozen",
    "frozen": "promote",
}
SEMANTIC_TERMINALS = {
    "NOT_CONFIRMED": "retained_not_executed",
    "PROMOTED_NOT_RETAINED": "retained_protocol_not_confirmed",
    "PROMOTED_RETAINED": "retained_protocol_pass",
    "INCOMPLETE_COMPARATOR_EVIDENCE": "incomplete_comparator",
}
NOT_LAUNCHED = {"not_run", "driver_unsupported", "population_insufficient", "boundary_invalid"}
COUNT_FIELDS = ("attempted_pairs", "valid_pairs", "failed_pairs")
EFFECT_FIELDS = ("n_cases", "wins", "losses", "ties", "win_rate", "median_delta", "ci_low", "ci_high")
COST_FIELDS = ("solver_subprocesses", "nominal_subject_seconds", "guarded_subject_seconds")
EXPOSURE_KINDS = {"available", "executed", "disclosed", "unknown"}
HOLDOUT_STAGES = {"frozen", "retained"}
PROMOTION_TRANSITIONS = {
    "expand_screening": ("screening", "screening"),
    "queue_validate": ("screening", "validation"),
    "expand_validation": ("validation", "validation"),
    "queue_frozen": ("validation", "frozen"),
    "promote": ("frozen", None),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(value, name, minimum=0):
    require(type(value) is int and value >= minimum, f"invalid {name}")
    return value


def index(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        require(isinstance(value, str) and bool(value.strip()), f"missing {key}")
        require(value not in result, f"duplicate {key}: {value}")
        result[value] = row
    return result


def bounded_path(ref, roots):
    path = Path(ref)
    if not path.is_absolute():
        path = roots[0] / path
    resolved = path.resolve()
    require(path == resolved and any(resolved.is_relative_to(root) for root in roots),
            f"artifact path is outside the declared roots or not canonical: {ref}")
    return resolved


def read_object(ref, roots):
    with bounded_path(ref, roots).open(encoding="utf-8") as stream:
        return json.load(stream)


def read_available(ref, roots):
    if ref is None:
        return None
    try:
        return read_object(ref, roots)
    except FileNotFoundError:
        return None


def reachability(available, needed):
    if available is None or needed is None:
        return "unknown"
    return "reachable" if count(available, "stage budget") >= count(needed, "minimum stages", 1) else "unreachable"


def source_byte_check(expected, actual, roots):
    if not expected or not actual:
        return "unavailable"
    left, right = (bounded_path(ref, roots) for ref in (expected, actual))
    if not left.exists() or not right.exists():
        return "unavailable"
    return "matches" if sources_equal(left, right) else "differs"


def has_promotion_refs(row):
    return all(row.get(key) for key in ("promotion_step_ref", "verification_ref", "protocol_refs"))


def check_tree(expected, actual, roots, label):
    state = source_byte_check(expected, actual, roots)
    if state == "unavailable":
        raise FileNotFoundError(f"{label} source tree unavailable")
    require(state == "matches", f"{label} source bytes differ")


def native_terminal(row, campaign, roots):
    if campaign is None:
        raise FileNotFoundError("frozen campaign allocation path unavailable")
    if not row.get("terminal_ref"):
        raise FileNotFoundError("native campaign terminal reference unavailable")
    terminal = bounded_path(row["terminal_ref"], roots)
    require(terminal.parent == campaign and terminal.name in {"status.json", "campaign_summary.json"},
            "terminal reference differs from the frozen campaign allocation")
    summary = read_object("campaign_summary.json", (campaign,))
    status = read_available("status.json", (campaign,))
    if status is None:
        if terminal.name == "status.json":
            raise FileNotFoundError("referenced native status file unavailable")
        status = summary
    for name in ("campaign_id", "champion_version", "champion_source_tree", "run_result"):
        require(status[name] == summary[name], f"campaign terminal and summary disagree on {name}")
    run = status["run_result"]
    require(run["status"] in {"completed", "stopped"}, "campaign has no original terminal disposition")
    if row["terminal_class"] in {"completed", "interrupted"}:
        expected = {"completed": "completed", "interrupted": "stopped"}[row["terminal_class"]]
        require(run["status"] == expected, "handoff terminal class differs from native terminal")
    for handoff, native in (("formal_stage_limit", "formal_stage_limit"), ("completed_stages", "evaluated_rounds")):
        if row.get(handoff) is not None and run.get(native) is not None:
            require(row[handoff] == run[native], f"handoff {handoff} differs from native terminal")
    champion_version = count(status["champion_version"], "terminal champion version", 1)
    champion = bounded_path(status["champion_source_tree"], (campaign,))
    require(champion == campaign / "champions" / f"champion_v{champion_version}",
            "native terminal source does not name its champion version")
    initial = campaign / "champions/champion_v1"
    check_tree(initial, row.get("initial_tree_ref"), roots, "original initial")
    if row.get("frozen_initial_tree_ref") is not None:
        check_tree(row["frozen_initial_tree_ref"], initial, roots, "frozen initial and original initial")
    check_tree(champion, row.get("terminal_champion_tree_ref"), roots, "original champion")
    return summary["steps"], champion_version, champion


def summary_step(ref, steps, campaign, roots):
    require(isinstance(ref, str), "step reference must be text")
    path, _, fragment = ref.partition("#")
    require(bounded_path(path, roots) == campaign / "campaign_summary.json",
            "step reference points to a different campaign summary")
    prefix = "/steps/"
    position = fragment.removeprefix(prefix)
    require(fragment.startswith(prefix) and position.isascii() and position.isdecimal(),
            "step reference must select /steps/<index>")
    index = int(position)
    require(index < len(steps), "step reference is outside the campaign summary")
    return index


def original_candidate_workspace(ref, campaign):
    workspace = bounded_path(ref, (campaign,))
    require(workspace.parent == campaign / "candidate_workspaces" and workspace.name.startswith("candidate-"),
            "Protocol candidate path is not an original candidate workspace")
    return workspace


def resolved_workspace(side):
    source = side.get("source")
    absolute_workspace_case = source == "absolute" and side.get("status") == "resolved_workspace"
    if side.get("safe") is not True or (source != "workspace" and not absolute_workspace_case):
        return None
    root = side.get("matched_root")
    require(isinstance(root, str) and bool(root), "workspace case resolution lacks its original workspace path")
    if absolute_workspace_case:
        case = side.get("resolved")
        require(isinstance(case, str) and Path(case).is_absolute(),
                "absolute workspace case resolution lacks its resolved path")
        bounded_path(case, (Path(root),))
    return root


def native_stage(step, stage, campaign):
    outcome = step["execution_outcome"]
    require(outcome["outcome"] == "evaluated" and outcome["provenance"]["stage"] == stage,
            "original promotion stage was not evaluated")
    protocol = step["protocol_result"]
    ref = bounded_path(protocol["raw_metrics_ref"], (campaign,))
    raw = read_object(ref, (campaign,))
    require(raw["stage"] == stage == protocol["stage"], "original promotion stage differs from raw metrics")
    require([public_case_ref(case, base_dir=campaign) for case in raw["case_ids"]] == protocol["case_ids"],
            "original promotion case grid differs from raw metrics")
    for field in ("seed_set", "gate_outcome", "reason_codes", "total_pairs", *COUNT_FIELDS):
        require(raw[field] == protocol[field], f"original promotion {field} differs from raw metrics")
    label = "expanded_screening" if stage == "screening" else stage
    grid = {"stage": label, "cases": raw["case_ids"], "seeds": raw["seed_set"]}
    require(stage_audit(grid, ref, raw)["disposition"] == "recorded", "original promotion stage is incomplete")
    if step["decision"] not in {"expand_screening", "expand_validation"}:
        require(raw["gate_outcome"] == "pass", "original promotion stage did not pass Protocol")
    baseline_workspace = campaign / "champions" / f"champion_v{step['base_champion_version']}"
    workspaces = set()
    has_workdirs = "solver_workdirs" in raw
    if has_workdirs:
        workdirs = raw["solver_workdirs"]
        require(isinstance(workdirs, dict) and set(workdirs) == {"candidate", "champion"}
                and all(isinstance(ref, str) and Path(ref).is_absolute() for ref in workdirs.values()),
                "invalid original Protocol solver workdir references")
        require(bounded_path(workdirs["champion"], (campaign,)) == baseline_workspace,
                "Protocol solver baseline workspace differs from the original champion version")
        workspaces.add(original_candidate_workspace(workdirs["candidate"], campaign))

    resolutions = raw.get("case_path_resolution", {}).get("cases", {})
    for case in raw["case_ids"]:
        resolution = resolutions.get(case, {})
        baseline_ref = resolved_workspace(resolution.get("champion", {}))
        if baseline_ref is not None:
            require(bounded_path(baseline_ref, (campaign,)) == baseline_workspace,
                    "Protocol baseline workspace differs from the original champion version")
        candidate_ref = resolved_workspace(resolution.get("candidate", {}))
        if candidate_ref is not None:
            workspaces.add(original_candidate_workspace(candidate_ref, campaign))
    require(not has_workdirs or len(workspaces) == 1,
            "Protocol solver candidate workspace differs from case resolution")
    return ref, workspaces, has_workdirs


def evaluated_source(workspaces, campaign, branch):
    if not workspaces:
        raise FileNotFoundError("original Protocol metrics do not identify the evaluated source workspace")
    require(len(workspaces) == 1, "original promotion stages resolve to different candidate workspaces")
    workspace, = workspaces
    if workspace.is_dir():
        return workspace
    retained = []
    for index_path in (campaign / "public_research/retained_sources").glob("*/source.json"):
        source = read_object(index_path, (campaign,))
        if (source.get("kind") == "accepted_head" and source.get("branch") == branch
                and source.get("original_path") == str(workspace)):
            retained.append(index_path.parent / "tree")
    if not retained:
        raise FileNotFoundError("evaluated source workspace and its retained copy unavailable")
    require(len(retained) == 1, "multiple retained copies claim the evaluated source workspace")
    return retained[0]


def check_promotion(row, campaign, steps, version, champion, roots):
    promotion_index = summary_step(row["promotion_step_ref"], steps, campaign, roots)
    verification_index = summary_step(row["verification_ref"], steps, campaign, roots)
    promotes = [index for index, step in enumerate(steps) if step["decision"] == "promote"]
    require(bool(promotes) and promotion_index == promotes[-1] and verification_index <= promotion_index,
            "promotion reference is not the last original promotion")
    promotion = steps[promotion_index]
    require(version > 1 and promotion["base_champion_version"] == version - 1,
            "original promotion does not explain terminal champion version")
    root = steps[verification_index]
    require(root["contract_passed"] is True and root["verification_passed"] is True
            and root["canary_result"]["passed"] is True, "original candidate lacks Contract, Verification or canary")
    branch = promotion["branch_id"]
    require(bool(branch) and root["branch_id"] == branch, "Verification and promotion refer to different branches")
    chain = [step for step in steps[verification_index:promotion_index + 1] if step["branch_id"] == branch]
    rounds = [count(step["round"], "original round", 1) for step in chain]
    require(rounds == sorted(set(rounds)), "original candidate stages are not chronological")
    initial_version = version - 1
    require(all(count(step["base_champion_version"], "original baseline version", 1) == initial_version for step in chain),
            "original promotion steps use different baseline champion versions")
    head_prefix = f"branch:{branch}:accepted-head:"
    original_base = root["base_source_ref"]
    head_number = 0
    if original_base != f"champion:v{initial_version}":
        require(isinstance(original_base, str) and original_base.startswith(head_prefix),
                "Verification does not name the original champion or a branch accepted head")
        position = original_base.removeprefix(head_prefix)
        require(position.isascii() and position.isdecimal(), "invalid original Verification accepted head")
        head_number = int(position)
    accepted_head = f"{head_prefix}{head_number + 1}"
    require(len(chain) > 1, "original confirmation stages lack a verified accepted head")
    expected_stage, raw_refs, workspaces, workdir_records = "screening", [], set(), set()
    for step in chain[1:]:
        require(step.get("base_source_ref") == accepted_head
                and step.get("contract_passed") is None and step.get("verification_passed") is None,
                "original confirmation stages do not reuse the verified accepted head")
    for step in chain:
        stage, next_stage = PROMOTION_TRANSITIONS[step["decision"]]
        require(stage == expected_stage, "original promotion Decision sequence is inconsistent")
        ref, stage_workspaces, has_workdirs = native_stage(step, stage, campaign)
        raw_refs.append(ref)
        workspaces.update(stage_workspaces)
        workdir_records.add(has_workdirs)
        expected_stage = next_stage
    if len(workdir_records) > 1:
        raise FileNotFoundError("original Protocol solver workdir references are missing from part of the promotion chain")
    supplied = [bounded_path(ref, roots) for ref in row["protocol_refs"]]
    require(len(set(raw_refs)) == len(raw_refs) and len(set(supplied)) == len(supplied)
            and raw_refs[-1] in supplied and set(supplied) <= set(raw_refs),
            "Protocol references do not match the original promotion chain")
    check_tree(champion, evaluated_source(workspaces, campaign, branch), roots, "evaluated candidate and champion")


def nomination(row, campaign, roots):
    terminal = row["terminal_class"]
    initial = row.get("initial_tree_ref")
    champion = row.get("terminal_champion_tree_ref")
    source_bytes = source_byte_check(initial, champion, roots)
    has_refs = any(row.get(key) for key in ("promotion_step_ref", "verification_ref", "protocol_refs"))
    evidence = {"status": "not_applicable", "issues": []}
    if terminal == "not_run":
        require(not has_refs, "unstarted campaign cannot have a nomination")
        status = "not_run"
    else:
        status = "nomination_incomplete"
        try:
            steps, version, native_champion = native_terminal(row, campaign, roots)
            if terminal == "completed" and source_bytes == "matches" and not has_refs:
                require(version == 1 and all(step["decision"] != "promote" for step in steps),
                        "native terminal records a promotion despite the unchanged handoff")
                status = "no_candidate"
            else:
                if not has_promotion_refs(row):
                    raise FileNotFoundError("promotion, Verification or Protocol references unavailable")
                require(source_bytes == "differs", "nominated tree does not differ from the original initial tree")
                check_promotion(row, campaign, steps, version, native_champion, roots)
                status = "nominated"
            evidence["status"] = "checked"
        except (FileNotFoundError, ValueError, KeyError, TypeError) as error:
            evidence = {"status": "unavailable" if isinstance(error, FileNotFoundError) else "conflict",
                        "issues": [str(error)]}
    promoted = status == "nominated"

    cap = row.get("formal_stage_limit")
    completed = row.get("completed_stages")
    if cap is not None and completed is not None:
        require(count(completed, "completed stages") <= count(cap, "formal stage limit"),
                "completed stages exceed the allocation")
    minimum = row.get("min_stages_from_start")
    planned = reachability(cap, minimum)
    paths = []
    for path in row.get("formal_candidate_paths", []):
        available = path.get("remaining_stages")
        if cap is not None and available is not None:
            require(count(available, "remaining stages") <= cap,
                    "remaining candidate stages exceed the allocation")
        paths.append({**path, "reachability": reachability(available, path.get("min_stages"))})
    return {
        "campaign_ref": row["campaign_ref"],
        "nomination_status": status,
        "candidate_source": champion if promoted else None,
        "initial_champion_bytes": source_bytes,
        "nomination_evidence": evidence,
        "promotion_opportunity": {
            "formal_stage_limit": cap,
            "min_stages_from_start": minimum,
            "completed_stages": completed,
            "planned_reachability": "planned_" + planned if planned != "unknown" else planned,
            "formal_candidate_paths": paths,
            "furthest_stage": row.get("furthest_stage"),
            "promoted": promoted,
        },
    }


def planned_budget(plan):
    grids = index(plan["stages"], "stage")
    require(tuple(grids) == tuple(STAGES), "fixed funnel stage sequence differs from the plan")
    pairs = nominal = 0
    guard = count(plan["timeout_guard_sec"], "timeout guard", 1)
    for grid in grids.values():
        cases, seeds, time_limits = (grid[name] for name in ("cases", "seeds", "time_limit_sec"))
        require(bool(cases) and len({Path(case).name for case in cases}) == len(cases),
                "empty or ambiguous case grid")
        require(bool(seeds) and len(set(seeds)) == len(seeds) and all(type(seed) is int for seed in seeds),
                "empty or duplicate seed grid")
        require(set(cases) == set(time_limits), "every planned case must have a time limit")
        pairs += len(cases) * len(seeds)
        nominal += sum(count(time_limits[case], "solve time limit", 1) for case in cases) * len(seeds)
    budget = dict(zip(COST_FIELDS, (2 * pairs, 2 * nominal, 2 * (nominal + pairs * guard))))
    require(count(plan["outer_hardwall_sec"], "outer hardwall", 1) > budget["guarded_subject_seconds"],
            "outer hardwall must exceed guarded subject seconds")
    return grids, budget


def comparator_origin(plan, roots):
    ref = plan.get("comparator_origin_ref")
    original = read_available(ref, roots)
    if original is None:
        return {"status": "unavailable", "origin_ref": ref, "issues": ["comparator_origin_unavailable"]}
    issues = []
    kind_differs = original["comparator_kind"] != plan["comparator_kind"]
    if kind_differs:
        issues.append("comparator_kind_differs_from_origin")
    source_bytes = source_byte_check(original["source_tree_ref"], plan["comparator_source"], roots)
    if source_bytes != "matches":
        issues.append(f"comparator_origin_bytes_{source_bytes}")
    status = "conflict" if kind_differs or source_bytes == "differs" else source_bytes
    return {"status": status, "origin_ref": ref, "issues": issues}


def stage_row(grid, state):
    return {"stage": grid["stage"], "planned_pairs": len(grid["cases"]) * len(grid["seeds"]),
            "disposition": state, **dict.fromkeys(COUNT_FIELDS, 0 if state == "not_executed" else None)}


def stage_audit(grid, ref, raw, summary=None):
    name = grid["stage"]
    require(raw["stage"] == STAGES[name], f"mismatched {name} stage")
    for key, field in (("case_ids", "cases"), ("seed_set", "seeds")):
        require(raw[key] == grid[field], f"{name} {key} differs from frozen plan")
        require(bool(raw[key]) and len(set(raw[key])) == len(raw[key]), f"{name} has an empty or duplicate {key}")
    require(len({Path(case).name for case in raw["case_ids"]}) == len(raw["case_ids"]),
            f"{name} records different cases with the same basename")
    expected = {(case, seed) for case in grid["cases"] for seed in grid["seeds"]}
    actual = [(pair["case"], pair["seed"]) for pair in raw["pairs"]]
    require(set(actual) <= expected and len(actual) == len(set(actual)),
            f"{name} has duplicate or unexpected pairs")
    counters = {field: count(raw[field], field) for field in COUNT_FIELDS}
    attempted, valid, failed = counters.values()
    require(raw["total_pairs"] == len(expected) and attempted == len(actual) == valid + failed,
            f"{name} raw pair grid or counters are inconsistent")
    failure_rows = {(entry["case"], entry["seed"]): entry for entry in raw["failures"]}
    pair_failures = {}
    for cell, pair in zip(actual, raw["pairs"], strict=True):
        if pair.get("failure") is not None:
            pair_failures[cell] = pair["failure"]
        else:
            require(pair["comparison"] in {"win", "loss", "tie"},
                    f"{name} invalid pair without a failure record: {cell}")
    require(len(raw["failures"]) == failed and len(failure_rows) == failed and pair_failures == failure_rows,
            f"{name} recorded pair failures and failure counts differ")
    complete = raw["complete"] is True
    if complete:
        require(attempted == len(expected), f"{name} reports complete without all planned pairs")
    if summary is not None:
        protocol = summary["protocol"]
        for key in ("stage", "case_ids", "seed_set", "gate_outcome", "reason_codes"):
            require(raw[key] == protocol[key], f"{name} {key} differs from original terminal")
        require(all(protocol["stats"][key] == value for key, value in counters.items()),
                f"{name} raw and terminal counts differ")
    return {
        **stage_row(grid, "recorded" if complete else "partial"),
        **counters, "raw_metrics_ref": str(ref), "gate_outcome": raw["gate_outcome"],
        "reason_codes": raw["reason_codes"], "case_level_results": raw["case_level_results"],
        "runtime_stats": raw.get("runtime_stats"), "failures": raw["failures"],
        "decision": summary["decision"] if summary else None,
        "decision_reason_codes": summary.get("decision_reason_codes", []) if summary else [],
        "case_effect": summary["protocol"]["stats"] if summary else None,
        "pair_outcomes": dict(Counter(pair["comparison"] for pair in raw["pairs"])),
    }


def case_effect_audit(raw, original, config):
    if config is None or "case_aggregation" not in raw or original is None:
        return {"status": "unavailable", "issues": ["frozen_protocol_or_case_effect_unavailable"]}
    if raw["complete"] is not True or raw["failed_pairs"]:
        return {"status": "unavailable", "issues": ["incomplete_or_failed_pairs"]}
    aggregation = raw["case_aggregation"]
    effect_metric = config.effect_metric or None
    if raw.get("objective_semantics") == "declared_objectives_weighted_sum":
        effect_metric = "weighted_sum"
    if (aggregation["method"] != config.case_aggregation
            or aggregation["equivalence_band"] != config.case_equivalence_band
            or (raw.get("effect_metric") or "") != config.effect_metric
            or (aggregation["effect_metric"] or None) != effect_metric):
        return {"status": "conflict", "issues": ["raw_case_aggregation_differs_from_frozen_protocol"]}
    feedback = []
    for pair in raw["pairs"]:
        metrics = tuple(SimpleNamespace(name=name, signed_delta=value)
                        for name, value in pair.get("metric_deltas", {}).items())
        feedback.append(PairwiseCaseFeedback(case_id=Path(pair["case"]).name, seed=pair["seed"],
                                            comparison=pair["comparison"], delta=pair["delta"],
                                            objective_comparison=SimpleNamespace(metrics=metrics)))
    try:
        case_rows = _aggregate_pairs_to_case_level(
            feedback, aggregation=aggregation["method"], effect_metric=aggregation["effect_metric"] or "",
            equivalence_band=aggregation["equivalence_band"])
        n_boot = 1000 if raw["stage"] == "screening" else config.gates.validation.bootstrap_n
        stats = compute_eval_stats(
            [row.comparison for row in case_rows], [row.delta for row in case_rows], n_boot=n_boot,
            metric_deltas=[row.metric_deltas for row in case_rows],
            metric_order=[effect_metric] if effect_metric else None, effect_metric=effect_metric)
        raw_cases = index(raw["case_level_results"], "case_id")
    except (ValueError, KeyError, TypeError) as error:
        return {"status": "conflict", "issues": [str(error)]}
    fields = {name: getattr(stats, name) for name in EFFECT_FIELDS}
    issues = []
    if {row.case_id: asdict(row) for row in case_rows} != raw_cases:
        issues.append("raw_case_rows_differ_from_paired_cells")
    if any(value != original.get(name) for name, value in fields.items()):
        issues.append("native_effect_or_interval_differs_from_paired_cells")
    return {"status": "conflict" if issues else "checked", "issues": issues, "recomputed": fields}


def audit_input(plan, input_record, budget, output, roots):
    require(input_record["provider_calls"] == 0, "fixed funnel cannot contain provider calls")
    stock_export = plan.get("allow_stock_registry_export", False)
    require(type(stock_export) is bool and input_record.get("allow_stock_registry_export", False) is stock_export,
            "driver stock registry export handling differs from the plan")
    declared = input_record["declared_source_paths"]
    sources = {}
    for actual, planned, side in (("baseline_source", "comparator_source", "baseline"),
                                  ("candidate_source", "candidate_source", "candidate")):
        require(bounded_path(declared[side], roots) == bounded_path(plan[planned], roots),
                f"{side} source differs from the plan")
        require(bounded_path(input_record[actual], (output,)) == output / "input_snapshots" / side,
                f"{side} does not use its private full snapshot")
        sources[side] = source_byte_check(plan[planned], input_record[actual], roots)
    for field in ("protocol", "problem_spec", "split", "seeds", "retained_split", "retained_seeds"):
        require(bounded_path(input_record[field], roots) == bounded_path(plan[field], roots),
                f"driver {field} differs from the plan")
    resources = input_record["resources"]
    declared_budget = {
        "max_solver_subprocesses": budget["solver_subprocesses"],
        "nominal_subject_seconds": budget["nominal_subject_seconds"],
        "guarded_subject_seconds": budget["guarded_subject_seconds"],
        "timeout_guard_sec": plan["timeout_guard_sec"],
        "outer_hardwall_sec": plan["outer_hardwall_sec"],
    }
    for field, expected in declared_budget.items():
        require(resources[field] == expected, f"driver {field} differs from the plan")
    return sources


def canary_audit(grid, canary):
    details = canary["details"]
    row = stage_row(grid, "recorded")
    require(details["case_ids"] == grid["cases"] and details["seed_set"] == grid["seeds"],
            "canary grid differs from plan")
    attempted = count(details["attempted_pairs"], "canary attempted pairs", 1)
    require(details["total_pairs"] == row["planned_pairs"] >= attempted, "invalid canary count")
    if canary["passed"]:
        require(details["complete_pairs_required"] is True and attempted == row["planned_pairs"],
                "passing canary lacks complete pairs")
        require(details.get("pair_failure_scope") is None
                and not any(details.get(f"{side}_failed_pairs", 0)
                            for side in ("candidate", "champion", "shared", "bilateral")),
                "passing canary records a pair failure")
        row.update(valid_pairs=attempted, failed_pairs=0)
    return {**row, "attempted_pairs": attempted, "original_canary": canary}


def check_completed_funnel(original, stage_rows):
    canary = stage_rows[0]["original_canary"]
    evaluated = [row for row in stage_rows[1:] if row["disposition"] == "recorded"]
    require(canary["passed"] is bool(evaluated), "completed funnel contradicts its canary outcome")
    for row in evaluated:
        stage = row["stage"]
        if stage in FIXED_FUNNEL_DECISIONS:
            if row["decision"] is not None:
                gate = row["gate_outcome"]
                action = _PROTOCOL_ACTIONS[STAGES[stage]].get("fail" if gate is None else gate)
                if any(failure["side"] == "candidate" for failure in row["failures"]):
                    action = Decision.ABANDON
                require(action is not None and row["decision"] == action.value,
                        f"{stage} Decision differs from the native stage outcome")
            advances = (row["gate_outcome"] == "pass" and row["failed_pairs"] == 0
                        and row["decision"] == FIXED_FUNNEL_DECISIONS[stage])
            require(advances == (stage != original["stop_stage"]),
                    f"completed funnel contradicts the {stage} gate or Decision")

    last = evaluated[-1] if evaluated else None
    if last is None:
        comparator_failed = canary["details"].get("pair_failure_scope") in {"champion", "shared", "bilateral"}
    else:
        comparator_failed = any(failure["side"] in {"champion", "both"} for failure in last["failures"])
        if last["stage"] in FIXED_FUNNEL_DECISIONS:
            require((last["decision"] is None) == comparator_failed,
                    "stopping Decision contradicts the comparator evidence")
    require(comparator_failed == (original["terminal_type"] == "INCOMPLETE_COMPARATOR_EVIDENCE")
            and comparator_failed == (original["status"] == "completed_incomplete"),
            "completed funnel terminal contradicts the comparator evidence")


def read_exposures(research, roots):
    by_path, by_bytes, gaps = {}, {}, []
    for campaign, row in research.items():
        actual = row.get("exposure_record_ref")
        has_planned_record = "planned_exposure_record_ref" in row
        if actual is not None or row.get("terminal_class") != "not_run" or not has_planned_record:
            entries = read_available(actual, roots)
            if entries is None:
                gaps.append({"campaign_ref": campaign, "issue": "exposure_record_unavailable"})
            else:
                require(isinstance(entries, list), f"exposure record must be a list: {actual}")
                for entry in entries:
                    _record_exposure(entry, {"campaign_ref": campaign}, roots, by_path, by_bytes, gaps)
        if not has_planned_record:
            continue
        planned = row["planned_exposure_record_ref"]
        detail = {"campaign_ref": campaign, "planned_exposure_record_ref": planned}
        try:
            entries = read_available(planned, roots)
            require(entries is None or isinstance(entries, list), "planned exposure record must be a list")
        except (OSError, TypeError, ValueError):
            gaps.append({**detail, "issue": "planned_exposure_record_invalid"})
            continue
        if entries is None:
            gaps.append({**detail, "issue": "planned_exposure_record_unavailable"})
            continue
        for entry_index, entry in enumerate(entries):
            try:
                _record_exposure(entry, detail, roots, by_path, by_bytes, gaps)
            except (KeyError, OSError, TypeError, ValueError):
                gaps.append({**detail, "entry": entry_index, "issue": "planned_exposure_entry_invalid"})
    return by_path, by_bytes, gaps


def _record_exposure(entry, record, roots, by_path, by_bytes, gaps):
    require(isinstance(entry, dict), "exposure entry must be an object")
    detail = {**record, **{name: entry[name] for name in (
        "case_ref", "origin", "exposure_kind", "evidence_ref")}}
    kind = detail["exposure_kind"]
    require(kind in EXPOSURE_KINDS, f"invalid exposure kind: {kind}")
    if kind == "unknown":
        gaps.append({**detail, "issue": "unknown_case_exposure"})
        return
    case = bounded_path(detail["case_ref"], roots)
    by_path.setdefault(case, detail)
    if case.is_file():
        by_bytes.setdefault(case.read_bytes(), detail)
    else:
        gaps.append({**detail, "issue": "exposed_case_unavailable"})
    evidence = detail["evidence_ref"]
    if not evidence or not bounded_path(evidence, roots).exists():
        gaps.append({**detail, "issue": "exposure_evidence_unavailable"})
    if not detail["origin"]:
        gaps.append({**detail, "issue": "exposure_origin_unavailable"})


def population_audit(plan, grids, exposures, roots):
    by_path, by_bytes, exposure_gaps = exposures
    gaps = list(exposure_gaps)
    conflicts = []
    manifest_paths = {name: bounded_path(plan[name], roots) for name in ("split", "retained_split")}
    manifests = {}
    for name, path in manifest_paths.items():
        if path.is_file():
            manifest = SplitManifest.from_yaml(path)
            for data_root in manifest.safe_data_roots:
                bounded_path(data_root, roots)
            manifests[name] = manifest
        else:
            gaps.append({"issue": "population_manifest_unavailable", "path": str(path)})

    cases_checked = 0
    prior_cases = {}
    workspaces = {name: bounded_path(plan[name], roots) for name in ("comparator_source", "candidate_source")}
    for stage, grid in grids.items():
        manifest = manifests.get("retained_split" if stage == "retained" else "split")
        if manifest is None:
            continue
        declared = getattr(manifest, STAGES[stage])
        if set(grid["cases"]) != set(declared) or len(grid["cases"]) != len(declared):
            conflicts.append({"issue": "stage_population_differs", "stage": stage})
        for case in grid["cases"]:
            detail = {"stage": stage, "case": case}
            paths = []
            for ref, workspace in workspaces.items():
                resolved = resolve_case_path_details(case, workspace=str(workspace),
                                                     safe_data_roots=manifest.safe_data_roots)
                if not resolved.safe or not Path(resolved.resolved).is_file():
                    gaps.append({**detail, "issue": "planned_case_unavailable", "subject": ref})
                    continue
                path = bounded_path(resolved.resolved, roots)
                paths.append(path)
                if stage in HOLDOUT_STAGES and path.is_relative_to(workspace):
                    conflicts.append({**detail, "issue": "holdout_in_subject_workspace", "subject": ref})
            contents = {path: path.read_bytes() for path in paths}
            if len(paths) == 2:
                if contents[paths[0]] == contents[paths[1]]:
                    cases_checked += 1
                else:
                    conflicts.append({**detail, "issue": "subject_case_bytes_differ"})
            for path, content in contents.items():
                if stage in HOLDOUT_STAGES:
                    exposure = by_path.get(path) or by_bytes.get(content)
                    if exposure is not None:
                        conflicts.append({**detail, "issue": "holdout_exposed", "exposure": exposure})
                    if content in prior_cases and prior_cases[content] != detail:
                        conflicts.append({**detail, "issue": "holdout_reuses_funnel_case",
                                          "other": prior_cases[content]})
                prior_cases.setdefault(content, detail)

    independence_ref = plan.get("independence_evidence_ref")
    if not independence_ref or not bounded_path(independence_ref, roots).exists():
        gaps.append({"issue": "independence_evidence_unavailable"})
    return {"status": "conflict" if conflicts else "unverified" if gaps else "recorded_cases_disjoint",
            "cases_checked": cases_checked, "conflicts": conflicts, "evidence_gaps": gaps}


def read_confirmation(plan, record, grids, budget, roots):
    disposition = record["launch_disposition"]
    result = {"comparison_ref": plan["comparison_ref"], "comparator_kind": plan["comparator_kind"],
              "run_status": disposition, "claim_status": "no_confirmation_evidence",
              "reason_codes": record.get("reason_codes", []), "input_ref": record.get("input_ref"),
              "terminal_ref": record.get("terminal_ref"), "planned_budget": budget,
              "independence_evidence_ref": plan.get("independence_evidence_ref"), "evidence_issues": [],
              "source_bytes": {"baseline": "unavailable", "candidate": "unavailable"}}
    if disposition in NOT_LAUNCHED:
        require(not result["input_ref"] and not result["terminal_ref"] and bool(result["reason_codes"]),
                "unstarted comparison needs a reason and no execution artifacts")
        return {**result, "stages": [stage_row(grid, "not_executed") for grid in grids.values()],
                "cost": dict.fromkeys(COST_FIELDS, 0)}
    require(disposition == "executed", f"unknown confirmation disposition: {disposition}")
    output = bounded_path(plan["output_root"], roots)
    terminal = read_available(result["terminal_ref"], (output,))
    input_record = read_available(result["input_ref"], (output,))
    if terminal is None:
        result["evidence_issues"].append("terminal_unavailable")
    if input_record is None:
        result["evidence_issues"].append("input_unavailable")
    if input_record is not None:
        result["source_bytes"] = audit_input(plan, input_record, budget, output, roots)
    cost = dict.fromkeys(COST_FIELDS)
    result.update(run_status="artifact_incomplete" if not terminal else terminal["status"], cost=cost)
    original = terminal or {}
    if original.get("promotion") and input_record is not None:
        promoted = bounded_path(original["promotion"]["source"], (output,))
        require(promoted == output / "promoted_candidate", "retained source is outside the private promoted tree")
        result["source_bytes"]["promoted"] = source_byte_check(input_record["candidate_source"], promoted, roots)
    result["terminal_type"] = original.get("terminal_type")
    result["stop_stage"] = original.get("stop_stage")
    for field, value in original.get("counters", {}).items():
        if field in cost:
            require(count(value, field) <= budget[field], f"recorded {field} exceeds frozen budget")
            cost[field] = value
    original_type = result["terminal_type"]
    stages = index(original.get("stages", []), "name")
    if original.get("retained"):
        require("retained" not in stages, "retained summary appears twice")
        stages["retained"] = {"protocol": original["retained"], "decision": None}
    require(tuple(stages) == tuple(grids)[1:1 + len(stages)], "terminal stages are not a funnel prefix")
    completed = result["run_status"] in {"completed", "completed_incomplete"}
    if completed:
        require(result["stop_stage"] == ("canary", *stages)[-1] and original_type in SEMANTIC_TERMINALS,
                "stopped stage and typed outcome do not match the completed funnel")
    stage_rows = [stage_row(grid, "not_executed" if completed else "unknown") for grid in grids.values()]
    if original.get("canary") is not None:
        stage_rows[0] = canary_audit(grids["canary"], original["canary"])
    elif completed:
        stage_rows[0] = stage_row(grids["canary"], "evidence_missing")
        result["evidence_issues"].append("canary_record_unavailable")
    observed = record.get("observed_metrics_refs", {})
    require(set(observed) <= set(grids) - {"canary"}, "observed metrics contain an unknown stage")
    require(not observed or not completed, "completed funnel must use original terminal's stage references")
    seen_metrics = set()
    config_path = bounded_path(plan["protocol"], roots)
    config = ProtocolConfig.from_yaml(config_path) if config_path.is_file() else None
    for i, (name, grid) in enumerate(grids.items()):
        summary = stages.get(name)
        if summary is None and name not in observed:
            continue
        ref = summary["protocol"]["raw_metrics_ref"] if summary is not None else observed[name]
        path = bounded_path(ref, (output,))
        require(path not in seen_metrics, f"reused raw metrics: {ref}")
        seen_metrics.add(path)
        raw = read_available(path, (output,))
        if raw is None:
            stage_rows[i] = {**stage_row(grid, "evidence_missing"), "raw_metrics_ref": ref}
            if summary is not None:
                stage_rows[i].update(original_protocol=summary["protocol"], decision=summary["decision"])
            result["evidence_issues"].append(f"{name}_raw_metrics_unavailable")
            continue
        stage_rows[i] = stage_audit(grid, ref, raw, summary)
        stage_rows[i]["case_effect_audit"] = case_effect_audit(raw, stage_rows[i]["case_effect"], config)
        if not raw["complete"]:
            result["evidence_issues"].append(f"{name}_raw_metrics_partial")
    result["stages"] = stage_rows
    if not completed or result["evidence_issues"]:
        return result
    check_completed_funnel(original, stage_rows)
    if "retained" in stages:
        require(original.get("promotion", {}).get("decision") == "promote",
                "retained stage lacks a promoted candidate snapshot")
    if original_type == "PROMOTED_RETAINED":
        require("retained" in stages and cost == budget, "retained pass lacks a retained stage or full solver budget")
        require(stage_rows[-1]["gate_outcome"] == "pass" and
                all(row["failed_pairs"] == 0 for row in stage_rows[1:]),
                "retained pass lacks complete successful stage evidence")
    if original_type == "PROMOTED_NOT_RETAINED":
        require("retained" in stages, "retained negative terminal without a retained stage")
        require(stage_rows[-1]["gate_outcome"] != "pass" or stage_rows[-1]["failed_pairs"] > 0,
                "retained negative terminal contradicts successful final Protocol evidence")
    if original_type == "NOT_CONFIRMED":
        require("retained" not in stages, "unconfirmed funnel cannot include a retained stage")
    result["claim_status"] = SEMANTIC_TERMINALS[original_type]
    return result


def reserve_execution_paths(plan, record, roots, output_roots, artifacts):
    output = bounded_path(plan["output_root"], roots)
    require(output not in output_roots, f"reused execution output root: {output}")
    output_roots.add(output)
    for name in ("terminal_ref", "input_ref"):
        ref = record.get(name)
        if ref is not None:
            path = bounded_path(ref, (output,))
            require(path not in artifacts, f"reused execution artifact: {path}")
            artifacts.add(path)


def audit(sheet, evidence_roots):
    roots = tuple(Path(root).resolve(strict=True) for root in evidence_roots)
    require(bool(roots) and all(root.is_dir() for root in roots), "evidence roots must be directories")
    research = index(sheet["research_rows"], "campaign_ref")
    allocations = index(sheet.get("campaign_allocations", []), "campaign_ref")
    require(set(allocations) <= set(research), "frozen campaign allocation refers to an unassigned row")
    campaign_paths = {ref: bounded_path(entry["campaign_dir_ref"], roots) for ref, entry in allocations.items()}
    require(len(set(campaign_paths.values())) == len(campaign_paths), "reused frozen campaign allocation path")
    plans = index(sheet["comparison_plans"], "comparison_ref")
    outputs = index(sheet["confirmation_outputs"], "comparison_ref")
    require(set(outputs) == set(plans), "every planned comparison needs exactly one disposition")
    require(len(plans) <= count(sheet["max_confirmations"], "max confirmations"), "too many comparisons")
    results = {ref: {**nomination(row, campaign_paths.get(ref), roots), "confirmations": []}
               for ref, row in research.items()}
    exposures = read_exposures(research, roots)
    seen_comparisons = set()
    output_roots = set()
    execution_artifacts = set()
    for ref, plan in plans.items():
        campaign = plan["campaign_ref"]
        require(campaign in results, f"unassigned campaign: {campaign}")
        row = results[campaign]
        key = campaign, plan["comparator_kind"]
        require(key not in seen_comparisons, f"duplicate campaign comparator: {key}")
        seen_comparisons.add(key)
        if outputs[ref]["launch_disposition"] == "executed":
            original = research[campaign]
            # Preserve a past native run with incomplete nominal evidence.
            unverified_nomination = (
                row["initial_champion_bytes"] != "matches"
                and original["terminal_class"] != "not_run"
                and original.get("initial_tree_ref")
                and original["initial_tree_ref"] != original.get("terminal_champion_tree_ref")
            )
            require((row["nomination_status"] == "nominated" or unverified_nomination)
                    and bounded_path(original["terminal_champion_tree_ref"], roots)
                    == bounded_path(plan["candidate_source"], roots),
                    f"comparison lacks a matching nomination: {ref}")
            reserve_execution_paths(plan, outputs[ref], roots, output_roots, execution_artifacts)
        grids, budget = planned_budget(plan)
        confirmation = read_confirmation(plan, outputs[ref], grids, budget, roots)
        confirmation["nomination_status"] = row["nomination_status"]
        confirmation["comparator_origin"] = comparator_origin(plan, roots)
        confirmation["population_audit"] = population_audit(plan, grids, exposures, roots)
        row["confirmations"].append(confirmation)
    for row in results.values():
        if not row["confirmations"]:
            row["confirmation_status"] = "not_allocated"
    opportunities = [row["promotion_opportunity"] for row in results.values()]
    confirmations = [item for row in results.values() for item in row["confirmations"]]
    return {
        "scope": (
            "Mechanical nominations, native funnel outcomes, and byte/overlap checks on declared artifacts. "
            "Review comparator origin records, population coverage, equivalent instances "
            "and exposure timing independently before making a retained claim."
        ),
        "counts": {
            "assigned_campaigns": len(results),
            "planned_promotion_reachable": sum(item["planned_reachability"] == "planned_reachable" for item in opportunities),
            "entered_reachable_path": sum(any(path["reachability"] == "reachable" for path in item["formal_candidate_paths"])
                                          for item in opportunities),
            "promoted": sum(item["promoted"] for item in opportunities),
            "nominations": dict(Counter(row["nomination_status"] for row in results.values())),
            "executed_comparisons": sum(row["launch_disposition"] == "executed" for row in outputs.values()),
            "retained_stages_recorded": sum(item["stages"][-1]["disposition"] == "recorded"
                                            for item in confirmations),
            "native_retained_protocol_passes": sum(item["claim_status"] == "retained_protocol_pass"
                                                    for item in confirmations),
        },
        "research_rows": list(results.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path)
    parser.add_argument("--evidence-root", action="append", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.sheet.open(encoding="utf-8") as stream:
            result = audit(json.load(stream), args.evidence_root)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
