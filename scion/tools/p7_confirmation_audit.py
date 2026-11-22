"""Audit P7's frozen assignment and fixed-funnel artifacts without running them.

Usage: python scion/tools/p7_confirmation_audit.py SHEET --evidence-root ROOT
The sheet contains research_rows, comparison_plans, confirmation_outputs and
max_confirmations. Paths may be absolute within a declared evidence root or
relative to the first root. An exposure_record_ref points to a JSON list of
case_ref, origin, exposure_kind and evidence_ref entries. Case and evidence
references use the same path rules. A clear comparison of recorded cases
still needs a review of catalog completeness and visibility. The claim_status
field describes the original Protocol evidence. An interrupted output may cite
orphaned native metrics in observed_metrics_refs.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

SCION_ROOT = Path(__file__).resolve().parents[1]
if str(SCION_ROOT) not in sys.path:
    sys.path.insert(0, str(SCION_ROOT))

from run_fixed_candidate_funnel import sources_equal
from scion.config.split_manifest import SplitManifest
from scion.protocol.experiment.selection import resolve_case_path_details

STAGES = {
    "canary": "canary",
    "expanded_screening": "screening",
    "validation": "validation",
    "frozen": "frozen",
    "retained": "frozen",
}
SEMANTIC_TERMINALS = {
    "NOT_CONFIRMED": "retained_not_executed",
    "PROMOTED_NOT_RETAINED": "retained_protocol_not_confirmed",
    "PROMOTED_RETAINED": "retained_protocol_pass",
    "INCOMPLETE_COMPARATOR_EVIDENCE": "incomplete_comparator",
}
NOT_LAUNCHED = {"not_run", "driver_unsupported", "population_insufficient", "boundary_invalid"}
COUNT_FIELDS = ("attempted_pairs", "valid_pairs", "failed_pairs")
COST_FIELDS = ("solver_subprocesses", "nominal_subject_seconds", "guarded_subject_seconds")
EXPOSURE_KINDS = {"available", "executed", "disclosed", "unknown"}
HOLDOUT_STAGES = {"frozen", "retained"}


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


def nomination(row, roots):
    terminal = row["terminal_class"]
    initial = row.get("initial_tree_ref")
    champion = row.get("terminal_champion_tree_ref")
    source_bytes = source_byte_check(initial, champion, roots)
    promotion_refs = has_promotion_refs(row)
    promoted = source_bytes == "differs" and promotion_refs
    if terminal == "not_run":
        require(not promotion_refs, "unstarted campaign cannot have a nomination")
        status = "not_run"
    elif promoted:
        status = "nominated"
    elif terminal == "completed" and source_bytes == "matches" and not row.get("promotion_step_ref"):
        status = "no_candidate"
    else:
        status = "nomination_incomplete"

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


def stage_row(grid, state):
    return {"stage": grid["stage"], "planned_pairs": len(grid["cases"]) * len(grid["seeds"]),
            "disposition": state, **dict.fromkeys(COUNT_FIELDS, 0 if state == "not_executed" else None)}


def stage_audit(grid, ref, raw, summary=None):
    name = grid["stage"]
    require(raw["stage"] == STAGES[name], f"mismatched {name} stage")
    for key, field in (("case_ids", "cases"), ("seed_set", "seeds")):
        require(raw[key] == grid[field], f"{name} {key} differs from frozen plan")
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
    }


def audit_input(plan, input_record, budget, output, roots):
    require(input_record["provider_calls"] == 0, "fixed funnel cannot contain provider calls")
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
        row.update(valid_pairs=attempted, failed_pairs=0)
    return {**row, "attempted_pairs": attempted, "original_canary": canary}


def read_exposures(research, roots):
    by_path, by_bytes, gaps = {}, {}, []
    for campaign, row in research.items():
        ref = row.get("exposure_record_ref")
        entries = read_available(ref, roots)
        if entries is None:
            gaps.append({"campaign_ref": campaign, "issue": "exposure_record_unavailable"})
            continue
        require(isinstance(entries, list), f"exposure record must be a list: {ref}")
        for entry in entries:
            kind = entry["exposure_kind"]
            require(kind in EXPOSURE_KINDS, f"invalid exposure kind: {kind}")
            detail = {"campaign_ref": campaign, **{name: entry[name] for name in (
                "case_ref", "origin", "exposure_kind", "evidence_ref")}}
            if kind == "unknown":
                gaps.append({**detail, "issue": "unknown_case_exposure"})
                continue
            case = bounded_path(entry["case_ref"], roots)
            by_path.setdefault(case, detail)
            if case.is_file():
                by_bytes.setdefault(case.read_bytes(), detail)
            else:
                gaps.append({**detail, "issue": "exposed_case_unavailable"})
            evidence = entry["evidence_ref"]
            if not evidence or not bounded_path(evidence, roots).exists():
                gaps.append({**detail, "issue": "exposure_evidence_unavailable"})
            if not entry["origin"]:
                gaps.append({**detail, "issue": "exposure_origin_unavailable"})
    return by_path, by_bytes, gaps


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
    observed = record.get("observed_metrics_refs", {})
    require(set(observed) <= set(grids) - {"canary"}, "observed metrics contain an unknown stage")
    require(not observed or not completed, "completed funnel must use original terminal's stage references")
    seen_metrics = set()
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
        if not raw["complete"]:
            result["evidence_issues"].append(f"{name}_raw_metrics_partial")
    result["stages"] = stage_rows
    if not completed or result["evidence_issues"]:
        return result
    if original_type == "PROMOTED_RETAINED":
        require(bool(original.get("canary", {}).get("passed")) and cost == budget,
                "retained pass lacks a complete canary or solver budget")
        require(tuple(stages) == tuple(grids)[1:] and
                all(row["gate_outcome"] == "pass" and row["failed_pairs"] == 0 for row in stage_rows[1:]),
                "retained pass lacks complete successful stage evidence")
        require([stages[stage]["decision"] for stage in ("expanded_screening", "validation", "frozen")]
                == ["queue_validate", "queue_frozen", "promote"], "retained pass lacks original Decision chain")
    if original_type == "PROMOTED_NOT_RETAINED":
        require("retained" in stages, "retained negative terminal without a retained stage")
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
    plans = index(sheet["comparison_plans"], "comparison_ref")
    outputs = index(sheet["confirmation_outputs"], "comparison_ref")
    require(set(outputs) == set(plans), "every planned comparison needs exactly one disposition")
    require(len(plans) <= count(sheet["max_confirmations"], "max confirmations"), "too many comparisons")
    results = {ref: {**nomination(row, roots), "confirmations": []} for ref, row in research.items()}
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
            # Older native output can survive the loss of retained source trees.
            # Keep that terminal readable without counting a nomination.
            source_unavailable = (
                row["initial_champion_bytes"] == "unavailable"
                and original["terminal_class"] != "not_run"
                and original.get("initial_tree_ref")
                and original["initial_tree_ref"] != original.get("terminal_champion_tree_ref")
                and has_promotion_refs(original)
            )
            require((row["nomination_status"] == "nominated" or source_unavailable)
                    and original.get("terminal_champion_tree_ref") == plan["candidate_source"],
                    f"comparison lacks a matching nomination: {ref}")
            reserve_execution_paths(plan, outputs[ref], roots, output_roots, execution_artifacts)
        grids, budget = planned_budget(plan)
        confirmation = read_confirmation(plan, outputs[ref], grids, budget, roots)
        confirmation["nomination_status"] = row["nomination_status"]
        confirmation["population_audit"] = population_audit(plan, grids, exposures, roots)
        row["confirmations"].append(confirmation)
    for row in results.values():
        if not row["confirmations"]:
            row["confirmation_status"] = "not_allocated"
    opportunities = [row["promotion_opportunity"] for row in results.values()]
    return {
        "scope": (
            "Mechanical nominations, native funnel outcomes, and byte/overlap checks on declared artifacts. "
            "Review promotion origins, comparator labels, population coverage, equivalent instances "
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
