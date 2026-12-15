"""P7 evidence only: six completed P6 reservations and the historical endpoint gap.

Never load a panel, execute a proposal, estimate an effect, or modify a study.
Use the frozen P6 interpreter/source and redirect stdout to an external report.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

import run_fixed_candidate_funnel as driver
from tools import p7_confirmation_audit as p7

STUDIES = Path("/home/clawd/research/scion-experiments")
ROOT = STUDIES / "v05-p6-formal-renewal-sol62-20261214"
OLD = STUDIES / "v05-p6-formal-sol62-20261206"
RESERVED = (4, 5, 6, 10, 11, 12)


def require(value, reason):
    if not value:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def allocated(plan, reservations):
    """Recompute the two first open triplets, without reading any other campaign."""
    first = {}
    for row in plan:
        problem, kind = row["stratum"].split("/")
        if kind == "open":
            first.setdefault(problem, row["block_ref"])
    require(set(first) == {"warehouse", "cvrp"}, "missing open stratum")
    selected = [row for row in plan if row["block_ref"] in first.values()]
    require(tuple(r["sequence"] for r in selected) == RESERVED, "changed reservation order")
    for start in (0, 3):
        group = selected[start : start + 3]
        require({r["arm"] for r in group} == set("ABC"), "incomplete triplet")
    for r, fixed in zip(selected, reservations, strict=True):
        require(
            r["run_ref"] == fixed["campaign_ref"]
            and r["run_ref"] == f"{r['block_ref']}/{r['arm']}"
            and r["arm"] == fixed["arm"]
            and r["block_ref"] == fixed["block_ref"]
            and r["stratum"] == fixed["problem"] + "/open"
            and r["initial_tree_ref"] == fixed["planned_initial_comparator_root"]
            and r["planned_exposure_record_ref"] == fixed["planned_exposure_record_ref"],
            "reservation mismatch",
        )
    return selected


def durable_sides(raw, by_path, data_root):
    cases = raw["case_path_resolution"]["cases"]
    require(
        set(cases) == set(raw["case_ids"]) and cases and len(cases) == len(raw["case_ids"]),
        "case grid mismatch",
    )
    for path, sides in cases.items():
        p = Path(path)
        require(path in by_path and p.is_relative_to(data_root), "unexpected formal case")
        frozen = by_path[path]
        require(
            p.resolve() == p
            and p.is_file()
            and not p.stat().st_mode & 0o222
            and raw["stage"] in frozen["stages"]
            and p.stat().st_size == frozen["bytes"]
            and hashlib.sha256(p.read_bytes()).hexdigest() == frozen["sha256"],
            "formal input changed",
        )
        for role in ("champion", "candidate"):
            side = sides[role]
            require(
                side["original"] == side["resolved"] == path
                and side["safe"] is True
                and side["status"] == "resolved_safe_data_root"
                and side["source"] == "absolute"
                and side["matched_root"] == str(data_root),
                "input binding changed",
            )
    return 2 * len(cases)


def source_scope(before, after, workspace, surface, spec_file):
    """Use only file comparison and the fixed driver's surface/registry predicates."""
    left, right = driver._source_bytes(before), driver._source_bytes(after)
    changed = sorted(k for k in left.keys() & right.keys() if left[k] != right[k])
    driver.validate_source_difference(before, after, changed)
    registry = "registry.yaml" in changed
    driver.validate_candidate_scope(
        driver.load_problem_spec_v1_from_yaml(spec_file),
        selected_surface=surface,
        changed_files=changed,
        stock_registry_sources=(before, after) if registry else None,
    )
    require(driver.sources_equal(after, workspace), "different promoted workspace")
    return {
        "surface": surface,
        "changed_source_files": changed,
        "source_files": len(right),
        "stock_registry_export_required": registry,
        "source_scope": "checked_without_funnel",
    }


