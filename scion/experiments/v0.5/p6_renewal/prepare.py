"""Reproduce the formal E3 allocation and preflight it without dispatch or solving."""

import argparse
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

STUDIES = Path("/home/clawd/research/scion-experiments")
ROOT = STUDIES / "v05-p6-formal-renewal-sol62-20261214"
PRIOR = STUDIES / "v05-p6-formal-replication-sol62-20261208"
DESIGN = STUDIES / "v05-p6-formal-freeze-20261205"
OFFLINE = STUDIES / "v05-p6-next-preflight-20261207"
REV = "b8b027db144795fc4f12fd31052612365486a525"
STUDY = "v05-p6-formal-renewal-plan-20261214"
SEEDS = {
    "task_seed": 12953168933526375822,
    "assignment_seed": 10996847218304009002,
    "analysis_seed": 17942131167450058513,
}
BLIND_SEED = 14090306907912087804
STOP_FLAG = "--stop-on-proxy-unavailable"
PYTHON = "/home/clawd/miniconda3/envs/claw/bin/python"
sys.dont_write_bytecode = True


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


builder = module("original_builder", OFFLINE / "render-followup-offline.py")
builder.ROOT = ROOT
render = builder.renderer
read, require = render.read, render.require


def save(name, value):
    render.save(ROOT, name, value)


def relocate(name):
    return json.loads((PRIOR / name).read_bytes().replace(bytes(PRIOR), bytes(ROOT)))


def inputs():
    previous = read(PRIOR / "private/candidate-source-and-inputs.json")
    source = builder.source_snapshot(previous["source"]["roots"], REV)
    manifest = {}
    for name, record in previous["inputs"].items():
        origin = PRIOR / name
        require(
            origin.is_relative_to(PRIOR / "inputs")
            and render.ordinary_file(origin)
            and render.digest(origin) == record["canonical_sha256"],
            "changed canonical input",
        )
        case = "formal-data" in origin.parts
        raw = origin.read_bytes()
        if not case:
            raw = raw.replace(bytes(PRIOR), bytes(ROOT))
        render.write(ROOT / name, raw, 0o400 if case else 0o600)
        manifest[name] = {
            "origin": str(origin),
            "origin_sha256": record["canonical_sha256"],
            "canonical_sha256": render.digest(ROOT / name),
        }
    require(len(manifest) == 89, "incomplete input manifest")
    save("private/candidate-source-and-inputs.json", {"source": source, "inputs": manifest})
    return source


def review(rows):
    policy = relocate("private/review-policy.json")
    policy["labels"]["seed"] = BLIND_SEED
    slots = list(rows)
    random.Random(BLIND_SEED).shuffle(slots)
    mapping = [
        {
            "run_ref": row["run_ref"],
            "blind_ref": f"review-slot-{i:03d}",
            "original_run_path": str(Path(row["campaign_dir"]).relative_to(ROOT)),
        }
        for i, row in enumerate(slots, 1)
    ]
    blind_form = read(PRIOR / "private/initial-form.json")
    require(
        [item["blind_ref"] for item in mapping] == [item["blind_ref"] for item in blind_form["slots"]]
        and all(item["judgment"] is None and item["claim"] is None for item in blind_form["slots"]),
        "review forms are not blank",
    )
    save("private/initial-form.json", blind_form)
    save("private/blind-slot-allocation.json", mapping)
    save("private/review-policy.json", policy)
    render.copy_bound(PRIOR / "private/claim-anchor-guide.md", ROOT / "private/claim-anchor-guide.md")


def reservations(rows, source):
    previous = read(PRIOR / "p7-preallocation.json")
    selected = {}
    output = []
    for row in rows:
        problem, tier = row["stratum"].split("/")
        if tier != "open" or selected.setdefault(problem, row["block_ref"]) != row["block_ref"]:
            continue
        tree = Path(row["initial_tree_ref"])
        manifest = [
            {"ref": str(ROOT / "source" / name), **data}
            for name, data in source["files"].items()
            if (ROOT / "source" / name).is_relative_to(tree)
        ]
        require(manifest, "no initial solver tree")
        output.append(
            {
                "campaign_ref": row["run_ref"],
                "block_ref": row["block_ref"],
                "problem": problem,
                "arm": row["arm"],
                "status": "reserved_initial_not_run",
                "planned_initial_comparator_root": str(tree),
                "planned_initial_comparator_files": len(manifest),
                "planned_initial_comparator_manifest_sha256": hashlib.sha256(
                    render.raw_json(manifest)
                ).hexdigest(),
                "planned_exposure_record_ref": row["planned_exposure_record_ref"],
                "actual_same_campaign_complete_comparator_ref": None,
                "actual_terminal_nomination_ref": None,
                "actual_comparison_output_root": None,
            }
        )
    require(len(output) == len({(r["problem"], r["arm"]) for r in output}) == 6, "bad P7 reservations")
    return {**previous, "reservations": output}


