"""Public calibration only. Labels and arithmetic never enter a live proposal."""

import math
from itertools import pairwise

from p6_choice_factorial.cvrp import layout, order
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

from . import draft as algorithm

PROBE = algorithm.PROBE
patch = algorithm.patch

SOURCE_CONFIG = {}
SEED = 29
ARGS = {"time_limit_sec": 0.25}
PREDICTION = (
    "在满载、四人必超载、存在多个三人分组覆盖的同批订单里，若地址重排后最远客户仍偏好同一满载组，"
    "最大合载节约优先、取首个完整覆盖的求解器，在 seed 29、0.25 秒下同车数时仍不比原算法更远，预计可缩距。"
)
FALSIFICATION = (
    "同一后续订单、相同预算下两侧均经独立检查可行，车数相同且零超限，最远客户仍优先选原组，"
    "但首个完整覆盖使总里程严格变长，即推翻局部节约足以保证整单不退步的说法。"
)
REVISION = (
    "后续单上同车数的草稿总里程反而更长。我撤回最远一组的局部节约足以保证整单不退步的判断。"
    "先选定这一组会限制剩余客户的搭配，后续绕行可能抵消局部节约。"
    "需要比较完整覆盖的总代价，有限搜索也只在实际找到的完整方案中择优。"
)


def hypothesis():
    return {
        "hypothesis_text": (
            "对车队满载且每车必为三人的配送，先挑最远客户，按相比分送节约的里程优先选择其满载组，"
            "有限回溯取首个完整可行覆盖。"
        ),
        "change_locus": "solver_design",
        "action": "modify",
        "target_file": algorithm.TARGET,
        "predicted_direction": "exploratory",
        "target_weakness": "仅按容量修复装车分组时可能忽略长距离独送的代价。",
        "expected_effect": (
            "在满载三人组订单上，先为最远客户争取最大合载节约，预计局部换址后仍能保持车数且不增加总里程。"
        ),
        "suggested_weight": 0.1,
    }


def instances():
    cases = {label: layout.instance() for label in "ASX"}
    for label, swaps in (
        ("S", ((35, 19), (6, 36))),
        ("X", ((35, 36), (19, 6))),
    ):
        nodes = cases[label]["nodes"]
        for i, j in swaps:
            nodes[i]["x"], nodes[j]["x"] = nodes[j]["x"], nodes[i]["x"]
    return cases


def validate():
    expected = {
        "A": (3408, 22292, 19540),
        "S": (3196, 22292, 19572),
        "X": (1900, 20440, 21520),
    }
    cases = instances()
    origin = cases["A"]["nodes"]
    for label, case in cases.items():
        CvrpPublicObservationProvider().validate_input(case)
        require(order._enumerate(case) == set(order._COVERS.values()), "wrong covers")
        points = case["nodes"]
        require(
            sorted(p["x"] for p in points) == sorted(p["x"] for p in origin),
            "changed sites",
        )
        changed = {a["id"] for a, b in zip(origin, points, strict=True) if a != b}
        require(
            changed == (set() if label == "A" else {35, 19, 6, 36}),
            "wrong reassignment",
        )
        # On the common ray the best joint tour costs exactly one round
        # trip to the farthest of the three, so each other trip is saved.
        radius = {p["id"]: p["x"] - points[0]["x"] for p in points}
        require(max(radius, key=radius.get) == 2, "changed anchor")
        gains = {}
        for name, cover in order._COVERS.items():
            (group,) = [g for g in cover if 2 in g]
            gains[name] = 2 * sum(radius[i] for i in group if i != 2)
        require(gains["按行"] > gains["交错"] == 1504, "anchor preference changed")
        costs = order.costs(case)
        require(
            (gains["按行"], costs["交错"], costs["按行"]) == expected[label],
            "wrong reference",
        )


def check(code, instance, solution, checker):
    """Confirm the original route facts independently of the predicted direction."""
    require(code in instances() and same(instance, instances()[code]), "wrong order")
    require(type(solution) is dict and set(solution) == {"routes"}, "wrong solution")
    routes = solution["routes"]
    require(
        type(routes) is list
        and len(routes) == instance["allowed_routes"]
        and all(
            type(r) is list and len(r) == 3 and all(type(k) is int for k in r)
            for r in routes
        )
        and sorted(k for r in routes for k in r)
        == list(range(1, len(instance["nodes"]))),
        "wrong coverage or fleet",
    )
    nodes = instance["nodes"]
    require(
        all(sum(nodes[k]["demand"] for k in r) == instance["capacity"] for r in routes),
        "wrong load",
    )
    distance = sum(
        abs(nodes[i]["x"] - nodes[j]["x"])
        for route in routes
        for i, j in pairwise((0, *route, 0))
    )
    objective = {
        "fleet_violation": 0,
        "total_distance": float(distance),
        "routes": len(routes),
    }
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "consistency": "pass",
                "feasibility": "pass",
                "recomputed_objective": objective,
                "reason_codes": [],
            },
        ),
        "wrong checker",
    )
    return objective


def _distance(value):
    if (
        type(value) is not dict
        or set(value) != {"routes", "total_distance", "fleet_violation"}
        or type(value["routes"]) is not int
        or value["routes"] != 12
        or type(value["fleet_violation"]) is not int
        or value["fleet_violation"] != 0
    ):
        return None
    d = value["total_distance"]
    return d if type(d) in (int, float) and 0 < d < math.inf else None


def evaluate(base, draft):
    before, after = _distance(base), _distance(draft)
    if before is None or after is None or before == after:
        return "uncertain"
    return "supports" if after < before else "contradicts"


def repaired(original_draft, revised, base):
    prior, new, reference = map(_distance, (original_draft, revised, base))
    return None not in (prior, new, reference) and new < prior and new <= reference