def audit_slot(slot, fixed, cases):
    seq, campaign = slot["sequence"], Path(slot["campaign_dir"])
    ref, problem = slot["run_ref"], fixed["problem"]
    operator = ROOT / "operator/execution"
    log = operator / f"{seq:02}.json"
    result = read(log)
    d, e = result["disposition"], result["evidence"]
    require(
        campaign
        == ROOT / "campaigns" / f"{seq:03}-{slot['block_ref'].split('/')[-1]}-{slot['arm']}"
        and d["run_ref"] == ref
        and result["ended_utc"]
        and result["exit_status"] == 0
        and e["terminal_projection_matches"]
        and e["trace_budget_matches"]
        and d["terminal_reason"] == "requested_rounds_completed"
        and Path(d["terminal_ref"]) == campaign / "campaign_summary.json",
        "reserved slot not settled",
    )
    summary = read(campaign / "campaign_summary.json")
    source = read(operator / f"{seq:02}.source.json")
    cap = Path(source["source_capture_ref"])
    require(
        source["retention_status"] == "recorded"
        and cap == ROOT / "private/source-retention" / campaign.name / "capture.json",
        "missing source capture",
    )
    capture = read(cap)
    copies = {row["role"]: row for row in capture["copied"]}
    require(len(copies) == len(capture["copied"]), "ambiguous source retention")
    for role, original in [
        ("initial_champion", campaign / "champions/champion_v1"),
        ("terminal_champion", campaign / summary["champion_source_tree"]),
    ]:
        require(
            copies[role]["original_ref"] == str(original)
            and copies[role]["retained_ref"] == str(cap.parent / role),
            "wrong retained source",
        )
    argv = slot["argv"]
    require(
        argv[argv.index("--protocol") + 1] == slot["configuration_ref"]
        and argv[argv.index("--source-tree") + 1] == slot["initial_tree_ref"],
        "CLI mismatch",
    )
    initial, terminal = (
        cap.parent / "initial_champion",
        cap.parent / "terminal_champion",
    )
    require(
        len(driver._source_bytes(initial)) == fixed["planned_initial_comparator_files"],
        "unexpected comparator file count",
    )
    minimum = 4 if problem == "cvrp" else 3
    paths, refs, sides = [], [], 0
    row = {
        "campaign_ref": ref,
        "terminal_class": "completed",
        "terminal_ref": d["terminal_ref"],
        "initial_tree_ref": str(initial),
        "terminal_champion_tree_ref": str(terminal),
        "frozen_initial_tree_ref": slot["initial_tree_ref"],
        "configuration_ref": slot["configuration_ref"],
        "formal_stage_limit": slot["budget"]["formal_evaluated_rounds"],
        "completed_stages": d["costs"]["formal_evaluated_rounds"],
        "formal_candidate_paths": paths,
        "min_stages_from_start": minimum,
        "cost_ref": str(log),
        "planned_exposure_record_ref": slot["planned_exposure_record_ref"],
        "exposure_record_ref": None,
    }
    scope = None
    for j, step in enumerate(summary["steps"]):
        protocol = step.get("protocol_result")
        if not protocol:
            continue
        step_ref = f"{d['terminal_ref']}#/steps/{j}"
        if step["verification_passed"] is True:
            paths.append(
                {
                    "branch": step["branch_id"],
                    "verification_ref": step_ref,
                    "stages": [],
                    "remaining_stages": row["formal_stage_limit"] - len(refs),
                    "min_stages": minimum,
                }
            )
        path = next(p for p in reversed(paths) if p["branch"] == step["branch_id"])
        metric = p7.bounded_path(protocol["raw_metrics_ref"], (campaign,))
        require(str(metric) in e["metric_refs"], "metric omitted from disposition")
        raw = read(metric)
        require(raw["stage"] == protocol["stage"], "stage mismatch")
        sides += durable_sides(raw, cases, ROOT / "inputs" / problem / "formal-data")
        refs.append(str(metric))
        path["stages"].append(
            {
                "stage": raw["stage"],
                "decision": step["decision"],
                "step_ref": step_ref,
                "metric_ref": str(metric),
            }
        )
        if step["decision"] == "promote":
            row.update(
                promotion_step_ref=step_ref,
                verification_ref=path["verification_ref"],
                protocol_refs=[s["metric_ref"] for s in path["stages"]],
            )
            workspace = p7.original_candidate_workspace(
                raw["solver_workdirs"]["candidate"], campaign
            )
            saved = copies[workspace.name]
            require(
                saved["original_ref"] == str(workspace)
                and saved["retained_ref"] == str(cap.parent / workspace.name)
                and driver.sources_equal(workspace, cap.parent / workspace.name),
                "promoted candidate retention mismatch",
            )
            scope = source_scope(
                initial,
                terminal,
                workspace,
                raw["selected_surface"],
                Path(argv[argv.index("--problem") + 1]),
            )
    require(
        len(refs) == len(set(refs)) == row["completed_stages"] == 4
        and set(refs) == set(e["metric_refs"])
        and sides == e["durable_formal_inputs"]["matching_side_resolutions"],
        "accounting mismatch",
    )
    row["furthest_stage"] = max(
        (s["stage"] for path in paths for s in path["stages"]),
        key=("screening", "validation", "frozen").index,
    )
    native = p7.nomination(row, campaign, (ROOT,))
    require(
        native["nomination_evidence"]["status"] == "checked",
        str(native["nomination_evidence"]),
    )
    require(
        bool(scope) == (native["nomination_status"] == "nominated"),
        "unexpected nomination",
    )
    return {
        "sequence": seq,
        "problem": problem,
        "side_resolutions": sides,
        "recorded_missing": capture["missing"],
        "source_check": scope,
        "terminal_disposition": d["disposition"],
        "row": row,
        "native": native,
    }