def prepare():
    render.require_fresh(ROOT)
    for directory in render.LAYOUT:
        if directory != "operator/execution":
            (ROOT / directory).mkdir(mode=0o700, parents=True)
    source = inputs()
    original = read(DESIGN / "declaration.json")
    tasks, refs = render.render_tasks(ROOT, original, read(DESIGN / "private/task-fingerprints.json"))
    render.render_exposure(ROOT, original["tasks"], tasks, refs)
    declaration = relocate("declaration.json")
    require(
        declaration["tasks"] == tasks and declaration["require_semantic_reconciliation"],
        "original tasks or semantic reconciliation changed",
    )
    declaration.update(study_ref=STUDY, **SEEDS)
    save("declaration.json", declaration)

    def native(*args):
        render.run_native(ROOT, PYTHON, *args)

    declared, assigned = ROOT / "declaration.json", ROOT / "assignment.json"
    native("check-tasks", render.PILOT / "declaration.json", declared)
    native("assign", declared, assigned)
    native("verify", declared, assigned)
    assignment = read(assigned)
    rows = render.render_runs(ROOT, assignment, tasks, refs)
    for row in rows:
        row["argv"].append(STOP_FLAG)
    ids = [row["run_ref"] for row in rows]
    prior_ids = {
        r["run_ref"]
        for directory in (builder.PREVIOUS, PRIOR)
        for r in read(directory / "assignment.json")["runs"]
    }
    require(len(set(ids)) == 300 and prior_ids.isdisjoint(ids), "non-fresh cohort")
    save(
        "initial-dispositions.json",
        {
            "dispositions": [
                {
                    "run_ref": ref,
                    "disposition": "not_run",
                    "terminal_reason": "awaiting renewal launch",
                    "terminal_ref": None,
                    "evidence_status": "missing",
                    "costs": {},
                }
                for ref in ids
            ]
        },
    )
    save("private/no-started-evidence.json", [])
    native(
        "handoff",
        declared,
        assigned,
        ROOT / "initial-dispositions.json",
        ROOT / "private/no-started-evidence.json",
        ROOT / "initial-p7-handoff.json",
    )
    plan = relocate("run-plan.json")
    require(
        plan["ceiling"] == assignment["ceiling"]
        and plan["interpreter"] == PYTHON
        and plan["launch_authorized"] is False,
        "deployment changed",
    )
    plan.update(study=STUDY, source_revision=REV, sequential_runs=rows)
    save("run-plan.json", plan)
    save("p7-preallocation.json", reservations(rows, source))
    review(rows)
    stop = read(PRIOR / "operator/stop-policy.json")
    stop.update(
        order=ids, launch_authorized=False, scope="Prospective formal renewal, independent allocation"
    )
    stop["shared_stop"].extend(
        [
            "provider_proxy_unavailable",
            "provider_call_blocked_infra",
            "formal_terminal_unavailable",
            "formal_terminal_conflict",
        ]
    )
    save("operator/stop-policy.json", stop)


def offline_environment():
    source = ROOT / "source"
    return {
        "PATH": os.defpath,
        "HOME": str(Path.home()),
        "TMPDIR": str(ROOT / "tmp"),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": os.pathsep.join([str(source / "scion"), str(source)]),
    }


def store_check(name, result):
    path = ROOT / name
    if path.exists():
        require(read(path) == json.loads(json.dumps(result)), f"changed preflight result {name}")
    else:
        save(name, result)


def grid():
    checker = module("original_grid", OFFLINE / "check-followup-layout.py")
    checker.ROOT = ROOT
    summary = {problem: checker.check_grid(problem) for problem in ("cvrp", "warehouse")}
    for problem, entry in summary.items():
        directory = ROOT / "inputs" / problem
        spec = checker._load_cli_problem_adapter(directory / "problem-v1.yaml").spec
        initial, clone = Path(spec.root_dir), ROOT / "empty-candidate-for-path-check"
        split = checker.SplitManifest.from_yaml(directory / "split.yaml")
        manager = checker.SplitManager(split)
        excluded = set(
            checker.formal_file_exclusions(
                problem_spec=spec, split_manifest=split, source_roots=(initial, clone), split_manager=manager
            )
        )
        count = 0
        for stage in checker.STAGES:
            for path in getattr(split, stage):
                case = Path(path)
                relative = case.relative_to(directory / "formal-data")
                require({case, initial / relative, clone / relative} <= excluded, "unenforced case alias")
                result = checker.resolve_case_path_details(
                    path, workspace=str(clone), safe_data_roots=manager.safe_data_roots()
                )
                require(
                    result.safe and result.resolved == path and result.status == "resolved_safe_data_root",
                    "non-durable case lookup",
                )
                count += 1
        entry["alias_paths_excluded"] = count
    prior = read(PRIOR / "operator/grid-and-alias-audit.json")["problems"]
    prior["cvrp"].pop("historical_single_cell_confirmation")
    require(json.loads(json.dumps(summary)) == prior, "changed grids")
    store_check(
        "operator/grid-and-alias-audit.json",
        {
            "problems": summary,
            "root": str(ROOT),
            "source_revision": REV,
            "model_dispatches": 0,
            "solver_subprocesses": 0,
            "confirmations": 0,
        },
    )


