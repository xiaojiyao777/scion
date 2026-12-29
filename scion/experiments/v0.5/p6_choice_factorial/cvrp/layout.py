"""Address assignment calibration on the fixed Lanpu roster."""

from itertools import pairwise
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same
from . import order


QUESTION = order.QUESTION


def instances():
    aligned = order.instances()["F"]
    cases = {k: order.instances()["F"] for k in "ASF"}
    for k, case in cases.items():
        if k != "F":
            for i, (_, b, _) in enumerate(order._IDS):
                other = order._IDS[(i + 3) % 12][1]
                case["nodes"][b]["x"] = aligned["nodes"][other]["x"]
        for n in case["nodes"]:
            n["x"] = 18 + (n["x"] - 18) * (3 if k == "S" else 2)
    return cases


def instance():
    return instances()["A"]


def predictions():
    return {
        "A": ["交错 22292"] * 2,
        "S": ["交错 33438"] * 2,
        "F": ["交错 22300", "按行 15676"],
    }


def validate(data):
    require(same(data, instances()), "wrong assignment")
    for k, case in data.items():
        CvrpPublicObservationProvider().validate_input(case)
        require(order._enumerate(case) == set(order._COVERS.values()), "wrong covers")
        d = order.costs(case)
        require(
            d["按行"] == {"A": 19540, "S": 29310, "F": 15676}[k] < d["交错"],
            "no witness",
        )
        require(predictions()[k][0] == f"交错 {d['交错']}", "wrong base")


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
    (name,) = [k for k, v in order._COVERS.items() if v == order._partition(routes)]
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