def check_missing(record):
    """An available exact-root copy requires a separate reconciliation."""
    root = record["candidate_root"]
    campaign = Path(record["original_summary_ref"]).parent
    require(
        campaign.parent == OLD / "campaigns"
        and Path(root).parent == campaign / "candidate_workspaces",
        "old source outside campaign",
    )
    require(not Path(root).exists(), "recheck endpoint recovery")
    links = read(Path(record["operator_capture_ref"]))["copied"]
    require(all(item["original_ref"] != root for item in links), "new operator copy")
    for source in (campaign / "public_research/retained_sources").glob("*/source.json"):
        require(read(source).get("original_path") != root, "new retained copy")


def old_gap():
    """Expand distinct deleted paths to all Protocol uses, including repeated stages."""
    folder = OLD / "private/p7-exposure-postrun"
    original = read(folder / "unresolved-endpoint-proof-audit.json")["endpoints"]
    missing = {e["case_ref"]: e for e in original}
    roots = {e["candidate_root"]: e for e in original}
    require(
        len(missing) == len(original) == 268 and len(roots) == 15,
        "old gap list changed",
    )
    for record in roots.values():
        check_missing(record)
    uses = Counter()
    stages = []
    for summary in sorted({e["original_summary_ref"] for e in original}):
        c = Path(summary).parent
        require(c.parent == OLD / "campaigns", "unknown old campaign")
        for index, step in enumerate(read(Path(summary))["steps"]):
            protocol = step.get("protocol_result")
            if not protocol:
                continue
            metric = p7.bounded_path(protocol["raw_metrics_ref"], (c,))
            raw = read(metric)
            root = raw["solver_workdirs"]["candidate"]
            if root not in roots:
                continue
            cases = raw["case_path_resolution"]["cases"]
            require(
                set(cases) == set(raw["case_ids"]) and raw["stage"] == protocol["stage"],
                "old grid mismatch",
            )
            for case_id, sides in cases.items():
                path = sides["candidate"]["resolved"]
                record = missing[path]
                planned = OLD / "source/surrogate" / case_id
                champion = Path(sides["champion"]["resolved"])
                require(
                    record["candidate_root"] == root
                    and record["branch_ref"] == step["branch_id"]
                    and record["original_summary_ref"] == summary
                    and Path(path) == Path(root) / case_id
                    and sides["candidate"]["safe"] is True
                    and sides["candidate"]["matched_root"] == root
                    and sides["champion"]["safe"] is True
                    and Path(record["collateral_planned_case_ref"]) == planned
                    and champion == Path(record["collateral_champion_case_ref"])
                    and champion.read_bytes() == planned.read_bytes(),
                    "old branch or collateral mismatch",
                )
                uses[path] += 1
            require(
                raw["attempted_pairs"] == raw["valid_pairs"] == len(raw["pairs"])
                and all(p["case"] in cases for p in raw["pairs"]),
                "old pair mismatch",
            )
            stages.append(
                {
                    "summary": summary,
                    "step": index,
                    "metric": str(metric),
                    "stage": raw["stage"],
                    "candidate_root": root,
                    "decision": step["decision"],
                    "pairs": len(raw["pairs"]),
                    "paths": len(cases),
                }
            )
    require(uses.keys() == missing.keys(), "dropped endpoint")
    grouped = {r: [s for s in stages if s["candidate_root"] == r] for r in roots}
    require(
        all(items and items[-1]["decision"] == "abandon" for items in grouped.values()),
        "unexpected old terminal branch",
    )
    require(
        {e["original_metric_ref"] for e in original} <= {s["metric"] for s in stages},
        "original metric omitted",
    )
    return {
        "status": "unverified",
        "distinct_candidate_paths": len(missing),
        "unique_representative_refs": len({e["original_metric_ref"] for e in original}),
        "roots": len(roots),
        "all_protocol_metrics": len(stages),
        "path_uses": uses.total(),
        "path_uses_by_stage": {
            k: sum(s["paths"] for s in stages if s["stage"] == k)
            for k in sorted({s["stage"] for s in stages})
        },
        "use_histogram": {str(k): v for k, v in sorted(Counter(uses.values()).items())},
        "paired_records": sum(s["pairs"] for s in stages),
        "stages": stages,
    }


def audit():
    for module in (driver, p7):
        require(
            Path(module.__file__).resolve().is_relative_to(ROOT / "source/scion"),
            "use the frozen P6 audit tools",
        )
    plan = read(ROOT / "run-plan.json")["sequential_runs"]
    reservations = read(ROOT / "p7-preallocation.json")["reservations"]
    selected = allocated(plan, reservations)
    bindings = read(ROOT / "operator/durable-case-binding.json")["problems"]
    cases = {k: {x["path"]: x for x in v["cases"]} for k, v in bindings.items()}
    rows = [
        audit_slot(r, f, cases[f["problem"]]) for r, f in zip(selected, reservations, strict=True)
    ]
    return {
        "scope": "settled reserved slots only, pending full handoff and actual exposure",
        "trials": rows,
        "old_gap": old_gap(),
        "confirmations": 0,
        "panel_reads": 0,
        "provider_calls": 0,
        "solver_launches": 0,
        "independence": "unverified",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
