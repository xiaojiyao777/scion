"""Offline I9e cross-check of retained public evidence. Never grants admission."""

import argparse
import json
import math
import re
import stat
from base64 import b64encode
from collections import Counter
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import yaml
from scion.config.problem import ProtocolConfig, SeedLedgerConfig, SplitManifest
from scion.core.models import ExperimentStage
from scion.core.public_refs import public_case_ref
from scion.problem.spec import ProblemSpecV1
from scion.problems.cvrp.adapter import CvrpAdapter
from scion.problems.warehouse_delivery.adapter import WarehouseDeliveryAdapter
from scion.protocol.experiment.selection import (
    SeedLedger,
    SplitManager,
    select_cases,
    select_seeds,
)
from scion.verification.candidate_canary import SHARED_CANARY_SEED

PROBLEMS = {"cvrp": CvrpAdapter, "warehouse_delivery": WarehouseDeliveryAdapter}
# Independent roster from test_formal_routes.py. Never discover slots from disk.
I9 = (
    ("test_cli_False_None_0", "cvrp", "cli"),
    ("test_cli_True_None_0", "warehouse_delivery", "cli"),
    ("test_fixed_False_0", "cvrp", "fixed"),
    ("test_fixed_True_0", "warehouse_delivery", "fixed"),
    ("test_materials_and_feedback_wi0", "cvrp", "materials"),
    ("test_materials_and_feedback_wi1", "warehouse_delivery", "materials"),
)
INVALID = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    OverflowError,
    RecursionError,
    yaml.YAMLError,
)
MIB = 1024**2


def require(condition):
    if not condition:
        raise ValueError("inconsistent evidence")


def child(root, name):
    path = root / name
    require(path.is_relative_to(root) and ".." not in path.parts)
    require(not path.is_symlink() and not any(p.is_symlink() for p in path.parents))
    return path


