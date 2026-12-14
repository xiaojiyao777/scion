"""Binlan qualification via public base and ephemeral C draft, no provider."""

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import yaml
from scion.config.split_manifest import SplitManifest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import ChampionState, HypothesisProposal, PatchProposal
from scion.core.workspace_service import WorkspaceService
from scion.observation.config import load_public_research
from scion.observation.controller import compose_public_research
from scion.observation.source import SourceBinding, SourceCopier, prepare_source
from scion.problem.loader import load_problem_adapter, load_problem_spec_v1_from_yaml
from scion.runtime.pool_manager import read_registry
from scion.runtime.workspace import WorkspaceMaterializer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "p6_delivery"))
try:
    from wh_delivery import (
        ARGS, B, FIXTURE, FRAMEWORK, OP, PROVIDER, REGISTRY, REPO, SOURCE,
        checked, files, load, match_source, operator_text, replace_once, require, save,
    )
finally:
    sys.path.pop(0)

OUT = B.parent / "v05-p6-handoff-offline-20261214/wh"
SPEC = {"name": "滨澜", "seed": 29, "public_args": ARGS}
CASES = (
    (11, 9, 11, 12, 9, 10, 7, 11),
    (13, 9, 8, 10, 12, 9, 8, 11),
    (9, 8, 13, 13, 9, 10, 6, 12),
    (13, 10, 12, 10, 9, 11, 5, 10),
)
RUNS = [(29, role) for role in ("base", "draft", "draft", "base")] + [(41, "draft"), (41, "base")]
INPUT_REF = "materials/000001.input"
LIMITS = {"wall_seconds": 8, "cpu_seconds": 4, "memory_bytes": 2**28, "output_bytes": 2**20}


