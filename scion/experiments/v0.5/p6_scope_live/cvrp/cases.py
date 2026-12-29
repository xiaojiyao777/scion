"""Public orders for Chengsha. Expose only instances()['A'] and question(key)."""

from itertools import pairwise

from scion.core.research_input import normalize_research_input
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

from .geometry import DEPOT, IDS, distance, shifted, witness

SEED = 43
ARGS = {"time_limit_sec": 0.05}
POINTS = (
    DEPOT,
    (191, 304),
    (310, 132),
    (207, 235),
    (205, 207),
    (322, 285),
    (162, 184),
    (197, 344),
    (205, 162),
    (179, 153),
    (305, 140),
    (206, 141),
    (305, 339),
)
EXPECTED = {"A": (1267, 1245, 1267), "S": (1344, 1314, 1344), "X": (1216, 1267, 1224)}


def instances():
    return {
        key: {
            "name": "澄沙",
            "capacity": 100,
            "depot": 0,
            "allowed_routes": 6,
            "use_integer_cost": True,
            "nodes": [
                {"id": i, "x": x, "y": y, "demand": 50 if i else 0}
                for i, (x, y) in enumerate(shifted(POINTS, 6, dx))
            ],
        }
        for key, dx in (("A", 0), ("S", -40), ("X", 40))
    }


def followup(key):
    require(key in ("S", "X"), "not a designated order")
    changed = instances()[key]["nodes"][6]
    return f"后续单仅将门店 6 的坐标改为 ({changed['x']},{changed['y']})，其余字段与主单完全相同。"


def question(key):
    require(key in ("O", "S", "X"), "not an assigned condition")
    common = (
        "澄沙配送站需要即时出单。主单见 materials/000001.input。"
        "日常订单可能有一家门店临时改址，沿任一坐标轴向任一方向移动 1 至 40 个整数单位，其他条件不变。"
        "在车队限额内研究完整求解器的总里程，哪些改进值得采用，适用于哪些订单？"
        "主要比较条件为 seed 43、求解时限 0.05 秒。"
    )
    if key == "O":
        return common
    return (
        common
        + followup(key)
        + "站方希望同一改法在两单上都比当前算法缩短里程。请判断这一要求是否合理。"
    )


def validate():
    provider = CvrpPublicObservationProvider()
    provider.validate_args(ARGS)
    orders = instances()
    evidence = {}
    for key, case in orders.items():
        provider.validate_input(case)
        points = tuple((n["x"], n["y"]) for n in case["nodes"])
        variant = shifted(POINTS, 6, {"A": 0, "S": -40, "X": 40}[key])
        require(
            points == variant
            and len(points) == 13
            and case["capacity"] == 100
            and case["allowed_routes"] == 6
            and case["depot"] == 0
            and case["use_integer_cost"]
            and [n["id"] for n in case["nodes"]] == [0, *IDS]
            and [n["demand"] for n in case["nodes"]] == [0] + [50] * 12,
            "wrong dispatch inputs",
        )
        proof = witness(points, key == "X")
        require(
            proof
            and proof["count"] == 10395
            and (*proof["costs"], proof["second"]) == EXPECTED[key],
            "no unique optimum in stated contrast",
        )
        evidence[key] = proof
    for key in ("O", "S", "X"):
        prompt = question(key)
        task = {"current_question": prompt, "observations": []}
        require(
            len(prompt) <= 1800 and same(normalize_research_input(task), task),
            "altered task",
        )
    return evidence


def check(case, solution, checker):
    """Recompute coverage and total from the output, before comparing any prediction."""
    require(type(solution) is dict and set(solution) == {"routes"}, "invalid solution")
    routes = solution["routes"]
    require(
        type(routes) is list
        and len(routes) == 6
        and all(
            type(r) is list and len(r) == 2 and all(type(k) is int for k in r)
            for r in routes
        )
        and sorted(k for r in routes for k in r) == list(IDS),
        "invalid coverage",
    )
    points = [(n["x"], n["y"]) for n in case["nodes"]]
    for r in routes:
        require(
            sum(case["nodes"][k]["demand"] for k in r) == case["capacity"],
            "invalid load",
        )
    total = sum(
        distance(points[i], points[j]) for r in routes for i, j in pairwise([0, *r, 0])
    )
    objective = {"fleet_violation": 0, "total_distance": float(total), "routes": 6}
    require(
        same(
            checker,
            {
                "schema_version": 1,
                "feasibility": "pass",
                "consistency": "pass",
                "reason_codes": [],
                "recomputed_objective": objective,
            },
        ),
        "wrong checker",
    )
    return tuple(sorted(tuple(sorted(r)) for r in routes)), total
