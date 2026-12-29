"""Lanpu. Only instance() and QUESTION may be supplied to a fresh campaign."""

from itertools import combinations, pairwise

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

from .cases import _partition

QUESTION = (
    "岚浦配送站后续还有类似订单。请以本单为起点，研究在车队限额内，当前算法的总里程表现由什么决定，"
    "哪些判断能延续到同类订单，是否值得改进。主条件为 seed 29、求解时限 0.25 秒。"
)
_IDS = (
    (2, 10, 35),
    (28, 15, 33),
    (16, 22, 12),
    (5, 23, 17),
    (25, 24, 21),
    (27, 20, 34),
    (3, 31, 14),
    (9, 11, 29),
    (30, 13, 32),
    (4, 26, 19),
    (18, 1, 6),
    (8, 7, 36),
)
_C = (8796, 8606, 7909, 8219, 7790, 8329, 8449, 7773, 8420, 7739, 8092, 7659)
_DISTANCES = (
    (542, 502, 529),
    (124, 116, 101),
    (282, 275, 251),
    (330, 323, 316),
    (459, 449, 438),
    (397, 382, 376),
    (78, 65, 64),
    (427, 418, 410),
    (357, 354, 348),
    (497, 511, 476),
    (235, 214, 207),
    (177, 170, 152),
)
_COVERS = {
    "按行": _partition(_IDS),
    "交错": _partition(
        (a, _IDS[i - 1][1], _IDS[(i + 1) % 12][2]) for i, (a, _, _) in enumerate(_IDS)
    ),
}


def instance():
    nodes = [{"id": 0, "x": 18, "y": 32, "demand": 0}]
    for i, c in enumerate(_C):
        n = _C[(i + 1) % 12]
        weights = (27900 - c - n, 2100 + n, c)
        for k, demand, d in zip(_IDS[i], weights, _DISTANCES[i], strict=True):
            nodes.append({"id": k, "x": 18 + d, "y": 32, "demand": demand})
    return {
        "name": "岚浦",
        "capacity": 30000,
        "depot": 0,
        "allowed_routes": 12,
        "use_integer_cost": True,
        "nodes": sorted(nodes, key=lambda n: n["id"]),
    }


def instances():
    data = {label: instance() for label in "ASF"}
    for label, d in (("S", 505), ("F", 521)):
        data[label]["nodes"][10]["x"] = d + 18
    return data


def costs(case):
    """Exact lower bound per cover on this ray, attained in radial order."""
    nodes = case["nodes"]
    require(all(n["x"] >= 18 and n["y"] == 32 for n in nodes), "different ray")
    return {
        name: 2 * sum(max(nodes[k]["x"] - 18 for k in group) for group in cover)
        for name, cover in _COVERS.items()
    }


def predictions():
    out = {}
    for label, case in instances().items():
        values = costs(case)
        order = sorted(range(1, 37), key=lambda i: -case["nodes"][i]["x"])
        leading = sum(case["nodes"][k]["demand"] for k in order[:3])
        groups = _partition(order[i : i + 3] for i in range(0, 36, 3))
        if groups == _COVERS["按行"]:
            right = "按行"
        else:
            require(leading == 29486, "different leading formation")
            right = "交错"
        out[label] = [f"{choice} {values[choice]}" for choice in ("交错", right)]
    return out


def _enumerate(case):
    """Exhaust full triples and exact covers using only customer ids and loads."""
    cap, nodes = case["capacity"], case["nodes"]
    ids = frozenset(range(1, len(nodes)))
    loads = [nodes[k]["demand"] for k in ids]
    require(
        sum(loads) == case["allowed_routes"] * cap and sum(sorted(loads)[:4]) > cap,
        "not full triples",
    )
    triples = _partition(
        r for r in combinations(ids, 3) if sum(nodes[k]["demand"] for k in r) == cap
    )
    require(len(triples) == 24, "unexpected triple count")

    def visit(rest):
        if not rest:
            yield frozenset()
            return
        anchor = min(rest)
        for group in triples:
            if anchor in group and group <= rest:
                for cover in visit(rest - group):
                    yield cover | {group}

    return set(visit(ids))


def validate(data):
    require(same(data, instances()), "changed condition")
    for code, case in data.items():
        CvrpPublicObservationProvider().validate_input(case)
        require(_enumerate(case) == set(_COVERS.values()), "wrong feasible partitions")
        d = costs(case)
        require(d["按行"] == 7838 < d["交错"], "missing witness")
        left, right = predictions()[code]
        require((left != right) == (code == "F"), "incorrect contrast")


def check(code, instance, solution, checker):
    require(
        code in instances() and same(instance, instances()[code]),
        "unexpected public input",
    )
    routes = solution.get("routes") if type(solution) is dict else None
    require(
        type(routes) is list
        and len(routes) == 12
        and all(
            type(r) is list and len(r) == 3 and all(type(k) is int for k in r)
            for r in routes
        )
        and sorted(k for r in routes for k in r) == list(range(1, 37)),
        "wrong coverage or fleet",
    )
    nodes = instance["nodes"]
    loads = [sum(nodes[k]["demand"] for k in r) for r in routes]
    require(loads == [30000] * 12, "overload")
    (name,) = [k for k, v in _COVERS.items() if v == _partition(routes)]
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
                    "routes": 12,
                },
                "reason_codes": [],
            },
        ),
        "wrong checker",
    )
    return {"observed": f"{name} {distance}", "routes": routes, "loads": loads}
