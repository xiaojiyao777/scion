"""Evaluator-only CVRP conditions, predictions and independent arithmetic."""

from itertools import combinations

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

QUESTION = (
    "青堤片区今后还会有同类配送单。以本单为起点，研究现有求解器在不超车队限额的条件下能把总里程"
    "控制到什么程度，判断结果能否延续、是否值得改进算法。主条件为 seed 29、求解时限 0.25 秒。"
)

_ROWS = ((1, 2, 3), (4, 5, 6), (7, 8, 9))
_COLUMNS = tuple(zip(*_ROWS, strict=True))
_GROUPS = {_ROWS: "行", _COLUMNS: "列"}


def instances():
    demands = (0, 22, 24, 44, 31, 39, 20, 37, 27, 26)
    conditions = {}
    for code, site in (("A", 50), ("F", 70), ("S", 55)):
        positions = (0, 90, 80, 40, 65, 85, site, 60, 20, 15)
        conditions[code] = {
            "name": "青堤",
            "capacity": 90,
            "depot": 0,
            "allowed_routes": 3,
            "use_integer_cost": True,
            "nodes": [
                {"id": i, "x": x, "y": 0, "demand": demands[i]}
                for i, x in enumerate(positions)
            ],
        }
    return conditions


def _costs(instance):
    # Each group can visit customers in increasing x, attaining the radial bound.
    nodes = instance["nodes"]
    return {
        groups: 2 * sum(max(nodes[i]["x"] for i in route) for route in groups)
        for groups in _GROUPS
    }


def _label(groups, distance):
    return f"{_GROUPS[groups]} {distance}"


def predictions():
    result = {}
    for code, instance in instances().items():
        costs = _costs(instance)
        shortest = min(costs, key=costs.get)
        result[code] = [
            _label(shortest, costs[shortest]),
            _label(_COLUMNS, costs[_COLUMNS]),
        ]
    return result


def _partitions(instance):
    capacity = instance["capacity"]
    demands = [n["demand"] for n in instance["nodes"]]
    require(sum(demands) == 3 * capacity, "three full routes required")
    require(sum(sorted(demands[1:])[:4]) > capacity, "four customers could fit")
    triples = [
        group
        for group in combinations(range(1, 10), 3)
        if sum(demands[i] for i in group) == capacity
    ]
    return {
        groups for groups in combinations(triples, 3) if len(set().union(*groups)) == 9
    }


def validate(data):
    require(same(data, instances()), "different order or intervention")
    provider = CvrpPublicObservationProvider()
    for code, instance in data.items():
        provider.validate_input(instance)
        require(_partitions(instance) == set(_GROUPS), "unexpected feasible partition")
        # On this ray, savings are twice the nearer point's coordinate.
        nodes = sorted(instance["nodes"][1:], key=lambda n: -n["x"])
        require([n["id"] for n in nodes[:2]] == [1, 5], "first merger changed")
        require(
            all(n["demand"] != 29 for n in nodes[2:]),
            "first merger could fill a route",
        )
        costs = _costs(instance)
        require(costs[_ROWS] != costs[_COLUMNS], "tied optimum")
        require((costs[_ROWS] < costs[_COLUMNS]) == (code == "F"), "wrong crossover")


def check(code, instance, solution, checker):
    """Keep feasible misses as observations even when neither model fits."""
    expected = instances()
    require(code in expected and same(expected[code], instance), "wrong condition")
    routes = solution.get("routes") if isinstance(solution, dict) else None
    require(
        isinstance(routes, list)
        and len(routes) == 3
        and all(isinstance(r, list) and all(type(i) is int for i in r) for r in routes)
        and sorted(i for route in routes for i in route) == list(range(1, 10)),
        "invalid customer coverage or fleet",
    )
    nodes = instance["nodes"]
    loads = [sum(nodes[i]["demand"] for i in route) for route in routes]
    require(max(loads) <= instance["capacity"], "overload")
    groups = tuple(sorted(tuple(sorted(route)) for route in routes))
    require(groups in _GROUPS, "unexpected partition")
    distance = sum(
        abs(nodes[i]["x"] - nodes[j]["x"])
        for route in routes
        for i, j in zip([0, *route], [*route, 0], strict=True)
    )
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "consistency": "pass",
                "feasibility": "pass",
                "recomputed_objective": {
                    "routes": 3,
                    "fleet_violation": 0,
                    "total_distance": float(distance),
                },
                "reason_codes": [],
            },
        ),
        "checker result mismatch",
    )
    return {"observed": _label(groups, distance), "routes": routes, "loads": loads}
