"""Read the recorded public solves and mapped checks. Never dispatch a solver."""

import math
import os
import sys
from collections import Counter, defaultdict

from pilot_plan import save
from replay import HERE, OUT, RAW, SIDES, run
from tools.p6_loop_evidence import binary, read, require, same

from surrogate.models import VEHICLE_TYPES

FIELDS = {
    "cv": ("fleet_violation", "total_distance"),
    "wh": ("subcategory_splits", "total_cost"),
}


def score(problem, objective):
    if objective is None:
        return None
    return tuple(objective[k] for k in FIELDS[problem])


def outcome(before, after):
    if before is None or after is None:
        return "incomplete"
    return "tie" if before == after else "win" if after < before else "loss"


def pallets(order):
    quantities = {p["packing_type"]: p["quantity"] for p in order["spu_list"]}
    return (
        quantities["FULL_PLT"]
        + (quantities["FULL_CTN"] + quantities["LOOSE_CTN"] + 7) // 8
    )


def distances(nodes, route):
    def leg(i, j):
        a, b = nodes[i], nodes[j]
        return math.floor(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) + 0.5)

    return sum(leg(i, j) for i, j in zip([0, *route], [*route, 0], strict=True))


def lower_bounds(problem, case, data):
    if problem == "cv":
        cap = data["capacity"]
        require(
            data["depot"] == 0 and data["use_integer_cost"], "different distance model"
        )
        nodes = {x["id"]: x for x in data["nodes"]}
        loads = [n["demand"] for i, n in nodes.items() if i != 0]
        count = math.ceil(sum(loads) / cap)
        require(count == data["allowed_routes"], "wrong fleet bound")
        result = {"minimum_vehicles": count, "demand": sum(loads)}
        if case == "bound":
            require(all(n == cap for n in loads), "unexpected bound case")
            result["minimum_objective"] = [
                0,
                sum(distances(nodes, [i]) for i in nodes if i),
            ]
        return result
    rows = data["orders"]
    require({o["vehicle_subcategory"] for o in rows} == {417}, "mixed subcategories")
    total = sum(pallets(o) for o in rows)
    cap = max(v.capacity for v in VEHICLE_TYPES.values())
    count = math.ceil(total / cap)
    result = {"minimum_vehicles": count, "minimum_splits": count - 1, "demand": total}
    if case == "changed":
        require(total == 40 * (count - 1) + 1, "capacity boundary drift")
    if case == "bound":
        cheapest = min(v.cost for v in VEHICLE_TYPES.values() if v.capacity >= total)
        require(count == 1 and 10 <= total <= 12 and cheapest == 1800, "wrong bound")
        result["minimum_objective"] = [0, cheapest]
    return result


def inspect_solution(problem, data, solution, checked):
    require(checked["consistency"] == "pass", "inconsistent solution")
    if problem == "cv":
        nodes = {n["id"]: n for n in data["nodes"]}
        routes = solution["routes"]
        loads = [sum(nodes[i]["demand"] for i in r) for r in routes]
        capacities = [data["capacity"]] * len(routes)
        target = {
            "routes": len(routes),
            "fleet_violation": max(0, len(routes) - data["allowed_routes"]),
            "total_distance": sum(distances(nodes, r) for r in routes),
        }
        require(
            sorted(i for r in routes for i in r) == sorted(set(nodes) - {0}),
            "incomplete routing",
        )
    else:
        demand = {o["order_id"]: pallets(o) for o in data["orders"]}
        vans = [v for v in solution["vehicles"].values() if v["order_ids"]]
        require(
            sorted(i for v in vans for i in v["order_ids"]) == sorted(demand),
            "incomplete loading",
        )
        types = [VEHICLE_TYPES[v["vehicle_type"]] for v in vans]
        loads = [sum(demand[i] for i in v["order_ids"]) for v in vans]
        capacities = [v.capacity for v in types]
        target = {
            "subcategory_splits": len(vans) - 1,
            "total_cost": sum(v.cost for v in types),
        }
    overload = sum(max(0, x - y) for x, y in zip(loads, capacities, strict=True))
    require(
        checked["feasibility"] == ("fail" if overload else "pass"),
        "unexpected feasibility",
    )
    require(checked["recomputed_objective"] == target, "wrong recomputed objective")
    return {"loads": loads, "capacities": capacities, "overload": overload}


def inspect_map(folder, slot, target, state, objective):
    item = {"status": state}
    if state == "missing_valid_source":
        require(objective is None, "valid source omitted")
        return item
    job = folder / f"map-{target}"
    usage = item["process"] = read(job, "process.json")
    if usage["reason_code"] != "COMPLETED":
        require(state == usage["reason_code"], "missing failure")
        return item
    checked = read(job, "result")
    request = read(job, "input/request.json")
    item.update(
        inspect_solution(
            slot["problem"], slot["instances"][target], request["solution"], checked
        )
    )
    require(checked["feasibility"] == state, "different cross-check")
    if target != "changed":
        require(
            state == "pass" and same(checked["recomputed_objective"], objective),
            "equivalence violated",
        )
    item["objective"] = checked["recomputed_objective"]
    return item


