"""Evaluator-only screening of new CVRP orders. No provider or formal stage."""

import argparse
import math
import os
import random
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from scion.config.split_manifest import SplitManifest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import ChampionState, HypothesisProposal, PatchFileChange, PatchProposal
from scion.core.workspace_service import WorkspaceService
from scion.observation.config import load_public_research
from scion.observation.controller import compose_public_research
from scion.problem.loader import load_problem_adapter, load_problem_spec_v1_from_yaml
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.runtime.workspace import WorkspaceMaterializer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from p6_delivery import cv_delivery as prior

sys.path.pop(0)
read, save, files, require = prior.read, prior.save, prior.files, prior.require
OUT = prior.ref.BASE / "v05-p6-handoff-offline-20261214/cv"
INPUTS = prior.B / "inputs"
PROBLEM = prior.ref.PROBLEM
SPEC = {"name": "晴浦配送", "seed": 29, "public_args": {"time_limit_sec": 0.25}}
ORDERS = (2026121401, 2026121402, 2026121403, 2026121404)
SEQUENCE = "RTTRRT"
TAIL = "policies/baseline_modules/tail.py"
PRIMARY = prior.ref.SCHEDULER
REF = "materials/000001.input"
ROLES = {"R": "base", "T": "draft"}


def instance(number):
    rng = random.Random(number)
    demands = 2 * [2, 3, 4, 5, 6] + 2 * [3, 4, 6, 7]
    rng.shuffle(demands)
    nodes = [dict(id=0, x=43, y=37, demand=0)]
    seen = {(43, 37)}
    for i, demand in enumerate(demands, 1):
        point = rng.randrange(144), rng.randrange(109)
        while point in seen:
            point = rng.randrange(144), rng.randrange(109)
        seen.add(point)
        nodes.append(dict(id=i, x=point[0], y=point[1], demand=demand))
    return dict(name=SPEC["name"], depot=0, capacity=20, allowed_routes=4,
                use_integer_cost=True, nodes=nodes)


def programs(arm):
    tree = prior.programs(arm)
    if arm == "T":
        for old, new in (
            (b"import json\n", b""),
            (b'"routes": json.dumps(initial), ', b""),
            (b"pairs[:3]", b"pairs[:6]"),
        ):
            require(tree[TAIL].count(old) == 1, "prototype drift")
            tree[TAIL] = tree[TAIL].replace(old, new)
    return tree


def patch():
    trial = programs("T")
    return PatchProposal(
        PRIMARY, "modify", trial[PRIMARY].decode(),
        additional_changes=(PatchFileChange(TAIL, "create", trial[TAIL].decode()),),
    )


def config():
    orig = load_public_research(INPUTS / "grouped.json")
    return replace(orig, budget=replace(
        orig.budget, max_subject_runs=6, max_checker_runs=6, total_wall_seconds=60,
        total_cpu_seconds=36, max_storage_bytes=256 * 1024**2,
    ))


def request(arm):
    limits = asdict(prior.LIMITS)
    del limits["scratch_bytes"]
    return dict(action="observe", mode="subject_run", source_role=ROLES[arm],
                input_ref=REF, seed=SPEC["seed"], public_args=SPEC["public_args"], limits=limits)


def controller(work):
    root = work / "tree"
    spec_path = root / "problem-v1.yaml"
    adapter = load_problem_adapter(load_problem_spec_v1_from_yaml(spec_path))
    inputs = INPUTS / "cvrp"
    mat = WorkspaceMaterializer(str(work / "scratch"))
    sync = WorkspaceService(mat, None, {}, None, lambda: ChampionState(1, {}, str(root)))
    return compose_public_research(
        configuration=config(), adapter=adapter, problem_spec=adapter.spec,
        split_manifest=SplitManifest.from_yaml(inputs / "split.yaml"),
        source_root=root, initial_source_root=root, output_root=work / "public",
        code_research_limits=CodeResearchLimits(**read(INPUTS / "limits.json")),
        configuration_files=(spec_path, inputs / "split.yaml", inputs / "open-protocol.yaml",
                             inputs / "seeds.yaml"),
        materializer=mat, sync_configuration=sync.sync_pool_registry,
    )