def exposure():
    """Compare planned case paths, bytes and normalized keys, keeping old gaps separate."""
    audit = module("original_audit", PRIOR / "private/audit-p7-planned-exposure.py")
    audit.ROOT, audit.PRIVATE = ROOT, ROOT / "private"
    panel = audit.evaluator()
    parser = panel.normalize_module()
    records, solvers, config, index, fresh = audit.planned_exposure()
    archive = read(panel.FREEZE / "exposure-audit.json")
    refs = set(index["historical_case_ledger_refs"])
    for roster in archive.values():
        refs.update(roster["known_case_ledger_paths"])
    known, raw, missing = audit.read_exposures(
        {f"historical-{i}": {"exposure_record_ref": ref} for i, ref in enumerate(sorted(refs))}, (audit.HOST,)
    )
    require(not missing, "incomplete historical inventory")
    history = {}
    for path in (
        audit.HISTORICAL / "reconciled-slot-exposure-refs.json",
        PRIOR / "private/p7-exposure-postrun/slot-exposure-refs.json",
    ):
        rows = {row["campaign_ref"]: row for row in read(path)}
        require(len(rows) == 300, "incomplete historical exposure index")
        paths, contents, gaps = audit.read_exposures(rows, (audit.HOST,))
        known.update(paths)
        raw.update(contents)
        history[str(path)] = {"known_paths": len(paths), "reader_gaps": Counter(g["issue"] for g in gaps)}
    known.update(fresh[0])
    raw.update(fresh[1])
    inventory = read(ROOT / "private/candidate-source-and-inputs.json")
    source_files = {ROOT / "source" / name for name in inventory["source"]["files"]}
    inputs = {ROOT / name for name in inventory["inputs"]} | set(config)
    for path in sorted(source_files | inputs):
        require(render.ordinary_file(path), "non-ordinary frozen file")
        item = raw.setdefault(
            path.read_bytes(),
            {
                "case_ref": str(path),
                "origin": "frozen_input_closure",
                "exposure_kind": "available",
                "evidence_ref": str(path),
            },
        )
        known.setdefault(path, item)
    # Existing unknown exposures cannot certify population independence.
    known = {path: record for path, record in known.items() if path.is_file()}
    inventory = known, raw, []
    keys = panel.keys_for_paths(known, parser)
    results = {}
    for problem, count in audit.check_external_panel_roots(panel, solvers, inventory):
        result = panel.inspect_panels(problem, inventory, keys, parser)
        require(
            result["recorded_case_audit"] == "recorded_cases_disjoint"
            and all(
                value == 0
                for key, value in result.items()
                if key.endswith(("conflict_count", "gap_count", "matches", "repetition_count"))
            ),
            "planned exposure conflicts with independent confirmation",
        )
        result["case_paths_reconciled_against_fresh_initial_tree"] = count
        results[problem] = result
    store_check(
        "private/check-p7-planned-exposure.json",
        {
            "scope": "Planned inventory and readable historic references only. No independence certificate.",
            "allocation_root": str(ROOT),
            "formal_planned_rows": len(records),
            "formal_declared_tasks": len(index["planned_tasks"]),
            "all_frozen_source_files_checked": len(source_files),
            "all_frozen_input_and_effective_config_files_checked": len(inputs),
            "combined_recorded_case_paths": len(known),
            "normalized_keys_compared": len(keys),
            "evidence_gaps": len(fresh[2]),
            "panels": results,
            "historical_actual_exposure": history,
            "future_actual_exposure": "not_audited_before_run",
            "independence_certificate": False,
            "provider_calls": 0,
            "solver_subprocesses": 0,
            "independent_confirmations": 0,
        },
    )


def preflight():
    require(sys.flags.optimize == 0 and not (ROOT / "operator/execution").exists(), "invalid preflight")
    options = {"env": offline_environment(), "cwd": ROOT / "source"}
    for action in ("grid", "exposure"):
        subprocess.run([PYTHON, "-B", str(Path(__file__).resolve()), action], check=True, **options)
    renderer = DESIGN / "operator/check-formal-render.py"
    report = subprocess.check_output([PYTHON, "-B", str(renderer), str(ROOT)], **options)
    store_check("operator/check-render.json", json.loads(report))
    print(report.decode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "preflight", "grid", "exposure"])
    args = parser.parse_args()
    os.umask(0o077)
    require(sys.flags.optimize == 0, "preflight requires assertions")
    {"prepare": prepare, "preflight": preflight, "grid": grid, "exposure": exposure}[args.action]()