def inspect_arm(slot, pair, side, status, bound):
    key = pair["id"] + "-" + side
    folder = RAW / key
    result = read(folder, "result.json")
    case = pair["case"]
    usage = result["usage"]
    reason = status["solves"][key]
    item = {"ref": key, "status": reason, "usage": usage, "objective": None}
    if reason == "COMPLETED":
        check = result["check"]
        payload = result["payload"]
        actual = item["objective"] = check["recomputed_objective"]
        item.update(
            inspect_solution(
                slot["problem"], slot["instances"][case], payload["solution"], check
            )
        )
        require(
            len(item["loads"]) >= bound["minimum_vehicles"], "impossible vehicle count"
        )
        if case == "bound":
            objective = list(score(slot["problem"], actual))
            require(objective >= bound["minimum_objective"], "below mathematical bound")
            item["at_bound"] = objective == bound["minimum_objective"]
        diagnostics = payload["diagnostics"]
        if slot["problem"] == "wh":
            config = diagnostics["config"]
            require(
                [
                    config[k]
                    for k in (
                        "random_seed",
                        "time_limit_seconds",
                        "max_iterations",
                        "pool_size",
                    )
                ]
                == [29, 2, 150, 40]
                and diagnostics["operator_selection"] == "registry",
                "warehouse budget changed",
            )
        else:
            item["stop_reason"] = diagnostics.get("solver_algorithm_stop_reason")
            item["iterations"] = diagnostics.get("solver_algorithm_search_iterations")
    else:
        item["failure"] = {
            "execution": result["execution"],
            "reason": result["reason_code"],
            "checker": result["check"],
            "outcome": (result["payload"] or {}).get("outcome"),
        }
    item["transfers"] = {
        t: inspect_map(
            folder, slot, t, status["mappings"][key + "/" + t], item["objective"]
        )
        for t in pair["transfers"]
    }
    return item


def variations(a, b):
    if "incomplete" in (a["comparison"], b["comparison"]):
        return ["incomplete"]
    fields = []
    if a["comparison"] != b["comparison"]:
        fields.append("direction")
    for side in SIDES:
        if a[side]["objective"] != b[side]["objective"]:
            fields.append(side)
    return fields


def add_usage(total, usage):
    total["started"] += int(usage["started"])
    total["wall_seconds"] += usage["wall_seconds"]
    if usage["cpu_seconds"] is None:
        total["unknown_cpu"] += 1
    else:
        total["cpu_seconds"] += usage["cpu_seconds"]


def summarize(matrix, status):
    records = {}
    counts = defaultdict(Counter)
    timing = defaultdict(Counter)
    transfers = defaultdict(Counter)
    bounds = {}
    identifiers = {}
    for p in matrix["pairs"]:
        ref, case = p["slot"], p["case"]
        slot = matrix["slots"][ref]
        problem = slot["problem"]
        first = p["sides"][0]
        bound = lower_bounds(problem, case, slot["instances"][case])
        bounds[slot["block"] + "/" + case] = bound
        row = {**p, "problem": problem, "block": slot["block"]}
        for side in SIDES:
            arm = row[side] = inspect_arm(slot, p, side, status, bound)
            for stage in ("subject", "checker"):
                if stage in arm["usage"]:
                    add_usage(timing[stage], arm["usage"][stage])
            timing["observation"]["wall_seconds"] += arm["usage"]["total_wall_seconds"]
            for target, check in arm["transfers"].items():
                transfers[f"{problem}/{case}/{target}/{side}"][check["status"]] += 1
                if "process" in check:
                    add_usage(timing["mapping"], check["process"])
        base, new = [score(problem, row[s]["objective"]) for s in SIDES]
        result = row["comparison"] = outcome(base, new)
        for key in (
            "all",
            problem,
            problem + "/" + case,
            ref,
            first + "_first",
            f"round-{p['repeat']}",
            f"{problem}/{case}/{first}_first",
            f"{problem}/{case}/round-{p['repeat']}",
        ):
            counts[key][result] += 1
        records[p["id"]] = row
        identifiers[ref, p["repeat"], case] = p["id"]
    differences = {"repeat": {}, "representation": {}}
    for (ref, r, case), key in identifiers.items():
        if r == 1:
            differences["repeat"][key] = variations(
                records[key], records[identifiers[ref, 2, case]]
            )
        if case == "main":
            differences["representation"][key] = variations(
                records[key], records[identifiers[ref, r, "equivalent"]]
            )
    return {
        "comparisons": counts,
        "transfers": transfers,
        "process_totals": timing,
        "differences": differences,
        "bounds": bounds,
        "records": records,
    }


def report(write):
    run(False)
    result = summarize(read(OUT, "plan.json"), read(OUT, "positions.json"))
    if write:
        save(OUT / "replay_analysis.py", binary(HERE, "replay_analysis.py"))
        save(OUT / "summary.json", result)
    require(
        binary(HERE, "replay_analysis.py") == binary(OUT, "replay_analysis.py")
        and same(read(OUT, "summary.json"), result),
        "summary differs",
    )
    print(len(result["records"]), "public pairs reconciled.")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] not in (["check"], ["summarize"]):
        raise SystemExit("check | summarize")
    report(sys.argv[1] == "summarize")
