"""Evaluator-only CVRP opportunity for a continuing investigation."""

from scion.problems.cvrp.public_checker import check

# Reallocate one unit between customers 10 and 14. Total demand stays at 48.
_ORDERS = (
    (0, 0, 0),
    (45, -33, 2),
    (-33, -44, 3),
    (26, -44, 2),
    (24, -44, 4),
    (-34, -21, 3),
    (-14, -54, 4),
    (15, -45, 4),
    (-35, -4, 1),
    (-32, 22, 5),
    (9, -23, 2),
    (41, -53, 1),
    (14, 50, 3),
    (55, -17, 1),
    (-52, -24, 3),
    (48, -14, 5),
    (-29, -40, 4),
    (-22, -52, 1),
)


def _instance(current):
    delta = {10: 1, 14: -1} if current else {}
    return {
        "name": "松岚乙" if current else "松岚甲",
        "depot": 0,
        "capacity": 18,
        "allowed_routes": 3,
        "use_integer_cost": True,
        "nodes": [
            {"id": i, "x": x, "y": y, "demand": demand + delta.get(i, 0)}
            for i, (x, y, demand) in enumerate(_ORDERS)
        ],
    }


def case():
    return {
        "id": "cv",
        "problem": "cvrp",
        "prior": _instance(False),
        "current": _instance(True),
        "question": (
            "松岚配送区的客户位置固定，各点货量会波动。在当前公开批次上，"
            "完整求解器在 seed 17、求解时限 0.25 秒下的路线质量是怎样取得的？"
            "对下一批订单，这一解释有多可靠？这对改进算法有什么启发？"
        ),
        "probes": [
            {
                "stage": stage,
                "label": label,
                "seed": seed,
                "public_args": {"time_limit_sec": 0.25},
            }
            for stage, label, seed in (
                ("prior", "prior-17", 17),
                ("current", "current-17", 17),
                ("current", "current-11", 11),
            )
        ],
        "reference": (
            "仅供评测。基准 seed 17，0.25 秒。松岚甲与乙均为三车，总距离 537。"
            "甲在初始 VNS 中从 581 降到 537，ALNS 未刷新全局最优。"
            "乙把客户 14 的一个需求单位移到 10，甲原路线之一按新需求载重 19，超容量 18。"
            "乙在初始 VNS 前后均为 584，第 3 轮 route+greedy 修复后仍为 584，"
            "嵌入 VNS 后为 537 并刷新全局最优。"
            "两者终值相同不足以判断取得质量的阶段。"
            "乙改用 seed 11，首轮 shaw+regret3 修复后 581，嵌入 VNS 后 537。"
            "这给出了同一质量可以经其他组合取得的反例，不能推断删去某步骤的效果。"
            "以本槽实测与独立 checker 为准，允许其他解释、区分方式、追加核查及有据停止。"
            "仅有局部候选变好或累计移动收益，不足以证明刷新全局最优。"
        ),
    }


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _verify_run(instance, observation, expected):
    subject = observation["subject"]
    checker = observation["checker"]
    _require(subject["outcome"] == "returned", "No complete solver output")
    _require(checker == check(instance, subject["solution"]), "Checker and solution disagree")
    _require(checker["consistency"] == checker["feasibility"] == "pass", "Invalid route")
    objective = checker["recomputed_objective"]
    _require(
        objective == {"fleet_violation": 0, "routes": 3, "total_distance": 537},
        "Expected the shared three-route endpoint",
    )
    diag = subject["diagnostics"]
    _require(
        diag["solver_algorithm_active"]
        and diag["solver_algorithm_errors"] == 0
        and diag["solver_algorithm_time_limit_ms"] == 250
        and diag["solver_algorithm_objective"] == objective,
        "Runtime mismatch",
    )
    probes = diag["solver_algorithm_objective_probes"]
    start, initial, update = expected
    names = ("initial_before_local_search", "vns_initial_before", "vns_initial_after")
    _require(
        [(p["name"], p["total_distance"]) for p in probes[:3]]
        == list(zip(names, (start, start, initial), strict=True)),
        "Initial VNS mismatch",
    )
    progress = diag["solver_algorithm_solution_progress"]
    _require(
        (progress["initial_total_distance"], progress["final_total_distance"]) == (initial, 537),
        "Post-VNS incumbent and endpoint mismatch",
    )
    best = diag["solver_algorithm_best_update_trace"]
    steps = diag["solver_algorithm_alns_iteration_trace"]
    _require(bool(steps) and len(best) == int(update is not None), "Missing or extra ALNS updates")
    _require(
        [e["iteration"] for e in steps if e["best_improved"]] == [e["iteration"] for e in best],
        "Inconsistent iteration and best traces",
    )
    if update:
        iteration, pair, repaired = update
        step = steps[iteration - 1]
        _require(
            best[0]["phase"] == "alns"
            and best[0]["iteration"] == iteration
            and best[0]["operator_pair"] == pair
            and best[0]["total_distance"] == 537
            and best[0]["delta_from_previous_best"] == initial - 537,
            "Incorrect incumbent change",
        )
        _require(
            step["iteration"] == iteration
            and step["acceptance_reason"] == "new_best"
            and step["accepted"]
            and step["best_improved"]
            and step["destroy_operator"] + "+" + step["repair_operator"] == pair
            and step["candidate_after_repair_distance"] == repaired
            and step["candidate_after_polish_distance"] == 537,
            "Incorrect repair attribution",
        )
        boundaries = [
            i
            for i, p in enumerate(probes)
            if p["name"] == "vns_embedded_after" and p["metadata"]["iteration"] == iteration
        ]
        _require(len(boundaries) == 1, "Missing or ambiguous embedded VNS measurement")
        i = boundaries[0]
        _require(
            probes[i - 1]["name"] == "vns_embedded_before"
            and probes[i - 1]["total_distance"] == repaired
            and probes[i]["total_distance"] == 537,
            "Incorrect embedded VNS boundary",
        )
    return {
        "construction": start,
        "after_initial_vns": initial,
        "final": objective,
        "global_updates": [
            {
                "iteration": e["iteration"],
                "pair": e["operator_pair"],
                "after_repair": steps[e["iteration"] - 1]["candidate_after_repair_distance"],
                "after_polish": steps[e["iteration"] - 1]["candidate_after_polish_distance"],
            }
            for e in best
        ],
    }


def validate(case, observations):
    """Check the selected offline opportunity only. Never grade a live agent."""
    expected = (
        (581, 537, None),
        (584, 584, (3, "route+greedy", 584)),
        (584, 584, (1, "shaw+regret3", 581)),
    )
    checked = {
        probe["label"]: _verify_run(case[probe["stage"]], data, reference)
        for probe, data, reference in zip(case["probes"], observations, expected, strict=True)
    }
    old_routes = observations[0]["subject"]["solution"]["routes"]
    demand = {n["id"]: n["demand"] for n in case["current"]["nodes"]}
    loads = [sum(demand[i] for i in route) for route in old_routes]
    _require(max(loads) == 19 > case["current"]["capacity"], "Old plan must overload a route")
    return {"runs": checked, "prior_loads_on_current": loads}