def instance(sizes):
    orders = []
    lines = zip("ABACCBBA", sizes, [9, 7, 19, 11, 23, 25, 10, 18], strict=True)
    for i, (site, n, boxes) in enumerate(lines, 1):
        orders.append(dict(
            order_id=f"Binlan-{i:02}", vehicle_category=4, vehicle_subcategory=253,
            urgent=False, hazard_flag=False, hazard_quantity=0,
            pickup_name=f"Binlan-{site}", pickup_province="Guangdong", pickup_city="Dongguan",
            declaration_amount=287 * n + 9 * boxes, lsp="BL", ship_method="SEA",
            destination_country="Finland", locked_vehicle_id=None,
            spu_list=[
                {"packing_type": "FULL_PLT", "quantity": n - (boxes + 7) // 8},
                {"packing_type": "FULL_CTN", "quantity": boxes - 4},
                {"packing_type": "LOOSE_CTN", "quantity": 4},
            ],
        ))
    return PROVIDER.validate_input({"orders": orders, "amount_limits": {"Finland,SEA": 32000}})


def partitions(data):
    """Count full partitions independently in the same sorted order as the draft."""
    sizes, sites = {}, {}
    for o in data["orders"]:
        full, cartons, loose = o["spu_list"]
        oid = o["order_id"]
        sizes[oid] = full["quantity"] + (cartons["quantity"] + loose["quantity"] + 7) // 8
        sites[oid] = o["pickup_name"]
    ids = sorted(sizes)
    require(len(ids) == 8 and sum(sizes.values()) == 80, "unexpected demand")
    full_pairs, valid = 0, {}
    for mask in range(127):
        left = {ids[0]} | {k for j, k in enumerate(ids[1:]) if mask & (1 << j)}
        if sum(sizes[k] for k in left) == 40:
            full_pairs += 1
            pair = [sorted(left), sorted(set(ids) - left)]
            if all(len({sites[k] for k in group}) <= 2 for group in pair):
                valid[mask + 1] = pair
    return full_pairs, valid


def draft_code():
    # Keep one proposed split per invocation. H3 must hold separately on both vehicles.
    text = operator_text((SOURCE / OP).read_text())
    for before, after in (
        ("    get_region,\n", "    get_region,\n    get_max_pickups,\n"),
        ("o.pickup_name, o.destination_country", "o.destination_country"),
        ("_, _, self._region, _, country", "_, _, self._region, country"),
        ("        self._enabled = False\n        vehicles, assignment", """        if any(len({self.instance.orders[i].pickup_name for i in g})
               > get_max_pickups(self._region) for g in (left, right)):
            return solution.deep_copy()
        self._enabled = False
        vehicles, assignment"""),
    ):
        text = replace_once(text, before, after)
    return text


def config():
    previous = load_public_research(B / "inputs/grouped.json")
    return replace(previous, budget=replace(
        previous.budget, max_subject_runs=6, max_checker_runs=6,
        total_wall_seconds=48, total_cpu_seconds=24,
        per_action=replace(previous.budget.per_action, **LIMITS),
    ))


def request(seed, role):
    return dict(action="observe", mode="subject_run", input_ref=INPUT_REF,
                source_role=role, seed=seed, public_args=ARGS, limits=LIMITS)


def controller(work, output):
    spec_path = work / "problem-v1.yaml"
    adapter = load_problem_adapter(load_problem_spec_v1_from_yaml(spec_path))
    inputs, tree = B / "inputs/warehouse", work / "tree"
    materializer = WorkspaceMaterializer(str(output / "scratch"))
    sync = WorkspaceService(materializer, None, {}, None, lambda: ChampionState(1, {}, str(tree)))
    return compose_public_research(
        configuration=config(), adapter=adapter, problem_spec=adapter.spec,
        split_manifest=SplitManifest.from_yaml(inputs / "split.yaml"),
        source_root=tree, initial_source_root=tree, output_root=output / "public",
        code_research_limits=CodeResearchLimits(**load(B / "inputs/limits.json")),
        configuration_files=(spec_path, inputs / "split.yaml", inputs / "open-protocol.yaml",
                             inputs / "seeds.yaml"),
        materializer=materializer, sync_configuration=sync.sync_pool_registry,
    )


def session(ctrl, tree, target):
    return ctrl.open_session(
        phase="code", source_root=tree, initial_source=True,
        approved_hypothesis=HypothesisProposal("Offline fixture", "vehicle_level", "modify", target),
    )


def plan():
    return {
        "spec": SPEC, "cases": list(map(list, CASES)), "runs_per_case": list(map(list, RUNS)),
        "configuration": asdict(config()), "max_runs": 18,
        "selection": "first qualifying primary then secondary on selected only",
    }


def freeze():
    OUT.mkdir(exist_ok=False, parents=True)
    for name in ("wh.md", "wh_case.py", "test_wh_case.py"):
        (OUT / name).write_bytes((HERE / name).read_bytes())
    save(OUT / "plan.json", plan())
    (OUT / "draft.py").write_text(draft_code())
    spec = PROVIDER.describe()
    for number, sizes in enumerate(CASES, 1):
        work = OUT / f"case-{number}"
        tree = work / "tree"
        copier = SourceCopier(forbidden_files=(), max_files=128, max_bytes=8 * 1024**2)
        for path in (*spec.subject_workspace_paths, *spec.subject_optional_workspace_paths):
            copier.copy(SOURCE, path, tree)
        (tree / "data").mkdir()
        save(tree / FIXTURE, instance(sizes))
        problem = yaml.safe_load((REPO / "scion/problems/warehouse_delivery/problem-v1.yaml").read_bytes())
        problem["root_dir"] = str(tree)
        (work / "problem-v1.yaml").write_text(yaml.safe_dump(problem, sort_keys=False))
        prepare_source(binding=SourceBinding(tree, "base", "base", REGISTRY), problem_root=tree,
                       framework_root=FRAMEWORK, spec=spec, destination=work / "expected",
                       copier=copier)
        preflight = work / "preflight"
        ctrl = controller(work, preflight)
        patch = PatchProposal(OP, "modify", draft_code())
        wrong = session(ctrl, tree, "operators/move_order.py")
        rejected = wrong.execute(request(29, "draft"), draft=patch, draft_revision=1)
        save(preflight / "mismatch.json", rejected)
        require(rejected["reason_code"] == "H_BINDING_REJECTED", "mismatch not rejected")
        right = session(ctrl, tree, OP)
        require(right.visible == (INPUT_REF,), "unexpected C input")
        with ctrl.selected_source(right, "draft", patch=patch) as binding:
            require(binding.config == REGISTRY, "registry selection")
            require((binding.root / OP).read_text() == draft_code(), "changed draft")
            (work / "draft-registry.yaml").write_bytes((binding.root / "registry.yaml").read_bytes())
        right.close()
        require(not ctrl.failure_reason and not binding.root.exists(), "preflight retention")
        save(preflight / "usage.json", ctrl.service.usage)
        sources(work, sizes)


def sources(work, sizes):
    tree = work / "tree"
    expected = {name: files(work / "expected" / name) for name in ("subject", "runner", "checker")}
    for path, raw in expected["subject"].items():
        require(raw == (SOURCE / path).read_bytes() == (tree / path).read_bytes(), "base drift")
    require(load(tree / FIXTURE) == instance(sizes), "input drift")
    require(load(work / "preflight/mismatch.json")["reason_code"] == "H_BINDING_REJECTED",
            "binding drift")
    usage = load(work / "preflight/usage.json")
    require(not any(v for k, v in usage.items() if k.startswith("started_")), "preflight execution")
    pools = [list(read_registry(str(p)).items()) for p in (tree / "registry.yaml", work / "draft-registry.yaml")]
    require(pools[0] == pools[1], "registry drift")
    modified = dict(expected["subject"])
    modified[OP] = draft_code().encode()
    modified["registry.yaml"] = (work / "draft-registry.yaml").read_bytes()
    return {"base": expected, "draft": {**expected, "subject": modified}}


def inspect(folder, source, data, seed, role):
    match_source(folder, source)
    record = load(folder / "record.json")
    require(load(folder / "public_request.json") == request(seed, role)
            and record["source_condition"] == {"role": role, "source_ref": "session-000001/" + role}
            and record["requested_limits"] == asdict(config().budget.per_action)
            and load(folder / "public" / FIXTURE) == data, "request drift")
    checked_run = checked(folder, data, seed, ARGS)
    result = dict(seed=seed, role=role, **checked_run)
    for stage in ("subject", "checker"):
        stats = record["usage"][stage]
        require(stats["reason_code"] == "COMPLETED" and stats["returncode"] == 0
                and stats["limits"]["wall_seconds"] == 3 and stats["limits"]["cpu_seconds"] == 2,
                "bad execution")
        result[stage + "_wall"] = stats["wall_seconds"]
        result[stage + "_cpu"] = stats["cpu_seconds"]
    result["action_wall"] = load(folder.parent.parent / (folder.name + ".wall.json"))
    if role == "draft":
        diagnostics = load(folder / "subject.result")["diagnostics"]["runtime"]["operator_diagnostics"]
        counters = diagnostics["destroy_rebuild"]
        tried = counters.get("eligible_vehicle_or_order_groups_seen", 0)
        hit = counters.get("improving_move_count", 0)
        _, valid = partitions(data)
        require(0 <= tried <= min(127, counters["operator_invocations"]) and hit in (0, 1),
                "bad trial count")
        result.update(trials=tried, hits=hit, delivered=bool(
            hit and tried == min(valid) and valid[tried] == [v[2] for v in result["layout"]]
        ))
    return result


def qualifies(rows):
    require([(r["seed"], r["role"]) for r in rows] == RUNS[:4], "primary order")
    return all(row["subject_wall"] <= 2 for row in rows) and all(
        rows[t]["delivered"] and rows[t]["objective"] == [1, 6600] < rows[b]["objective"]
        for b, t in ((0, 1), (3, 2))
    )


def candidate(work, sizes, report, check):
    expected = sources(work, sizes)
    tree, output = work / "tree", work / "execution"
    data = instance(sizes)
    full, valid = partitions(data)
    report.update(full_pairs=full, legal_pairs=len(valid), first_legal=min(valid))
    if not check:
        ctrl = controller(work, output)
        current = session(ctrl, tree, OP)
        require(current.visible == (INPUT_REF,), "unexpected C input")
    public = output / "public"
    require((public / INPUT_REF).read_bytes() == (tree / FIXTURE).read_bytes(), "C fixture drift")
    rows = report["rows"]
    try:
        for i, (seed, role) in enumerate(RUNS, 1):
            folder = public / f"observation-{i:06}"
            if not check:
                patch = PatchProposal(OP, "modify", draft_code()) if role == "draft" else None
                start = time.monotonic()
                response = current.execute(request(seed, role), draft=patch, draft_revision=1)
                save(output / (folder.name + ".wall.json"), time.monotonic() - start)
                save(output / (folder.name + ".response.json"), response)
                require(response.get("reason_code") == "COMPLETED", f"action failed {response}")
            rows.append(inspect(folder, expected[role], data, seed, role))
            if i == 4:
                report["qualified"] = qualifies(rows)
                if not report["qualified"]:
                    break
    finally:
        if not check:
            current.close()
            save(output / "usage.json", ctrl.service.usage)
            require(not ctrl.failure_reason, "session publication failed")
    usage = load(output / "usage.json")
    require(usage["started_subjects"] == usage["started_checkers"] == len(rows)
            == len(list(public.glob("observation-*"))) and usage["started_analyses"] == 0
            and usage["cpu_seconds"] <= 24 and usage["wall_seconds"] <= 48, "run count")
    report.update(status="selected" if report["qualified"] else "rejected", usage=usage)


def process(check):
    if not check:
        (OUT / "started").touch(exist_ok=False)
    reports = [{"case": i, "status": "not_run", "rows": []} for i in range(1, len(CASES) + 1)]
    result = {"cases": reports, "selected": None}
    try:
        require((OUT / "wh_case.py").read_bytes() == Path(__file__).read_bytes()
                and (OUT / "draft.py").read_text() == draft_code()
                and load(OUT / "plan.json") == plan(), "plan drift")
        for sizes, report in zip(CASES, reports, strict=True):
            work = OUT / f"case-{report['case']}"
            report["status"] = "attempted"
            candidate(work, sizes, report, check)
            if report["qualified"]:
                result["selected"] = report["case"]
                raw = (work / "tree" / FIXTURE).read_bytes()
                if not check:
                    with (OUT / "input.json").open("xb") as stream:
                        stream.write(raw)
                    save(OUT / "spec.json", SPEC)
                require((OUT / "input.json").read_bytes() == raw and load(OUT / "spec.json") == SPEC,
                        "selected input drift")
                break
        result["runs"] = sum(len(r["rows"]) for r in reports)
        require(result["runs"] <= 18, "excess runs")
        if check:
            require(result == load(OUT / "results.json"), "results drift")
        else:
            save(OUT / "results.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except BaseException as exc:
        if not check:
            for r in reports:
                if r["status"] == "attempted":
                    r["status"] = "failed"
            save(OUT / "failure.json", {**result, "error": repr(exc)})
        raise


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["freeze", "run", "check"])
    mode = parser.parse_args().mode
    if mode == "freeze":
        freeze()
    else:
        process(mode == "check")
