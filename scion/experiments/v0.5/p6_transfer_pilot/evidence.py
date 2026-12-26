"""Read-only recheck of the frozen allocation, scripted traces and terminal trees."""

import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from exposure_check import audit
from limits import check_slot
from limits.replay import predecessor_available
from pilot_plan import CHECK, HERE, PROTOTYPES, ROOT, plan, verify
from scion.core.code_research_limits import load_code_research_limits
from scion.observation.config import load_public_research
from scion.observation.source import SourceBinding, SourceCopier, prepare_source
from scion.problem.spec import ProblemSpecV1
from scion.problems.cvrp import research_orders as delivery
from tools.p6_loop_evidence import measure, read, require, same, timeline, tree
from tools.p6_research_loop import _edits

from scion.problems.warehouse_delivery import research_orders as loading

sys.path.insert(0, str(HERE.parent / "p7_research_custody"))
import custody


def counts(report):
    require(
        len(report["slots"]) == 12
        and not report["issues"]
        and not any(s["issues"] for s in report["slots"]),
        "unresolved plan or execution issue",
    )
    require(
        report["custody"] == "unverified" and report["admission"] is False,
        "unexpected confirmation",
    )
    totals = Counter()
    for entry in report["slots"]:
        values = dict(entry["counts"])
        if "peak_memory_bytes" in values:
            totals["peak_memory_bytes"] = max(
                totals["peak_memory_bytes"], values.pop("peak_memory_bytes")
            )
        totals.update(values)
    return dict(totals)


def projected(root, sequence):
    batch = verify(root, sequence)
    cfg = load_public_research(root / "inputs/public.json")
    cap = cfg.budget
    require(
        cfg.public_observation_enabled
        and cfg.research_materials_enabled
        and cfg.link_research_notes
        and cfg.group_source_rows
        and cfg.early_code_abandon
        and cfg.code_evidence_guidance
        and cfg.bounded_subject_diagnostics
        and not cfg.script_readback
        and cfg.checker_readback
        and cfg.read_research_set,
        "capability drift",
    )
    require(
        cap.max_subject_runs == cap.max_analysis_runs == cap.max_checker_runs == 48
        and cap.total_wall_seconds == 900
        and cap.total_cpu_seconds == 600
        and cap.max_storage_bytes == 2**30
        and cap.max_source_bytes == 64 * 2**20
        and cap.max_json_depth == 30
        and cap.max_collection_items == 20000
        and cap.per_action.wall_seconds == 15
        and cap.per_action.cpu_seconds == 10
        and cap.per_action.memory_bytes == 512 * 2**20
        and cap.per_action.output_bytes == 2**20
        and cap.preparation_wall_seconds == 2
        and cap.checker.wall_seconds == 3
        and cap.checker.cpu_seconds == 2
        and cap.checker.output_bytes == 65536,
        "public budgets",
    )
    limits = load_code_research_limits(root / "inputs/limits.json")
    require(
        limits.max_turns == 64
        and limits.max_test_calls == 2
        and limits.max_test_suite_timeout_sec == 30
        and limits.max_test_total_timeout_sec == 60
        and limits.max_transcript_chars is None,
        "development budgets",
    )
    result = audit(root, batch)
    require(
        result["matches"] == 0 and result["historical_gaps"] == 268, "exposure mismatch"
    )
    inventory = counts(custody.audit_plan(root))
    require(
        inventory["assigned_public_inputs"] == 36
        and inventory["planned_imports"] == 4
        and inventory["split_cases"] == 432
        and inventory["not_allocated_confirmation"] == 12,
        "wrong allocation",
    )
    return {"exposure": result, "planned": inventory}


def initial(row, campaign):
    source = Path(row["initial_tree_ref"])
    champion = tree(campaign, "champions/champion_v1")
    require(
        champion
        == tree(source.parent, "tree")
        == tree(campaign, "public_research/retained_sources/retained-000001/tree"),
        "initial file drift",
    )
    return champion


def submitted(log, problem, before, metrics):
    require(len(metrics) == 1, "unbound stage")
    roots = metrics[0]["solver_workdirs"]
    require(
        Path(roots["champion"]) == log.root / "champions/champion_v1",
        "comparator drift",
    )
    folder = Path(roots["candidate"])
    require(
        folder.parent == log.root / "candidate_workspaces"
        and folder.name.startswith("candidate-"),
        "unbound candidate",
    )
    after = tree(log.root, folder.relative_to(log.root))
    end = log.at(len(log.turns))
    require(end.phase == "code" and end.response["action"] == "ready", "not ready")
    edits = _edits(end, end.state["latest_draft_patch"])
    changed = {
        key for key in before.keys() | after.keys() if before.get(key) != after.get(key)
    }
    require(
        edits
        and all(
            key in changed and after.get(key) == data for key, data in edits.items()
        ),
        "submitted files differ from ready",
    )
    extra = changed - edits.keys()
    if extra:
        require(problem == "warehouse" and extra == {"registry.yaml"}, "other changes")
        registry = yaml.safe_load(before["registry.yaml"])
        for op in registry["operators"]:
            op.setdefault("category", "")
        require(
            same(registry, yaml.safe_load(after["registry.yaml"])), "registry changed"
        )
    require(
        any(
            tree(p, "tree") == after
            for p in (log.public / "retained_sources").glob("retained-*")
        ),
        "no complete P4 candidate",
    )
    return {
        "ready_turn": end.number,
        "candidate_files": len(after),
        "edits": len(edits),
        "registry_reserialized": bool(extra),
    }