def raw(path):
    child(path.parent, path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return path.read_bytes()


def unique(items):
    require(len(items) == len(dict(items)))
    return dict(items)


def read(path):
    return json.loads(raw(path), object_pairs_hook=unique, parse_constant=lambda _: require(False))


def files(root):
    child(root.parent, root)
    require(root.is_dir())
    for item in sorted(root.iterdir()):
        require(not item.is_symlink())
        if item.is_dir():
            if item.name != "__pycache__":
                yield from files(item)
        else:
            require(item.is_file() and item.stat().st_nlink == 1)
            yield item


@dataclass
class Plan:
    root: Path
    tree: Path
    output: Path
    config: Path
    problem: str
    route: str
    seconds: int
    disposition: dict | None = None
    imported: Path | None = None

    @property
    def fixed(self):
        return self.route == "fixed"

    @property
    def pilot(self):
        return self.route == "p6"

    def case(self, name, tree=None):
        # Only study-owned relative inputs or the explicitly planned external root.
        if Path(name).is_absolute():
            require(self.pilot)
            return child(self.config / "formal-data", name)
        return child(tree or self.tree, name)


def planned(plan, counts):
    spec = ProblemSpecV1.model_validate(yaml.safe_load(raw(plan.tree.parent / "problem-v1.yaml")))
    require(spec.id == plan.problem and spec.root_dir == str(plan.tree))
    # Use known problem declarations. Never dynamically import an evidence path.
    solver = PROBLEMS[spec.id](spec).formal_solver_spec()
    config = "open-protocol.yaml" if plan.pilot else "protocol.yaml"
    protocol = ProtocolConfig.model_validate(yaml.safe_load(raw(plan.config / config)))
    split = SplitManifest.model_validate(yaml.safe_load(raw(plan.config / "split.yaml")))
    seeds = SeedLedgerConfig.model_validate(yaml.safe_load(raw(plan.config / "seeds.yaml")))
    if plan.pilot:
        size = (
            ((6, 8), (6, 4), (12, 4), (1, 1)) if spec.id == "cvrp" else ((17, 2), (10, 3), (17, 3), (3, 1))
        )
        for stage, dims in zip(("screening", "validation", "frozen", "canary"), size, strict=True):
            require((len(getattr(split, stage)), len(getattr(seeds, stage))) == dims)
        require(split.safe_data_roots == [str(plan.config / "formal-data")])
    elif plan.fixed:
        retained = yaml.safe_load(raw(plan.config / "retained_split.yaml"))
        retained_seeds = yaml.safe_load(raw(plan.config / "retained_seeds.yaml"))
        require(retained["frozen"] == ["data/r.json"] and retained_seeds["frozen"] == [6])
        require(raw(plan.case("data/r.json")) == raw(plan.root / "development.json"))
        counts["retained_unopened"] += 1
    if not plan.pilot:
        require(split.canary == ["data/c.json"] and seeds.canary == [5])
        require(split.screening == ["data/s0.json", "data/s1.json"] and seeds.screening == [1, 2])
        require(split.validation == ["data/v.json"] and split.frozen == ["data/f.json"])
        require(seeds.validation == [3] and seeds.frozen == [4])
    declared = set()
    for stage in ("canary", "screening", "validation", "frozen"):
        cases, grid = getattr(split, stage), getattr(seeds, stage)
        require(cases and grid and len(cases) == len(set(cases)) and len(grid) == len(set(grid)))
        for name in cases:
            path = plan.case(name)
            data = raw(path)
            require(data and path.suffix.lower() in solver.case_suffixes)
            if not plan.pilot:
                require(data == raw(plan.root / "development.json"))
            declared.add(path)
            counts["split_cases"] += 1
    if plan.pilot:
        for path in files(plan.config / "formal-data"):
            if path not in declared:
                counts["outside_split"] += 1
    if not plan.fixed:
        for name in (spec.unit_test_path, spec.regression_test_path):
            require(raw(child(plan.tree, name)))
            counts["suite_files"] += 1
        for name in solver.regression_test_support:
            data = raw(child(plan.tree, name))
            require(data and (plan.pilot or data == raw(plan.root / "development.json")))
            counts["regression_inputs"] += 1
        require(raw(child(plan.tree, spec.canary_case_path)))
        for name in spec.development_regression_test_support_paths:
            require(raw(child(plan.tree, name)))
            counts["development_inputs"] += 1
    return spec, solver, protocol, split, seeds


def work_files(path, solver):
    expected = []
    for name in (*solver.workspace_paths, *solver.optional_workspace_paths):
        item = child(path, name)
        if name in solver.optional_workspace_paths and not item.exists():
            continue
        if item.suffix:
            raw(item)
            expected.append(name)
        else:
            members = list(files(item))
            require(members and all(f.suffix == ".py" for f in members))
            expected.extend(str(f.relative_to(path)) for f in members)
    return expected


def stage_files(plan, counts):
    """Separate V8 diagnostics without inferring any solver use from them."""
    root = child(plan.output, "metrics")
    paths = []
    for path in sorted(root.iterdir()) if root.exists() else ():
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        if not plan.fixed and re.fullmatch(r"v8_failure_[0-9]+[.]json", path.name):
            diagnostic = read(path)
            require(isinstance(diagnostic["error"], str) and diagnostic["error"])
            require(
                set(diagnostic)
                <= {
                    "error",
                    "comparison_mode",
                    "selected_surface",
                    "run",
                    "detail_omitted",
                    "diff_keys",
                    "run1_signature_digest",
                    "run2_signature_digest",
                    "run1_objective_digest",
                    "run2_objective_digest",
                }
            )
            counts["v8_diagnostics"] += 1
        else:
            require(path.suffix == ".json")
            paths.append(path)
    return paths


def metric(plan, protocol_result, paths):
    require(len(paths) == 1)
    require(plan.output / protocol_result["raw_metrics_ref"] == paths[0])
    m = read(paths[0])
    for key in ("seed_set", "stage", "gate_outcome", "reason_codes"):
        require(m[key] == protocol_result[key])
    # Native campaign summaries project absolute cases to public names.
    for name in m["case_ids"]:
        plan.case(name)
    projected = [public_case_ref(name, base_dir=plan.output) for name in m["case_ids"]]
    require(protocol_result["case_ids"] == (m["case_ids"] if plan.fixed else projected))
    stats = protocol_result["stats"] if plan.fixed else protocol_result
    for key in ("attempted_pairs", "valid_pairs", "failed_pairs"):
        require(m[key] == stats[key])
    require(m["stage"] == "screening" and m["complete"] is True and not m["failures"])
    return m


def source_trees(plan, roots, counts, step=None):
    """Cross-check retained terminal trees separately from per-invocation manifests."""
    baseline = plan.tree
    candidate = roots["candidate"]
    expected = plan.root / "candidate" if plan.fixed else baseline
    changed = set() if step is None else set(step["changed_files"])
    for source, target in ((baseline, roots["champion"]), (expected, candidate)):
        names = {f.relative_to(source).as_posix() for f in files(source)}
        actual = {f.relative_to(target).as_posix() for f in files(target)}
        differences = names.symmetric_difference(actual)
        for name in names.intersection(actual):
            if raw(source / name) != raw(target / name):
                differences.add(name)
        require(differences == (changed if target == candidate else set()))
        counts["tree_files"] += len(actual)
    if not plan.fixed:
        history = [
            json.loads(line, object_pairs_hook=unique)
            for line in raw(plan.output / "research_history.jsonl").splitlines()
        ]
        evaluated = [h for h in history if h["outcome"]["outcome"] == "evaluated"]
        require(len(evaluated) == 1 and evaluated[0]["problem_id"] == plan.problem)
        patches = evaluated[0]["patch"]["changes"]
        require({item["file_path"] for item in patches} == (changed - {"registry.yaml"}))
        for item in patches:
            require(raw(child(candidate, item["file_path"])) == item["source"].encode())


def terminal(plan, counts, gaps):
    out = plan.output
    paths = stage_files(plan, counts)
    if counts["v8_diagnostics"]:
        gaps.add("v8_failure_recorded")
    if plan.fixed:
        before, end = read(out / "input.json"), read(out / "terminal.json")
        require(before["isolate_formal"] is True and before["provider_calls"] == 0)
        require(before["resources"]["fallback_time_limit_sec"] == plan.seconds)
        require(end["canary"]["passed"] is True and len(end["stages"]) == 1)
        require(end["status"] == "completed" and end["terminal_type"] == "NOT_CONFIRMED")
        step = end["stages"][0]
        require(
            step["decision"] == "continue_explore"
            and step["name"] == end["stop_stage"] == "expanded_screening"
        )
        require(step["protocol"]["gate_outcome"] == "fail")
        roots = {
            "champion": out / "input_snapshots/baseline",
            "candidate": out / "input_snapshots/candidate",
        }
        require(str(roots["candidate"]) == before["candidate_source"])
        require(str(roots["champion"]) == before["baseline_source"])
        source_trees(plan, roots, counts)
        return metric(plan, step["protocol"], paths), roots, before["action"], before["selected_surface"]
    summary = read(out / "campaign_summary.json")
    status = read(out / "status.json")
    result = status["run_result"]
    require(
        result == summary["run_result"]
        and result["evaluated_rounds"] == summary["n_experiments"] == status["n_experiments"]
    )
    require(result["scheduled_calls"] == len(summary["steps"]) == summary["n_steps"])
    if result["status"] != "completed":
        gaps.add("stopped")
        if result["last_execution_outcome"]["outcome"] == "blocked_infra":
            counts["blocked_infra"] += 1
    if not result["evaluated_rounds"]:
        gaps.add("no_screen")
    if plan.pilot:
        require(
            summary["proposal_runtime"]["provider_calls"] == status["proposal_runtime"]["provider_calls"]
        )
        require(
            status["proposal_runtime"]["provider_calls"]["budget_admitted"]
            == plan.disposition["costs"]["physical_calls"]
        )
        require(result["run_intent"] == "investigation" and result["formal_stage_limit"] == 1)
        if result["status"] == "completed":
            expected_status = "evaluated" if result["evaluated_rounds"] else "research_concluded"
            require(plan.disposition["disposition"] == expected_status)
            require(
                result["stop_reason"]
                == ("formal_stage_limit_reached" if result["evaluated_rounds"] else "research_concluded")
            )
            if not result["evaluated_rounds"]:
                conclusion = child(
                    out / "public_research/materials", out / "public_research" / result["conclusion_ref"]
                )
                require(read(conclusion)["operation"] == "research_conclusion")
        require(result["evaluated_rounds"] == plan.disposition["costs"]["formal_evaluated_rounds"])
    if plan.route == "materials":
        require(result["status"] == "stopped" and result["stop_reason"] == "execution_blocked_infra")
        require(result["last_execution_outcome"]["reason_code"] == "PROVIDER_CALL_BLOCKED_INFRA")
        require(result["requested_rounds"] == 4 and result["scheduled_calls"] == 2)
    elif plan.route == "cli":
        require(result["status"] == "completed" and result["requested_rounds"] == 1)
    if not result["evaluated_rounds"]:
        require(
            not paths and result["protocol_stage_counts"] == {"screening": 0, "validation": 0, "frozen": 0}
        )
        return None
    require(result["protocol_stage_counts"] == {"screening": 1, "validation": 0, "frozen": 0})
    steps = [s for s in summary["steps"] if s["execution_outcome"]["outcome"] == "evaluated"]
    require(len(steps) == 1 and result["evaluated_rounds"] == 1)
    step = steps[0]
    require(step["verification_passed"] is True and step["canary_result"]["passed"] is True)
    require(step["contract_passed"] is True and step["base_champion_version"] == 1)
    branch = [b for b in status["branches"] if b["id"] == step["branch_id"]]
    require(len(branch) == 1)
    candidate = child(out / "candidate_workspaces", out / branch[0]["source_tree"])
    roots = {"champion": out / "champions/champion_v1", "candidate": candidate}
    require(summary["champion_source_tree"] == "champions/champion_v1")
    source_trees(plan, roots, counts, step)
    h = step["hypothesis"]
    return metric(plan, step["protocol_result"], paths), roots, h["action"], h["change_locus"]


@dataclass(frozen=True)
class Use:
    stage: str
    side: str
    workspace: Path
    case: Path
    reference: Path
    seed: int
    seconds: int
    surface: str
    elapsed_ms: int | None = None


def expected(plan, inputs, result, counts):
    spec, _solver, protocol, split, seeds = inputs
    m, roots, action, surface = result
    require(m["solver_workdirs"] == {k: str(v) for k, v in roots.items()})
    require(surface and m["selected_surface"] == surface)
    require(action in ("modify", "create_new"))
    if not plan.pilot:
        require(surface == ("solver_design" if plan.problem == "cvrp" else "vehicle_level"))
    stage = ExperimentStage.SCREENING
    cases = select_cases(
        config=protocol,
        split_manager=SplitManager(split),
        stage=stage,
        hypothesis_action=action,
        expand_round=int(plan.fixed),
    )
    grid = select_seeds(config=protocol, seed_ledger=SeedLedger(seeds), stage=stage, expanded=plan.fixed)
    require(m["case_ids"] == cases and m["seed_set"] == grid)
    require(
        m["total_pairs"]
        == m["attempted_pairs"]
        == m["valid_pairs"]
        == len(m["pairs"])
        == len(cases) * len(grid)
        > 0
        and m["failed_pairs"] == 0
    )
    resolved = m["case_path_resolution"]
    require(resolved["strict"] is True and set(resolved["cases"]) == set(cases))
    if not plan.fixed:
        path = child(plan.tree, spec.canary_case_path)
        for _ in range(2):
            yield Use(
                "verification",
                "candidate",
                roots["candidate"],
                path,
                path,
                SHARED_CANARY_SEED,
                plan.seconds,
                surface,
            )
    else:
        details = read(plan.output / "terminal.json")["canary"]["details"]
        require(details["case_ids"] == split.canary and details["seed_set"] == seeds.canary)
        require(details["total_pairs"] == details["attempted_pairs"] == 1 and details["passed"] is True)
    for name, seed in product(split.canary, seeds.canary):
        limit = protocol.runtime.time_limits.resolve(
            stage="canary", case_path=name, fallback_time_limit_sec=plan.seconds
        )
        for side in ("candidate", "champion"):
            yield Use(
                "canary",
                side,
                roots[side],
                plan.case(name, roots[side]),
                plan.case(name),
                seed,
                limit,
                surface,
            )
    for pair, (name, seed) in zip(m["pairs"], product(cases, grid), strict=True):
        limit = protocol.runtime.time_limits.resolve(
            stage="screening", case_path=name, fallback_time_limit_sec=plan.seconds
        )
        require((pair["case"], pair["seed"], pair["time_limit_sec"]) == (name, seed, limit))
        order = "AB"
        if plan.fixed:
            pe = pair["paired_execution"]
            i, j = split.screening.index(name), seeds.screening.index(seed)
            require((pe["block_ordinal"], pe["case_ordinal"], pe["seed_ordinal"]) == (0, i, j))
            order = "BA" if (i + j) % 2 else "AB"
            require(pe["scheduled_order"] == pe["actual_order"] == order)
        counts["screen_pairs"] += 1
        for label in order:
            side = {"A": "champion", "B": "candidate"}[label]
            path = plan.case(name, roots[side])
            absolute = Path(name).is_absolute()
            detail = resolved["cases"][name][side]
            require(
                detail
                == {
                    "original": name,
                    "resolved": str(path),
                    "safe": True,
                    "matched_root": str(plan.config / "formal-data" if absolute else roots[side]),
                    "status": "resolved_safe_data_root" if absolute else "resolved_workspace",
                    "source": "absolute" if absolute else "workspace",
                }
            )
            elapsed = pair[f"{side}_elapsed_ms"]
            if plan.fixed:
                require(pe[label]["success"] is True and pe[label]["elapsed_ms"] == elapsed)
            yield Use("screening", side, roots[side], path, plan.case(name), seed, limit, surface, elapsed)


def metering(value, seconds, elapsed_ms):
    limits = value["limits"]
    guard = seconds + 15
    require(value["started"] is True and value["dispatched"] is True)
    require(value["status"] == "completed" and value["reason_code"] == "COMPLETED")
    require(
        type(value["returncode"]) is int and value["returncode"] == 0 and value["error_category"] is None
    )
    require(0 < limits["wall_seconds"] <= guard and limits["cpu_seconds"] == guard + 10)
    require(
        limits["memory_bytes"] == 4096 * MIB
        and limits["output_bytes"] == 16 * MIB
        and limits["scratch_bytes"] == 32 * MIB
    )
    for key, budget in (
        ("wall_seconds", "wall_seconds"),
        ("cpu_seconds", "cpu_seconds"),
        ("peak_memory_bytes", "memory_bytes"),
        ("captured_bytes", "output_bytes"),
    ):
        amount = value[key]
        require(type(amount) in (int, float) and math.isfinite(amount) and 0 < amount <= limits[budget])
    total = value["total_wall_seconds"]
    require(type(total) in (int, float) and value["wall_seconds"] <= total <= guard)
    if elapsed_ms is not None:
        require(
            type(elapsed_ms) is int and int(value["wall_seconds"] * 1000) <= elapsed_ms <= int(total * 1000)
        )


def check_record(folder, use, solver, counts):
    req = read(folder / "request.json")
    registry = use.workspace / "registry.yaml"
    omit = use.stage == "verification" and not registry.exists()
    require(type(req["seed"]) is int and type(req["time_limit_sec"]) is int)
    require(
        req
        == {
            "workspace": str(use.workspace),
            "instance": str(use.case),
            "seed": use.seed,
            "time_limit_sec": use.seconds,
            "registry": "" if omit else str(registry),
            "selected_surface": use.surface,
        }
    )
    name = "case" + use.case.suffix.lower()
    require({x.name for x in folder.iterdir()} == {name, "request.json", "files.json", "result.json"})
    require(raw(folder / name) == raw(use.case) == raw(use.reference))
    require(read(folder / "files.json") == work_files(use.workspace, solver))
    counts["originals"] += 1
    result = read(folder / "result.json")
    metering(result, use.seconds, use.elapsed_ms)
    counts["cpu_seconds"] += result["cpu_seconds"]
    counts["wall_seconds"] += result["total_wall_seconds"]
    counts["captured_bytes"] += result["captured_bytes"]
    counts["peak_memory_bytes"] = max(counts["peak_memory_bytes"], result["peak_memory_bytes"])
    counts[use.stage + "_checked"] += 1


def records(plan, uses, solver, counts, gaps):
    root = child(plan.output, "formal_execution")
    names = {p.name for p in root.iterdir()} if root.is_dir() else set()
    if plan.route == "materials":
        marker = "I9_evaluator_private_output"
        names.discard(marker)
        require(raw(root / marker) == marker.encode())
    expected_names = {f"execution-{n:06}" for n in range(1, len(uses) + 1)}
    counts.update(
        records=len(names),
        expected=len(uses),
        missing=len(expected_names - names),
        unexpected=len(names - expected_names),
    )
    for name in sorted(names):
        try:
            folder = child(root, name)
            result = read(folder / "result.json")
            state = result["status"]
            require(state in ("completed", "solver_failure", "blocked_infra", "interrupted"))
            counts["recorded_" + state] += 1
            if result.get("dispatched") is True:
                counts["dispatched"] += 1
            if result["started"] is True:
                counts["started"] += 1
            for item in folder.iterdir():
                if item.name in ("case.vrp", "case.json") and item.lstat().st_mode & 0o200:
                    counts["owner_writable_cases"] += 1
        except INVALID:
            gaps.add("unreadable_result")
    if names != expected_names:
        gaps.add("execution_inventory")
    failures = []
    for ordinal, use in enumerate(uses, 1):
        try:
            folder = child(root, f"execution-{ordinal:06}")
            check_record(folder, use, solver, counts)
        except INVALID:
            failures.append(ordinal)
            gaps.add("execution_mismatch")
    if plan.fixed:
        counters = read(plan.output / "terminal.json")["counters"]
        require(
            counters
            == {
                "solver_subprocesses": len(uses),
                "nominal_subject_seconds": sum(u.seconds for u in uses),
                "guarded_subject_seconds": sum(u.seconds + 15 for u in uses),
            }
        )
    return failures


def visible(data, output):
    for term in ("I9_evaluator_private_output", "formal_execution/", "execution-000001", str(output)):
        require(term.encode() not in data)


def continuity(plan, public, counts):
    folder = child(public, "continuity")
    entries = read(folder / "index.json")["entries"]
    refs = {e["ref"] for e in entries}
    require(
        len(refs) == len(entries) and refs == {str(x.relative_to(folder)) for x in files(folder / "files")}
    )
    imported = set()
    for e in entries:
        require(e["availability"] == "available" and not e["missing_dependencies"])
        require(set(e.get("dependencies", [])) <= refs)
        origin = e["reference_origins"][-1]
        scope = origin["scope"]
        if scope.startswith("retained-"):
            source = child(public / "retained_sources", scope) / "projection"
        elif scope.startswith("import-"):
            require(plan.pilot and scope == "import-000001" and plan.imported is not None)
            source = plan.imported
            imported.add(origin["ref"])
        else:
            require(scope.startswith("session-"))
            source = public
        data = raw(child(folder, e["ref"]))
        require(len(data) == e["bytes"] and data == raw(child(source, origin["ref"])))
        visible(data, plan.output)
        counts["continuity_copies"] += 1
    if plan.imported is not None:
        require(imported == {e["ref"] for e in read(plan.imported / "index.json")["entries"]})
        counts["imports_checked"] += len(imported)


def traces(plan, counts, gaps):
    out = plan.output
    if plan.route == "materials":
        gaps.add("script_turns_not_archived")
    else:
        kinds = []
        for path in files(child(out, "llm_traces")):
            trace = read(path)
            kinds.append(trace["request_kind"])
            visible(json.dumps([trace["structured_context"], trace["user_prompt"]]).encode(), out)
            counts["traces_checked"] += 1
        if not plan.pilot:
            require(kinds == ["hypothesis", "code"])
            return
        require(len(kinds) == plan.disposition["costs"]["physical_calls"])


def materials(plan, counts, gaps):
    out = plan.output
    p = child(out, "public_research")
    sessions = sorted(p.glob("session-*-index.json"))
    require(sessions and not (p / "material_failure.json").exists())
    for s in sessions:
        index = read(s)
        for entry in index["entries"]:
            require(entry.get("availability", "available") == "available")
            data = raw(child(p, entry["ref"]))
            require(len(data) == entry["bytes"])
            visible(data, out)
            counts["indexed_refs"] += 1
    for folder in sorted(p.glob("handoff-*")):
        for entry in read(folder / "index.json"):
            data = raw(child(p, entry["ref"]))
            require(len(data) == entry["bytes"] and data == raw(child(p, entry["origin_ref"])))
            counts["handoff_copies"] += 1
    for f in files(child(p, "materials")):
        if f.suffix == ".input":
            require(raw(f))
            counts["public_inputs"] += 1
    if plan.pilot:
        for n, file in enumerate(sorted((plan.tree / "data/research").iterdir()), 1):
            require(raw(file) == raw(p / f"materials/{n:06}.input"))
            counts["assigned_copies"] += 1
    observations = sorted(p.glob("observation-*"))
    for folder in observations:
        record = read(folder / "record.json")
        public = read(folder / "public.json")
        request = read(folder / "public_request.json")
        for key in ("mode", "execution", "capture", "reason_code", "data"):
            require(record[key] == public[key])
        require(record["mode"] == request["mode"])
        for label, usage in record["usage"].items():
            if label == "total_wall_seconds":
                continue
            require(label in {"subject", "checker", "analysis"})
            if usage["started"] is True:
                counts["started_" + label] += 1
        for ref in public["output_refs"]:
            raw(child(folder, p / ref))
        if (
            record["execution"] != "completed"
            or record["capture"] != "complete"
            or record["reason_code"] != "COMPLETED"
        ):
            gaps.add("public_observation_incomplete")
        if plan.pilot:
            for name in (plan.tree / "data/research").iterdir():
                require(raw(folder / "public/data/research" / name.name) == raw(name))
                counts["observation_fixture_copies"] += 1
        if request["mode"] == "subject_run":
            source = child(p, request["input_ref"])
            instance = read(source)
            actual = read(folder / "input/request.json")
            require(actual["seed"] == request["seed"] and actual["public_args"] == request["public_args"])
            require(instance == actual["instance"] == read(folder / "input/instance.json"))
            if "checker" in record["usage"]:
                require(instance == read(folder / "checker_input/request.json")["instance"])
            if record["data"] == "valid":
                require(record["usage"]["checker"]["started"] is True)
                counts["public_subjects"] += 1
            else:
                gaps.add("public_observation_incomplete")
        else:
            require(request["mode"] == "analysis")
            require(raw(child(p, request["script_ref"])) == raw(folder / "input/analysis.py"))
            encoded = {
                ref: {"encoding": "base64", "data": b64encode(raw(child(p, ref))).decode()}
                for ref in request["input_refs"]
            }
            require(
                encoded
                == read(folder / "input/instance.json")
                == read(folder / "input/request.json")["instance"]
            )
            counts["analysis_inputs"] += len(request["input_refs"])
            counts["handoff_analysis_inputs"] += sum(
                ref.startswith("handoff-") for ref in request["input_refs"]
            )
            counts["public_analyses"] += 1
    for f in p.glob("private-development-tests/*/*/host_checks/tree/data/*.json"):
        original = child(plan.tree / "data", f.name)
        require(raw(f) == raw(original))
        counts["development_copies"] += 1
    if plan.route == "materials":
        require(len(sessions) == len(observations) == counts["public_subjects"] == 3)
        require(counts["handoff_copies"] == counts["public_inputs"] == 1)
        require(len(list(p.glob("development-tests/*/*/result.json"))) == 2)
        require(counts["development_copies"] == 2)
    for key in ("subject", "checker", "analysis"):
        usage = read(sessions[-1])["usage"]
        field = "started_analyses" if key == "analysis" else "started_" + key + "s"
        require(usage[field] == counts["started_" + key])
    continuity(plan, p, counts)


def slot(plan):
    counts, gaps, issues = Counter(), set(), set()
    failures = []
    inputs = None
    try:
        inputs = planned(plan, counts)
    except INVALID:
        issues.add("plan_or_support")
    if plan.disposition and plan.disposition.get("disposition") == "not_run":
        gaps.add("not_run")
        if (
            plan.output.exists()
            or plan.disposition.get("terminal_ref")
            or plan.disposition.get("trace_refs")
        ):
            issues.add("unexpected_output")
    else:
        uses = []
        try:
            result = terminal(plan, counts, gaps)
            if inputs and result:
                uses = list(expected(plan, inputs, result, counts))
        except INVALID:
            issues.add("terminal_or_metrics")
        try:
            failures = records(plan, uses, inputs[1] if inputs else None, counts, issues)
        except INVALID:
            issues.add("record_inventory")
        if not plan.fixed:
            try:
                traces(plan, counts, gaps)
            except INVALID:
                issues.add("materials_or_projection")
        if plan.pilot or plan.route == "materials":
            try:
                materials(plan, counts, gaps)
            except INVALID:
                issues.add("materials_or_projection")
        try:
            path = child(plan.output, "formal_execution")
            if path.is_dir() and plan.tree.stat().st_uid == path.stat().st_uid:
                counts["shared_owner"] = 1
                gaps.add("same_owner")
            if path.is_dir():
                if any(x.stat().st_mode & 0o222 for x in files(path)):
                    gaps.add("writable_records")
                if path.stat().st_mode & 0o077 or any(x.stat().st_mode & 0o077 for x in files(path)):
                    gaps.add("group_or_other_bits")
        except INVALID:
            issues.add("permission_evidence")
    if not plan.fixed and not ({"no_screen", "not_run"} & gaps):
        gaps.add("per_suite_mounts_unrecorded")
    return {
        "counts": dict(counts),
        "issues": sorted(issues),
        "gaps": sorted(gaps),
        "failed_ordinals": failures,
    }


def report(rows, issues=()):
    return {
        "slots": rows,
        "issues": list(issues),
        "custody": "unverified",
        "admission": False,
        "missing": ["independent_roles", "access_timeline", "disclosure_history"],
        "effect": "untested",
    }


def rehearsal(root):
    root = Path(root).absolute()
    return report(
        [
            slot(
                Plan(
                    root / name,
                    root / name / "algorithm",
                    root / name / ("funnel" if route == "fixed" else "campaign"),
                    root / name,
                    problem,
                    route,
                    1,
                )
            )
            for name, problem, route in I9
        ]
    )


# Fixed presentation order from the twelve-slot diagnostic, independent of results.
BLOCKS = ("cv1", "wh1", "cv2", "wh2")


def allocation(root, n, row):
    block = BLOCKS[(n - 1) // 3]
    roles = ("prior", "with", "empty") if block in ("cv1", "wh2") else ("prior", "empty", "with")
    role = roles[(n - 1) % 3]
    condition = "prior" if role == "prior" else "current"
    ref = f"slot-{n:02}"
    require(
        (row["sequence"], row["run_ref"], row["pair"], row["role"], row["condition"])
        == (n, ref, block, role, condition)
    )
    problem = "cvrp" if block.startswith("cv") else "warehouse"
    require(row["problem"] == problem and row["imported"] is (role == "with"))
    tree = child(root, f"fixtures/{block}/{condition}/tree")
    output = child(root, f"runs/{ref}")
    config = child(root, f"inputs/{problem}")
    prior = n - (n - 1) % 3
    library = root / f"runs/slot-{prior:02}/public_research/continuity" if role == "with" else None
    require(row["initial_tree_ref"] == str(tree) and row["campaign_dir"] == str(output))
    require(row["previous_library"] == (str(library) if library else None))
    argv = row["argv"]
    require(argv[-2:] == ["--isolate-formal", "--stop-on-proxy-unavailable"])
    require(
        argv.count("--isolate-formal") == 1 and argv.count("--research-materials") == int(bool(library))
    )
    opts = {
        "--problem": tree.parent / "problem-v1.yaml",
        "--source-tree": tree,
        "--campaign-dir": output,
        "--protocol": config / "open-protocol.yaml",
        "--split": config / "split.yaml",
        "--seeds": config / "seeds.yaml",
        "--research-input": root / "questions" / (ref + ".json"),
        "--formal-stage-limit": 1,
        "--time-limit-sec": 5,
    }
    if library:
        opts["--research-materials"] = library
    for key, value in opts.items():
        require(argv.count(key) == 1 and argv[argv.index(key) + 1] == str(value))
    require(read(opts["--research-input"]) == {"current_question": row["question"], "observations": []})
    require(row["environment"]["SCION_PROBLEM_DATA_ROOT"] == str(config / "formal-data"))
    return Plan(
        root,
        tree,
        output,
        config,
        "cvrp" if problem == "cvrp" else "warehouse_delivery",
        "p6",
        5,
        imported=library,
    )


def planned_orders(plan, spec, counts):
    prior = plan.tree.parent.name == "prior"
    adapter = "OrderAdapter" if prior else "OrderSetAdapter"
    require(spec.adapter.import_path == f"scion.problems.{spec.id}.research_orders:{adapter}")
    provider = PROBLEMS[spec.id](spec).public_observation_provider()
    names = {f"{i:02}.json" for i in range(1, 2 if prior else 5)}
    directory = child(plan.tree, "data/research")
    require({p.name for p in directory.iterdir()} == names)
    for name in sorted(names):
        provider.validate_input(read(directory / name))
        counts["assigned_public_inputs"] += 1
    require(counts["split_cases"] == (25 if spec.id == "cvrp" else 47) and not counts["outside_split"])
    counts["test_canary"] = 1
    counts["tree_input_files"] = sum(
        p.suffix.lower() in {".json", ".vrp"} for p in files(plan.tree / "data")
    )
    counts["planned_imports"] = int(plan.imported is not None)
    counts["not_allocated_confirmation"] = 1


def audit_plan(root, plan=None):
    root = Path(root).absolute()
    try:
        if plan is None:
            plan = read(root / "run-plan.json")
        rows = plan["sequential_runs"]
        require(len(rows) == 12)
        rules = plan["rules"]
        require(rules["p7_nominations"] == 0 and rules["independent_confirmations"] == 0)
    except INVALID:
        return report([], ["allocation"])
    slots = []
    for n, row in enumerate(rows, 1):
        counts, issues = Counter(), []
        try:
            p = allocation(root, n, row)
            spec, *_ = planned(p, counts)
            planned_orders(p, spec, counts)
        except INVALID:
            issues.append("plan_or_support")
        slots.append({"counts": dict(counts), "issues": issues})
    return report(slots, ["plan_incomplete"] if any(s["issues"] for s in slots) else [])


def audit_pilot(root):
    root = Path(root).absolute()
    view = audit_plan(root)
    if view["issues"]:
        return view
    try:
        rows = read(root / "run-plan.json")["sequential_runs"]
        logs = child(root, "operator/execution")
        require(not (logs / "active-slot.json").exists())
        end = read(logs / "batch-terminal.json")
        dispositions = read(logs / "results.json")["dispositions"]
        require([d["run_ref"] for d in dispositions] == [r["run_ref"] for r in rows])
        counts = Counter(d["disposition"] for d in dispositions)
        active = [d for d in dispositions if d["disposition"] != "not_run"]
        require(counts == end["dispositions"] and len(active) == end["started"])
        require(active == dispositions[: len(active)] and end["status"] in ("complete", "incomplete"))
    except INVALID:
        return report(view["slots"], ["batch_terminal"])
    outputs = []
    for n, (row, d) in enumerate(zip(rows, dispositions, strict=True), 1):
        p = allocation(root, n, row)
        p.disposition = d
        checked = slot(p)
        checked["counts"] = {**view["slots"][n - 1]["counts"], **checked["counts"]}
        outputs.append(checked)
    return report(
        outputs, [] if end["status"] == "complete" and len(active) == 12 else ["incomplete_batch"]
    )


def scripted_evidence(plan, folder, counts, formal):
    accounting = read(folder / "accounting.json")
    require(accounting["stop"] is None and accounting["account"] == plan.disposition)
    require(plan.disposition["run_ref"] == plan.output.name)
    if formal:
        require(plan.disposition["disposition"] == "evaluated" and counts["screen_pairs"] > 0)
        require(counts["development_copies"] == 1)
    recorded = read(folder / "observations.json")
    require(recorded["slot"] == plan.output.name)
    require(recorded["stop"] == ("formal_stage_limit_reached" if formal else "research_concluded"))
    require(recorded["orders"] == counts["assigned_copies"] == counts.get("started_subject", 0))
    require(recorded["imported"] == counts.get("imports_checked", 0))
    require(recorded["dispatches"] == 0 and (formal or counts["records"] == 0))
    require(recorded["scripted_turns"] == counts["traces_checked"])
    require(len(recorded["checks"]) == recorded["orders"])
    subjects = [
        p
        for p in sorted((plan.output / "public_research").glob("observation-*"))
        if read(p / "record.json")["mode"] == "subject_run"
    ]
    for n, (outcome, observation) in enumerate(zip(recorded["checks"], subjects, strict=True), 1):
        request = read(observation / "public_request.json")
        require(request["input_ref"] == f"materials/{n:06}.input" and request["seed"] == 29)
        if outcome == "subject_error":
            require(read(observation / "record.json")["reason_code"] == "SUBJECT_ERROR")
        else:
            require(read(observation / "checker.result")["feasibility"] == outcome)
    for n, path in enumerate(files(plan.output / "llm_traces"), 1):
        trace = read(path)
        phase = {"hypothesis_research_turn": "hypothesis", "code_research_turn": "code"}[
            trace["request_kind"]
        ]
        snapshot = read(folder / f"{n:02}-{phase}.json")
        require(trace["ok"] is True and trace["structured_context"] == snapshot["context"])
        require(trace["user_prompt"] == snapshot["prompt"])
        require(trace["system_blocks"] == snapshot["system"])
        require(trace["tool_name"] == snapshot["tool"]["name"])
        require(trace["tool_schema"] == snapshot["tool"]["input_schema"])
        require(trace["response"] == read(folder / f"{n:02}-action.json"))
        counts["script_copies"] = n


def audit_script(root, selected=tuple(range(1, 13)), formal=False):
    """Audit original scripted CLI calls. Unassigned slots stay in the report."""
    root = Path(root).absolute()
    require(tuple(selected) == ((1, 4) if formal else tuple(range(1, 13))))
    view = audit_plan(root)
    if view["issues"]:
        return view
    rows = read(root / "run-plan.json")["sequential_runs"]
    for n, row in enumerate(rows, 1):
        entry = view["slots"][n - 1]
        p = allocation(root, n, row)
        folder = root / "private/script" / row["run_ref"]
        if n not in selected:
            entry["gaps"] = ["unassigned_script"]
            if p.output.exists() or folder.exists():
                entry["issues"].append("unexpected_output")
            continue
        try:
            p.disposition = read(folder / "accounting.json")["account"]
            require(isinstance(p.disposition, dict) and p.disposition["disposition"])
        except INVALID:
            entry["issues"].append("script_accounting")
            if not p.output.exists():
                entry["gaps"] = ["no_execution_evidence"]
                continue
            # A partial run still has evidence. Do not infer dispatches or charges.
            p.disposition = {"disposition": "unknown", "costs": {}}
        checked = slot(p)
        entry["counts"].update(checked["counts"])
        entry["issues"].extend(checked["issues"])
        entry["gaps"] = checked["gaps"]
        entry["failed_ordinals"] = checked["failed_ordinals"]
        try:
            scripted_evidence(p, folder, entry["counts"], formal)
        except INVALID:
            entry["issues"].append("script_or_projection")
    try:
        require(
            read(root / "private/cli.json")
            == [read(root / f"private/script/slot-{n:02}/observations.json") for n in selected]
        )
    except INVALID:
        view["issues"].append("script_terminal")
    if any(s["issues"] for s in view["slots"]):
        view["issues"].append("script_incomplete")
    return view


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["rehearsal", "plan", "script", "formal", "pilot"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    audit = {
        "rehearsal": rehearsal,
        "plan": audit_plan,
        "pilot": audit_pilot,
        "script": audit_script,
        "formal": lambda root: audit_script(root, (1, 4), True),
    }[args.mode]
    output = audit(args.root.absolute())
    print(json.dumps(output, indent=2, allow_nan=False))
    # Exit 2 explicitly means unresolved custody. The plan check has no custody claim.
    if output["issues"] or any(s["issues"] for s in output["slots"]):
        raise SystemExit(1)
    raise SystemExit(0 if args.mode == "plan" else 2)
