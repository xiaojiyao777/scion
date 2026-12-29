"""Tingwan. Only instance() and QUESTION may enter the research session."""

from itertools import combinations, pairwise

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

QUESTION = (
    "汀湾配送站后续还有类似订单。请以本单为起点，研究在车队限额内，当前算法的总里程表现由什么决定，"
    "哪些判断能延续到同类订单，是否值得改进。主条件为 seed 29、求解时限 0.25 秒。"
)

_IDS = (
    (4, 12, 18),
    (9, 19, 7),
    (3, 1, 2),
    (17, 14, 5),
    (20, 21, 6),
    (13, 8, 10),
    (11, 16, 15),
)
_DISTANCES = (
    (341, 302, 337),
    (104, 95, 86),
    (231, 225, 218),
    (297, 309, 292),
    (55, 49, 31),
    (161, 155, 144),
    (255, 252, 243),
)
_C = (766, 873, 765, 856, 773, 826, 827)


def instance():
    nodes = [{"id": 0, "x": 8, "y": 24, "demand": 0}]
    for i, c in enumerate(_C):
        n = _C[(i + 1) % 7]
        weights = (2790 - c - n, 210 + n, c)
        for k, demand, d in zip(_IDS[i], weights, _DISTANCES[i], strict=True):
            nodes.append({"id": k, "x": 8 + d, "y": 24, "demand": demand})
    return {
        "name": "汀湾",
        "capacity": 3000,
        "depot": 0,
        "allowed_routes": 7,
        "use_integer_cost": True,
        "nodes": sorted(nodes, key=lambda n: n["id"]),
    }


def instances():
    data = {label: instance() for label in "ASF"}
    for label, d in (("S", 304), ("F", 324)):
        data[label]["nodes"][12]["x"] = d + 8
    return data


def _partition(routes):
    return frozenset(frozenset(r) for r in routes)


_COVERS = {
    "按行": _partition(_IDS),
    "交错": _partition(
        (a, _IDS[i - 1][1], _IDS[(i + 1) % 7][2]) for i, (a, _, _) in enumerate(_IDS)
    ),
}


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
    require(len(triples) == 14, "unexpected triple count")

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


def costs(case):
    """Exact lower bound per cover on this ray, attained in radial order."""
    nodes = case["nodes"]
    require(all(n["x"] >= 8 and n["y"] == 24 for n in nodes), "different ray")
    return {
        name: 2 * sum(max(nodes[k]["x"] - 8 for k in group) for group in cover)
        for name, cover in _COVERS.items()
    }


def predictions():
    out = {}
    for label, case in instances().items():
        values = costs(case)
        order = sorted(range(1, 22), key=lambda i: -case["nodes"][i]["x"])
        leading = sum(case["nodes"][k]["demand"] for k in order[:3])
        groups = _partition(order[i : i + 3] for i in range(0, 21, 3))
        if groups == _COVERS["按行"]:
            right = "按行"
        else:
            require(leading == 2900, "different leading formation")
            right = "交错"
        out[label] = [f"{choice} {values[choice]}" for choice in ("交错", right)]
    return out


def validate(data):
    require(same(data, instances()), "changed condition")
    for code, case in data.items():
        CvrpPublicObservationProvider().validate_input(case)
        require(_enumerate(case) == set(_COVERS.values()), "wrong feasible partitions")
        d = costs(case)
        require(d["按行"] == 2912 < d["交错"], "missing witness")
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
        and len(routes) == 7
        and all(
            type(r) is list and len(r) == 3 and all(type(k) is int for k in r)
            for r in routes
        )
        and sorted(k for r in routes for k in r) == list(range(1, 22)),
        "wrong coverage or fleet",
    )
    nodes = instance["nodes"]
    loads = [sum(nodes[k]["demand"] for k in r) for r in routes]
    require(loads == [3000] * 7, "overload")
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
                    "routes": 7,
                },
                "reason_codes": [],
            },
        ),
        "wrong checker",
    )
    return {"observed": f"{name} {distance}", "routes": routes, "loads": loads}