def plan():
    return dict(spec=SPEC, order=list(ORDERS), sequence=SEQUENCE, configuration=asdict(config()),
                requests=[request(arm) for arm in SEQUENCE])


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def support():
    declared = CvrpPublicObservationProvider().describe()
    tree = programs("R")
    for path in (*declared.subject_package_paths, "problem-v1.yaml"):
        if (PROBLEM / path).is_dir():
            tree.update({path + "/" + p: raw for p, raw in files(PROBLEM / path).items()})
        else:
            tree[path] = (PROBLEM / path).read_bytes()
    return tree


def freeze():
    require((OUT / "design.md").read_bytes() == (HERE / "cv.md").read_bytes(), "design drift")
    save(OUT / "plan.json", plan())
    for path in [Path(__file__), HERE / "test_cv_case.py", Path(prior.__file__), Path(prior.ref.__file__)]:
        write(OUT / path.name, path.read_bytes())
    for arm in ROLES:
        for path, raw in programs(arm).items():
            write(OUT / "trees" / arm / path, raw)
    for number in ORDERS:
        root = OUT / str(number) / "tree"
        for path, raw in support().items():
            write(root / path, raw)
        (root / "data").mkdir()
        save(root / prior.PUBLIC_FILE, instance(number))
    validate()


def validate():
    require((HERE / "cv.md").read_bytes().startswith((OUT / "design.md").read_bytes()), "design")
    require(read(OUT / "plan.json") == plan(), "allocation")
    require(files(prior.HISTORY / "subject") == programs("R"), "B reference")
    for arm in ROLES:
        require(files(OUT / "trees" / arm) == programs(arm), "tree drift")
    for number in ORDERS:
        root = OUT / str(number) / "tree"
        copied = files(root)
        require(read(root / prior.PUBLIC_FILE) == instance(number), "order")
        del copied[prior.PUBLIC_FILE]
        require(copied == support(), "support")


def route_cost(order, routes):
    nodes = {n["id"]: n for n in order["nodes"]}
    depot = order["depot"]
    customers = [i for route in routes for i in route]
    require(len(routes) == order["allowed_routes"] and all(routes), "fleet")
    require(sorted(customers) == sorted(set(nodes) - {depot}), "coverage")
    cost = 0
    for route in routes:
        require(sum(nodes[i]["demand"] for i in route) <= order["capacity"], "load")
        path = [depot, *route, depot]
        for i, j in zip(path, path[1:]):
            a, b = nodes[i], nodes[j]
            cost += math.floor(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) + 0.5)
    return cost


def tail_result(diag, cost):
    before, after = diag["solver_algorithm_objective_probes"][-2:]
    require([before["name"], after["name"]] == ["tail_before", "tail_after"], "probes")
    start = before["metadata"]["start"]
    meta = after["metadata"]
    old = before["total_distance"]
    require(0 <= meta["remaining"] <= start <= 0.080 and old >= cost == after["total_distance"]
            and 0 <= meta["completed"] <= meta["attempted"] <= 6
            and meta["stop"] in ("deadline", "size", "exhausted", "improved"), "tail")
    require((meta["stop"] == "improved") == (cost < old), "delta")
    if cost < old:
        require(start >= meta["commit"] > max(0.050, start - 0.030) + 0.0015, "late commit")
    else:
        require(meta["commit"] is None, "fallback")
    return dict(before=old, phase_ms=1000 * (start - meta["remaining"]),
                reserve_hit=diag["solver_algorithm_runtime_budget_hit"], **meta)


