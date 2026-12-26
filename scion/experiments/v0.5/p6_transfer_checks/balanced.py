"""L13/L15. Offline balanced public pairs with separate cross-condition checks."""

import json
import os
import random
import shutil
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from scion.observation.sandbox import ObservationSandbox
from scion.tests.test_observation_execution import (
    CHECK,
    FRAMEWORK,
    RUN,
    CvrpPublicObservationProvider,
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import binary, path, read, require, same, tree

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / "p6_loop_live"
sys.path.insert(0, str(LIVE))
import loop_orders
import replay_loop as prior
from formal_audit import verify_copy
from loop_study import OFFLINE, REV, ROOT, study

HOME = ROOT.parent / "v05-p6-transfer-checks-20261226"
OUT = HOME / "balanced"
SIDES = ("base", "candidate")
EQUIV = {"cv": "id", "wh": "pack"}
CHANGED = {"cv": "load", "wh": "extra"}
CASES = {key: dict(prior.variants(key)) for key in EQUIV}
VEHICLES = {
    "T3": (3, 800),
    "T5": (6, 1200),
    "T10": (14, 1800),
    "HQ40": (40, 3300),
    "HQ40_DG": (40, 6600),
}


def schedule():
    pairs = []
    for i in range(8):
        key = ("cv", "wh")[i % 2]
        for j, case in enumerate(CASES[key]):
            sides = SIDES if (i // 2 + j) % 2 == 0 else SIDES[::-1]
            pairs.append([f"slot-{i + 1:02}", key, case, *sides])
    random.Random(2026122615).shuffle(pairs)
    return [[1, *p] for p in pairs] + [[2, *p[:3], p[4], p[3]] for p in reversed(pairs)]


def source(ref, side):
    index = SIDES.index(side) + 1
    return (
        ROOT
        / "runs"
        / ref
        / f"public_research/retained_sources/retained-{index:06}/tree"
    )


def control(ref):
    return OFFLINE / "hc" / ref / "campaign/public_research/observation-000001"


def check_sources():
    require(FRAMEWORK == ROOT / "source/scion/scion", "use the frozen framework")
    with study() as h, h.archive() as archive:
        saved = {
            Path(f.name): archive.extractfile(f).read() for f in archive if f.isfile()
        }
        caches = verify_copy(ROOT / "source", saved)
    require((len(saved), len(caches)) == (1048, 35), "source inventory")
    terminal = read(ROOT, "operator/execution/batch-terminal.json")
    require(
        terminal["stop_reason"] is None
        and terminal["dispositions"] == {"evaluated": 8},
        "batch incomplete",
    )
    audit = read(prior.OUTPUT.parent, "verified.json")
    sources = {}
    for i in range(8):
        ref = f"slot-{i + 1:02}"
        campaign = ROOT / "runs" / ref
        item = audit[ref]
        binding = item["binding"]
        attempt = item["formal"]["attempts"][-1]
        require(
            attempt["outcome"] == "evaluated"
            and binding["revision"] == 1
            and binding["same_draft_projection_and_screened_files"]
            and binding["submitted_edits_match_history_and_full_tree"],
            "missing version",
        )
        for side in SIDES:
            new = side == "candidate"
            retained = source(ref, side).parent
            descriptor = read(retained, "source.json")
            original = path(
                campaign,
                attempt["candidate_workspace"] if new else "champions/champion_v1",
            )
            if new:
                require(
                    retained / "tree" == path(campaign, attempt["screened_tree"]),
                    "wrong candidate",
                )
            require(
                descriptor["kind"] == ("accepted_head" if new else "initial_baseline")
                and descriptor["original_path"] == str(original),
                "wrong origin",
            )
            full, projection = tree(retained, "tree"), tree(retained, "projection")
            verify_copy(original, retained / "tree")
            require(
                len(full) == binding["complete_tree_files"]
                and len(projection) == binding["projected_files"],
                "source count",
            )
            require(
                {k: full[k] for k in descriptor["public_paths"]} == projection,
                "incomplete projection",
            )
            observation = binding["executed_draft"] if new else "observation-000001"
            prior_raw = prior.OUTPUT / f"{ref}-main-{side}/records/observation-000001"
            observed = campaign / "public_research" / observation
            require(
                tree(observed, "subject") == projection == tree(prior_raw, "subject"),
                "changed solver",
            )
            for part in ("runner", "checker"):
                require(
                    tree(control(ref), part)
                    == tree(observed, part)
                    == tree(prior_raw, part),
                    "changed program",
                )
            sources[f"{ref}-{side}"] = {
                "original": str(original),
                "retained": str(retained),
                "files": len(full),
                "projection": len(projection),
                "observed": observation,
            }
    return sources


def manifest():
    return {
        "revision": REV,
        "sources": check_sources(),
        "schedule": schedule(),
        "inputs": CASES,
        "args": loop_orders.ARGS,
        "seed": 29,
        "request": asdict(RUN),
        "checker": asdict(CHECK),
        "config": {"cv": {}, "wh": {"operator_selection": "registry"}},
    }


def remap(key, before, after, solution):
    """Change only the representation; never repair the previous solution."""
    if key == "cv" and "id" in (before, after):
        return {"routes": [[21 - i for i in route] for route in solution["routes"]]}
    return solution


def loads(key, instance, solution):
    if key == "cv":
        amount = {n["id"]: n["demand"] for n in instance["nodes"]}
        carried = [sum(amount[i] for i in route) for route in solution["routes"]]
        capacities = [instance["capacity"]] * len(carried)
        cost = None
    else:
        amount = {}
        for order in instance["orders"]:
            a, b, c = [s["quantity"] for s in order["spu_list"]]
            amount[order["order_id"]] = a + (b + c + 7) // 8
        fleets = list(solution["vehicles"].values())
        carried = [sum(amount[i] for i in truck["order_ids"]) for truck in fleets]
        capacities = [VEHICLES[t["vehicle_type"]][0] for t in fleets]
        cost = sum(VEHICLES[t["vehicle_type"]][1] for t in fleets)
    require(sum(carried) == sum(amount.values()), "lost demand")
    return {
        "loads": carried,
        "capacities": capacities,
        "cost": cost,
        "overload": sum(
            max(0, n - c) for n, c in zip(carried, capacities, strict=True)
        ),
    }


def destinations(key, case):
    if case == "main":
        return [EQUIV[key], CHANGED[key]]
    if case == EQUIV[key]:
        return ["main"]
    return []


def verify_transfer(key, case, objective, checked, details):
    require(checked["consistency"] == "pass", "cannot check solution")
    feasible = checked["feasibility"]
    require(
        feasible == ("fail" if details["overload"] else "pass"),
        "unexpected feasibility",
    )
    if case != CHANGED[key]:
        require(
            feasible == "pass" and same(checked["recomputed_objective"], objective),
            "equivalence violated",
        )


def recheck(folder, raw, key, old, case, solution, objective, execute):
    instance = CASES[key][case]
    mapped = remap(key, old, case, solution)
    request = {"instance": instance, "solution": mapped}
    job = folder / f"map-{case}"
    if execute:
        (job / "input").mkdir(parents=True)
        (job / "empty").mkdir()
        prior.save(job / "input/request.json", request)
        provider = (
            CvrpPublicObservationProvider()
            if key == "cv"
            else WarehousePublicObservationProvider()
        )
        spec = provider.describe()
        run = ObservationSandbox().run(
            subject=job / "empty",
            runtime=raw / "checker",
            inputs=job / "input",
            module=spec.checker_module,
            mode="checker",
            limits=CHECK,
            dependencies=spec.checker_dependencies,
        )
        data = asdict(run)
        for f in ("stdout", "stderr", "result"):
            (job / f).write_bytes(data.pop(f))
        prior.save(job / "process.json", data)
    usage = read(job, "process.json")
    require(
        same(read(job, "input/request.json"), request)
        and same(usage["limits"], asdict(CHECK)),
        "changed transfer",
    )
    require(
        usage["started"]
        and usage["reason_code"] == "COMPLETED"
        and usage["returncode"] == 0,
        "independent transfer check failed",
    )
    checked = read(job, "result")
    details = loads(key, instance, mapped)
    verify_transfer(key, case, objective, checked, details)
    return {
        "feasibility": checked["feasibility"],
        "load": details,
        "cpu": usage["cpu_seconds"],
        "wall": usage["wall_seconds"],
    }


def observe(folder, ref, key, case, side, execute):
    instance = CASES[key][case]
    result = prior.cell(folder, key, instance, source(ref, side), execute)
    raw = folder / "records/observation-000001"
    if not result["valid"]:
        return result
    for part in ("runner", "checker"):
        require(tree(raw, part) == tree(control(ref), part), "program mismatch")
    rec = read(raw, "record.json")
    require(
        rec["capture"] == "complete" and rec["reason_code"] == "COMPLETED",
        "incomplete run",
    )
    request = read(raw, "input/request.json")
    require(
        request["subject_output_bytes"] == result["limits"]["subject"]["output_bytes"],
        "wrong output budget",
    )
    solution = read(raw, "subject.result")["solution"]
    details = loads(key, instance, solution)
    require(not details["overload"], "invalid load")
    if key == "wh":
        vehicle_count = len(details["loads"])
        objective = result["objective"]
        require(
            vehicle_count == 1 + objective["subcategory_splits"]
            and details["cost"] == objective["total_cost"],
            "fleet cost",
        )
        require(vehicle_count * 40 >= sum(details["loads"]), "capacity lower bound")
    result["load"] = details
    result["transfers"] = {
        other: recheck(
            folder, raw, key, case, other, solution, result["objective"], execute
        )
        for other in destinations(key, case)
    }
    return result


def outcome(key, arms):
    if set(arms) != set(SIDES) or not all(a["valid"] for a in arms.values()):
        return "incomplete"
    return prior.compare(key, arms)


def summarize(rows):
    records = {}
    totals = Counter()
    orders = Counter()
    transfers = Counter()
    cpu = wall = extra_cpu = extra_wall = 0.0
    versions = {}
    for repeat, ref, key, case, first, second in schedule():
        uid = f"{repeat}-{ref}-{case}"
        pair = rows[uid]
        direction = outcome(key, pair)
        totals[direction] += 1
        orders[f"{key}/{case}/{first}/{direction}"] += 1
        records[uid] = {
            "key": key,
            "condition": case,
            "first": first,
            "comparison": direction,
            "arms": pair,
        }
        scores = [
            prior.score(key, pair[s]["objective"]) if pair[s]["valid"] else None
            for s in SIDES
        ]
        versions.setdefault((ref, case), []).append((direction, *scores))
        for side in (first, second):
            info = pair[side]
            if not info["valid"]:
                continue
            cpu += info["cpu"]
            wall += info["wall"]
            for target, transfer in info["transfers"].items():
                transfers[
                    f"{key}/{case}/{target}/{side}/{transfer['feasibility']}"
                ] += 1
                extra_cpu += transfer["cpu"]
                extra_wall += transfer["wall"]
    variations = Counter()
    for a, b in versions.values():
        if "incomplete" in (a[0], b[0]):
            variations["incomplete"] += 1
            continue
        for idx, attr in enumerate(("direction", *SIDES)):
            variations[attr] += int(a[idx] != b[idx])
    return {
        "totals": totals,
        "by_order": orders,
        "transfers": transfers,
        "variations": variations,
        "completed_process_sums": {
            "cpu": cpu,
            "wall": wall,
            "extra_cpu": extra_cpu,
            "extra_wall": extra_wall,
        },
        "records": records,
    }


def run(execute=False):
    plan = manifest()
    if execute:
        OUT.mkdir()
        require(
            binary(HERE, "design.md") == binary(HOME, "design-before.md"),
            "design changed",
        )
        for script in (
            HERE / "design.md",
            HERE / "balanced.py",
            LIVE / "loop_orders.py",
            LIVE / "replay_loop.py",
        ):
            (OUT / script.name).write_bytes(script.read_bytes())
        prior.save(OUT / "plan.json", plan)
    require(same(read(OUT, "plan.json"), plan), "plan drift")
    for script in (
        HERE / "design.md",
        HERE / "balanced.py",
        LIVE / "loop_orders.py",
        LIVE / "replay_loop.py",
    ):
        require(binary(OUT, script.name) == script.read_bytes(), "script drift")
    rows = {}
    status = {
        f"{n}-{ref}-{case}-{side}": "not_run"
        for n, ref, _, case, *sides in schedule()
        for side in sides
    }
    try:
        for n, ref, key, case, *sides in schedule():
            uid = f"{n}-{ref}-{case}"
            pair = rows[uid] = {}
            for side in sides:
                tag = f"{uid}-{side}"
                if execute:
                    require(shutil.disk_usage(OUT).free >= 8 * 1024**3, "storage floor")
                status[tag] = "started_or_incomplete"
                item = observe(OUT / tag, ref, key, case, side, execute)
                status[tag] = item["reason"]
                pair[side] = item
            print(uid, sides[0], outcome(key, pair), flush=True)
        require(same(manifest(), plan), "changed sources")
        report = summarize(rows)
        if execute:
            prior.save(OUT / "summary.json", report)
        require(same(read(OUT, "summary.json"), report), "summary differs")
        print(json.dumps({k: v for k, v in report.items() if k != "records"}, indent=2))
    finally:
        if execute:
            prior.save(OUT / "positions.json", status)
        require(same(read(OUT, "positions.json"), status), "position status differs")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["preflight"]:
        print(len(manifest()["sources"]), "trees checked")
    elif sys.argv[1:] in (["run"], ["check"]):
        run(sys.argv[1:] == ["run"])
    else:
        raise SystemExit("preflight | run | check")