def projection(root, row):
    """Reconstruct the declared files from the frozen initial tree without loading edits."""
    source = Path(row["initial_tree_ref"])
    spec = ProblemSpecV1.model_validate(
        yaml.safe_load((source.parent / "problem-v1.yaml").read_bytes())
    )
    module = delivery if row["problem"] == "cvrp" else loading
    cls = module.OrderAdapter if row["role"] == "prior" else module.OrderSetAdapter
    provider = cls(spec).public_observation_provider()
    budget = load_public_research(root / "inputs/public.json").budget
    with TemporaryDirectory() as directory:
        target = Path(directory)
        available = prepare_source(
            binding=SourceBinding(source, "current", "initial", {}),
            problem_root=source,
            framework_root=root / "source/scion/scion",
            spec=provider.describe(),
            destination=target,
            copier=SourceCopier(
                forbidden_files=(),
                max_files=budget.max_files_per_action - 16,
                max_bytes=budget.max_source_bytes,
            ),
        )
        config = provider.validate_source_config(
            provider.source_config(available, initial=True), available
        )
        return config, {
            role: tree(target, role)
            for role in ("subject", "runner", "checker", "public")
        }


def scripted(root, row, formal):
    campaign = Path(row["campaign_dir"])
    before = initial(row, campaign)
    config, files = projection(root, row)
    log = timeline(campaign)
    ref = row["run_ref"]
    original = read(root, f"private/script/{ref}/accounting.json")
    account = original["account"]
    record, evidence, metrics, stop = check_slot(
        row, 0, account["costs"]["outer_wall_seconds"]
    )
    require(
        not stop
        and same(
            original,
            {"account": record, "evidence": evidence, "metrics": metrics, "stop": stop},
        )
        and len(log.turns) == record["costs"]["physical_calls"],
        "script accounting drift",
    )
    if row["role"] == "prior":
        require(
            predecessor_available(log.public / "continuity"), "incomplete predecessor"
        )
    items = []
    notes = Counter()
    analyses = 0
    for turn in log.turns.values():
        action = turn.response["action"]
        if action == "observe":
            folder = log.public / Path(log.after(turn).public_delta[0]["ref"]).parent
            require(
                all(tree(folder, role) == body for role, body in files.items())
                and same(read(folder, "input/request.json")["source_config"], config),
                "subject, runner, checker, public fixtures or config differ",
            )
        if action == "read_research":
            material = turn.response["ref"]
            require(
                log.receipt(turn, material) == turn.number + 1, "undelivered original"
            )
            entry = turn.index[material]
            if entry["kind"] == "note":
                notes[
                    "imported"
                    if entry.get("origin_scope", "").startswith("import-")
                    else turn.phase
                ] += 1
        if action == "observe" and turn.response["mode"] == "analysis":
            require(
                turn.phase == "code"
                and log.after(turn).public_delta[0]["reason_code"] == "COMPLETED",
                "analysis",
            )
            analyses += 1
        elif action == "observe":
            args = (
                {"time_limit_sec": 0.25}
                if row["problem"] == "cvrp"
                else {"time_limit_sec": 2, "max_iterations": 150}
            )
            require(
                turn.response["seed"] == 29
                and turn.response["source_role"] == "current"
                and same(turn.response["public_args"], args)
                and turn.response["read_checker"] is True,
                "wrong public treatment",
            )
            result = measure(log, turn.number)
            require(result.receipt == turn.number + 1, "undelivered checker")
            items.append(turn.response["input_ref"])
    require(
        items
        == [
            f"materials/{i:06}.input"
            for i in range(1, 2 if row["role"] == "prior" else 5)
        ],
        "wrong subject order",
    )
    uses = 1 if root in PROTOTYPES else 2
    require(analyses == uses - 1, "wrong C analysis count")
    require(
        notes
        == Counter(
            imported=uses * int(row["imported"]),
            hypothesis=uses * int(not formal),
            code=1,
        ),
        "wrong note flow",
    )
    published = read(log.public, "continuity/index.json")["entries"]
    for imported in range(0 if root in PROTOTYPES else 1 + int(row["imported"])):
        selected = [
            item
            for item in published
            if item["origin_scope"].startswith("import-") == imported
        ]
        (source,) = [
            e
            for e in selected
            if e["kind"] == "note" and e["phase"] == "hypothesis" and e["session"] == 1
        ]
        (analysis,) = [
            e for e in selected if e["kind"] == "observation" and e["phase"] == "code"
        ]
        (revision,) = [
            e for e in selected if e["kind"] == "note" and e["phase"] == "code"
        ]
        require(
            source["ref"] in analysis["dependencies"]
            and not analysis["missing_dependencies"]
            and revision["supersedes_ref"] == source["ref"],
            "lost handoff in closed session",
        )
    export = submitted(log, row["problem"], before, metrics) if formal else None
    return {
        "slot": ref,
        "initial_files": len(before),
        "scripted_turns": len(log.turns),
        "measured": len(items),
        "notes": dict(notes),
        "export": export,
    }


def rehearsal(root, formal):
    selected = (1, 4) if formal else tuple(range(1, 13))
    disclosure = projected(root, "rehearsal")
    report = custody.audit_script(root, selected, formal=formal)
    require(
        [
            row["sequence"]
            for row in plan(root)["sequential_runs"]
            if Path(row["campaign_dir"]).exists()
        ]
        == list(selected),
        "wrong rehearsal scope",
    )
    evidence = [
        scripted(root, row, formal)
        for row in plan(root)["sequential_runs"]
        if row["sequence"] in selected
    ]
    return dict(
        **disclosure,
        audited=counts(report),
        scripts=evidence,
        confirmation=False,
        provider_calls=0,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["pilot"]:
        output = projected(ROOT, "pilot")
    else:
        require(len(sys.argv) == 2, "expected rehearsal folder name or pilot")
        output = rehearsal(CHECK / sys.argv[1], sys.argv[1].startswith("formal"))
    print(json.dumps(output, indent=2))