def measure(number, index, elapsed):
    arm = SEQUENCE[index]
    role = ROLES[arm]
    order = instance(number)
    public = OUT / str(number) / "public"
    d = public / f"observation-{index + 1:06d}"
    record = read(d / "record.json")
    require(read(d / "public_request.json") == request(arm)
            and record["source_condition"] == dict(role=role, source_ref=f"session-000001/{role}")
            and record["requested_limits"] == asdict(prior.LIMITS)
            and [record[k] for k in ("execution", "capture", "data", "reason_code")]
            == ["completed", "complete", "valid", "COMPLETED"], "execution")
    view = read(d / "public.json")
    if arm == "T":
        require(view["source_condition"]["draft_revision"] == 1, "revision")
    raw = (OUT / str(number) / "tree" / prior.PUBLIC_FILE).read_bytes()
    require((public / REF).read_bytes() == (d / "public" / prior.PUBLIC_FILE).read_bytes() == raw
            and read(d / "input/instance.json") == order
            and read(d / "input/request.json") == dict(
                schema_version=1, instance=order, source_config={}, seed=SPEC["seed"],
                public_args=SPEC["public_args"]), "input")
    require(files(d / "subject") == programs(arm), "executed tree")
    usage = record["usage"]
    for package, stage in (("runner", "subject"), ("checker", "checker")):
        require(files(d / package) == files(prior.HISTORY / package), "runtime drift")
        info = usage[stage]
        require(info["started"] and info["returncode"] == 0 and info["reason_code"] == "COMPLETED",
                stage + " failed")
    result = read(d / "subject.result")
    solution = result["solution"]
    require(result["outcome"] == "returned"
            and read(d / "checker_input/request.json") == dict(instance=order, solution=solution),
            "checker input")
    cost = route_cost(order, solution["routes"])
    checked = read(d / "checker.result")
    diag = result["diagnostics"]
    require(checked["feasibility"] == checked["consistency"] == "pass"
            and checked["recomputed_objective"] == diag["solver_algorithm_objective"]
            == dict(fleet_violation=0, routes=4, total_distance=cost)
            and diag["solver_algorithm_active"] and diag["solver_algorithm_solution_valid"]
            and not diag["solver_algorithm_errors"] and diag["solver_algorithm_time_limit_ms"] == 250,
            "solver or checker")
    return dict(arm=arm, distance=cost, solve_ms=diag["solver_algorithm_elapsed_ms"],
                subject_s=usage["subject"]["wall_seconds"], checker_s=usage["checker"]["wall_seconds"],
                action_s=elapsed, rounds=diag["solver_algorithm_search_iterations"],
                tail=tail_result(diag, cost) if arm == "T" else None)


def classify(rows):
    require("".join(row["arm"] for row in rows) == SEQUENCE, "sequence")
    pairs = []
    eligible = all(0 < r["solve_ms"] < 250 and 0 < r["subject_s"] <= 3
                   and 0 < r["checker_s"] <= 3 and 0 < r["action_s"] <= 8 for r in rows)
    for i in (0, 2, 4):
        r, t = sorted(rows[i:i + 2], key=lambda x: x["arm"])
        tail = t["tail"]
        eligible &= (tail["completed"] > 0 and tail["phase_ms"] <= 30 and not tail["reserve_hit"])
        pairs.append(dict(net=r["distance"] - t["distance"], local=tail["before"] - t["distance"]))
    if not eligible:
        status = "ineligible"
    elif all(p["net"] >= 0 for p in pairs) and sum(min(p.values()) > 0 for p in pairs) >= 2:
        status = "gain"
    elif all(p["net"] <= 0 for p in pairs) and sum(p["net"] < 0 for p in pairs) >= 2:
        status = "loss"
    elif (all(p["net"] == p["local"] == 0 for p in pairs)
          and all(r["tail"]["completed"] == 6 for r in rows if r["arm"] == "T")):
        status = "flat_all_six"
    else:
        status = "inconclusive"
    return dict(status=status, pairs=pairs)


def selection(cases):
    fallback = None
    for case in cases:
        if case["status"] in {"gain", "loss"}:
            return case["number"]
        if case["status"] == "flat_all_six" and fallback is None:
            fallback = case["number"]
    return fallback if len(cases) == len(ORDERS) else None


