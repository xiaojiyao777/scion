"""Second offline CVRP calibration. Only the question and A are task material."""

from itertools import combinations, pairwise
from math import isqrt

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

QUESTION = (
    "望津配送站要为沿线客户安排配送，后续还会有相似订单。请以本单为起点，研究现有算法在车队限额内"
    "怎样控制总里程，判断结果能否延续、是否值得改进。主条件为 seed 29、求解时限 0.25 秒。"
)


def instances():
    return {
        code: {
            "name": "望津",
            "capacity": 10,
            "depot": 0,
            "allowed_routes": 2,
            "use_integer_cost": True,
            "nodes": [
                {"id": 0, "x": 0, "y": 0, "demand": 0},
                {"id": 1, "x": 30, "y": -17, "demand": 6},
                {"id": 2, "x": 30, "y": y, "demand": 4},
                {"id": 3, "x": 30, "y": 6, "demand": 6},
                {"id": 4, "x": 30, "y": 16, "demand": 4},
            ],
        }
        for code, y in (("A", -6), ("F", 1), ("S", -4))
    }


def _edge(nodes, i, j):
    square = sum((nodes[i][axis] - nodes[j][axis]) ** 2 for axis in ("x", "y"))
    return (isqrt(4 * square) + 1) // 2


def _distance(nodes, routes):
    return sum(
        _edge(nodes, i, j) for route in routes for i, j in pairwise((0, *route, 0))
    )


def _label(routes, distance):
    pairs = sorted("".join(map(str, sorted(route))) for route in routes)
    return f"{'+'.join(pairs)}，{distance}"


def _predict(instance):
    nodes, cap = instance["nodes"], instance["capacity"]
    demands = [n["demand"] for n in nodes[1:]]
    require(sum(demands) == 2 * cap and sum(sorted(demands)[:3]) > cap, "not two pairs")
    savings = {
        (i, j): _edge(nodes, 0, i) + _edge(nodes, 0, j) - _edge(nodes, i, j)
        for i, j in combinations(range(1, 5), 2)
        if nodes[i]["demand"] + nodes[j]["demand"] <= cap
    }
    highest = max(savings.values())
    edges = [pair for pair, value in savings.items() if value == highest]
    require(len(edges) == 1, "ambiguous first merge")

    # A full, unordered two-route cover consists of two disjoint eligible edges.
    costs = {
        (a, b): _distance(nodes, (a, b))
        for a, b in combinations(savings, 2)
        if set(a).isdisjoint(b)
    }
    require(set(costs) == {((1, 2), (3, 4)), ((1, 4), (2, 3))}, "different covers")
    require(nodes[2]["demand"] == nodes[4]["demand"], "not an equal-load swap")
    require(len(set(costs.values())) == 2, "no strict preference")
    anchored = [group for group in costs if edges[0] in group]
    require(len(anchored) == 1, "first merge does not define a unique cover")
    first = anchored[0]
    # The only other cover is reachable by swapping 2 and 4.
    best = min(costs, key=costs.get)
    return [_label(first, costs[first]), _label(best, costs[best])]


def predictions():
    return {code: _predict(instance) for code, instance in instances().items()}


def validate(data):
    require(same(data, instances()), "wrong input or intervention")
    provider = CvrpPublicObservationProvider()
    for code, instance in data.items():
        provider.validate_input(instance)
        left, right = _predict(instance)
        require((left != right) == (code == "F"), "wrong contrast")


def check(code, instance, solution, checker):
    expected = instances()
    require(code in expected and same(expected[code], instance), "wrong condition")
    routes = solution.get("routes") if isinstance(solution, dict) else None
    require(
        isinstance(routes, list)
        and len(routes) == 2
        and all(
            isinstance(r, list) and len(r) == 2 and all(type(i) is int for i in r)
            for r in routes
        )
        and sorted(i for r in routes for i in r) == [1, 2, 3, 4],
        "invalid customer coverage or fleet",
    )
    nodes = instance["nodes"]
    loads = [sum(nodes[i]["demand"] for i in r) for r in routes]
    require(loads == [instance["capacity"]] * 2, "overloaded route")
    distance = _distance(nodes, routes)
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "consistency": "pass",
                "feasibility": "pass",
                "recomputed_objective": {
                    "fleet_violation": 0,
                    "routes": 2,
                    "total_distance": float(distance),
                },
                "reason_codes": [],
            },
        ),
        "checker result mismatch",
    )
    return {"observed": _label(routes, distance), "routes": routes, "loads": loads}
