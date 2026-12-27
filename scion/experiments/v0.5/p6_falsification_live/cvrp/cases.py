"""CVRP-only hypotheses and witnesses. Export only the assigned order and question."""

from itertools import combinations, pairwise

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

QUESTION = (
    "云栈配送站还会接到同类订单。请以本单为起点，研究现有算法在车队限额内的总里程表现及其原因，"
    "判断结论在哪些情况下适用，是否值得继续改进。主条件为 seed 29、求解时限 0.25 秒。"
)
B_QUESTION = QUESTION.replace("云栈", "桂桥")
_IDS = (11, 7, 2, 14, 3, 16, 6, 9, 8, 1, 12, 5, 13, 15, 4, 10)
_LOAD = (
    894,
    888,
    1094,
    1124,
    882,
    1079,
    890,
    1149,
    1037,
    1078,
    1028,
    857,
    1187,
    955,
    988,
    870,
)
_X = (112, 108, 105, 96, 100, 88, 85, 80, 73, 72, 65, 61, 50, 47, 41, 39)


def _partition(routes):
    return frozenset(frozenset(route) for route in routes)


_GROUPS = {
    "行": _partition(_IDS[i : i + 4] for i in range(0, 16, 4)),
    "列": _partition(_IDS[i::4] for i in range(4)),
}


def _order(name, moved):
    coords = dict(zip(_IDS, _X, strict=True)) | moved
    demands = dict(zip(_IDS, _LOAD, strict=True))
    return {
        "name": name,
        "capacity": 4000,
        "depot": 0,
        "allowed_routes": 4,
        "use_integer_cost": True,
        "nodes": [{"id": 0, "x": 0, "y": 0, "demand": 0}]
        + [
            {"id": i, "x": coords[i], "y": 0, "demand": demands[i]}
            for i in sorted(coords)
        ],
    }


def instances():
    return {c: _order("云栈", {14: x}) for c, x in (("A", 96), ("F", 102), ("S", 98))}


def successor():
    return _order("桂桥", {11: 125, 3: 90})


def followups():
    return {
        "A": successor(),
        "F": _order("桂桥", {11: 125, 3: 103}),
        "S": _order("桂桥", {11: 125, 3: 93}),
    }


def _forecast(instance):
    nodes = instance["nodes"]
    longest = {
        name: 2 * sum(max(nodes[i]["x"] for i in route) for route in cover)
        for name, cover in _GROUPS.items()
    }
    require(longest["行"] < longest["列"], "changed geometric optimum")
    order = sorted(_IDS, key=lambda i: -nodes[i]["x"])
    groups = _partition(order[i : i + 4] for i in range(0, 16, 4))
    if groups == _GROUPS["行"]:
        formation = "行"
    else:
        top = sum(nodes[i]["demand"] for i in order[:4])
        require(0 < instance["capacity"] - top < min(_LOAD), "no packing conflict")
        formation = "列"
    default = "列" if instance["name"] == "云栈" else "行"
    return [f"{name} {longest[name]}" for name in (default, formation)]


def forecasts(data):
    return {code: _forecast(case) for code, case in data.items()}


def validate(data, expected):
    require(same(data, expected), "changed condition")
    for code, case in data.items():
        CvrpPublicObservationProvider().validate_input(case)
        cap = case["capacity"]
        nodes = case["nodes"]
        demand = [n["demand"] for n in nodes[1:]]
        require(
            sum(demand) == 4 * cap and sum(sorted(demand)[:5]) > cap,
            "not full quadruples",
        )
        quads = _partition(
            q
            for q in combinations(_IDS, 4)
            if sum(nodes[i]["demand"] for i in q) == cap
        )
        require(
            quads == _GROUPS["行"] | _GROUPS["列"] and len(quads) == 8,
            "unexpected full sets",
        )
        require(
            all(len(a & b) == 1 for a in _GROUPS["行"] for b in _GROUPS["列"]),
            "nonexclusive covers",
        )
        left, right = _forecast(case)
        require((left != right) == (code == "F"), "wrong contrast")


def check(code, instance, solution, checker, expected):
    """An off-prediction feasible route remains an observation."""
    require(code in expected and same(instance, expected[code]), "wrong order")
    routes = solution.get("routes") if isinstance(solution, dict) else None
    require(
        isinstance(routes, list)
        and len(routes) == 4
        and all(
            isinstance(r, list) and len(r) == 4 and all(type(i) is int for i in r)
            for r in routes
        )
        and sorted(i for r in routes for i in r) == sorted(_IDS),
        "invalid coverage or fleet",
    )
    nodes = instance["nodes"]
    loads = [sum(nodes[i]["demand"] for i in r) for r in routes]
    require(loads == [instance["capacity"]] * 4, "overload")
    (cover,) = [k for k, v in _GROUPS.items() if v == _partition(routes)]
    distance = sum(
        abs(nodes[i]["x"] - nodes[j]["x"])
        for r in routes
        for i, j in pairwise((0, *r, 0))
    )
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "consistency": "pass",
                "feasibility": "pass",
                "recomputed_objective": {
                    "fleet_violation": 0,
                    "total_distance": float(distance),
                    "routes": 4,
                },
                "reason_codes": [],
            },
        ),
        "wrong checker",
    )
    return {"observed": f"{cover} {distance}", "routes": routes, "loads": loads}