def run_case(item):
    number = item["number"]
    work = OUT / str(number)
    ctrl = controller(work)
    session = ctrl.open_session(
        phase="code", source_root=work / "tree", initial_source=True,
        approved_hypothesis=HypothesisProposal("Offline test", "solver_design", "modify", PRIMARY),
    )
    try:
        require(session.visible == (REF,) and read(work / "public" / REF) == instance(number),
                "fixture visibility")
        draft = patch()
        for index, arm in enumerate(SEQUENCE):
            started = time.monotonic()
            result = session.execute(request(arm), draft=draft if arm == "T" else None, draft_revision=1)
            elapsed = time.monotonic() - started
            save(work / f"action-{index + 1}.json", dict(elapsed=elapsed, result=result))
            require(result["ok"] and result["reason_code"] == "COMPLETED", str(result))
            row = measure(number, index, elapsed)
            item["rows"].append(row)
            print(number, index + 1, row, flush=True)
    finally:
        session.close()
        item["usage"] = ctrl.service.usage.copy()
    require(not ctrl.failure_reason and not ctrl.service.stopped, "limits or retention")
    item.update(classify(item["rows"]))


def run():
    validate()
    for path in [Path(__file__), Path(prior.__file__), Path(prior.ref.__file__)]:
        require(path.read_bytes() == (OUT / path.name).read_bytes(), "program drift")
    save(OUT / "started.json", dict(ns=time.time_ns(), python=sys.version))
    cases = []
    selected = stop = None
    for number in ORDERS:
        item = dict(number=number, rows=[])
        cases.append(item)
        if stop or selected:
            item.update(status="not_run", reason=stop or "selected")
            continue
        try:
            run_case(item)
            selected = selection(cases)
        except (Exception, KeyboardInterrupt) as exc:
            stop = repr(exc)
            item.update(status="failed", reason=stop, first_unverified=len(item["rows"]) + 1)
        print(number, item["status"], stop, flush=True)
    save(OUT / "results.json", dict(cases=cases, selected=selected, stop=stop))
    if selected:
        save(OUT / "input.json", instance(selected))
        save(OUT / "spec.json", SPEC)
    check()


def check():
    validate()
    summary = read(OUT / "results.json")
    cases = summary["cases"]
    stop = selected = None
    for i, (number, item) in enumerate(zip(ORDERS, cases, strict=True)):
        require(item["number"] == number, "case order")
        work = OUT / str(number)
        records = list((work / "public").glob("observation-*/record.json"))
        if stop or selected:
            require(not records and item == dict(number=number, rows=[], status="not_run",
                                                 reason=stop or "selected"), "skipped")
            continue
        for j, row in enumerate(item["rows"]):
            saved = read(work / f"action-{j + 1}.json")
            require(saved["result"]["ref"] == f"observation-{j + 1:06d}/public.json"
                    and saved["result"]["ok"] and row == measure(number, j, saved["elapsed"]), "row")
        if item["status"] == "failed":
            stop = item["reason"]
            require(item["first_unverified"] == len(item["rows"]) + 1, "stop")
            continue
        usage = item["usage"]
        require(len(records) == usage["started_subjects"] == usage["started_checkers"] == 6
                and not usage["started_analyses"] and usage["wall_seconds"] <= 60
                and usage["cpu_seconds"] <= 36, "usage")
        result = classify(item["rows"])
        require(result == dict(status=item["status"], pairs=item["pairs"]), "classification")
        selected = selection(cases[:i + 1])
    require(selected == summary["selected"] and stop == summary["stop"], "selection")
    if selected:
        require((OUT / "input.json").read_bytes() ==
                (OUT / str(selected) / "tree" / prior.PUBLIC_FILE).read_bytes()
                and read(OUT / "spec.json") == SPEC, "export")
    print("selection", selected, "stop", stop, "cases", [item["status"] for item in cases])
    require(stop is None, str(stop))


if __name__ == "__main__":
    os.umask(0o077)
    actions = {"freeze": freeze, "run": run, "check": check}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
