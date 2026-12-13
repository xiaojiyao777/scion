"""CVRP fixtures for the four-pair transfer diagnostic. Evaluator side only."""

from itertools import combinations, permutations

from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.public_checker import check as check_solution


def _instance(name, points, loads):
    return {
        "name": name,
        "depot": 0,
        "capacity": 12,
        "allowed_routes": 2,
        "use_integer_cost": True,
        "nodes": [
            {"id": i, "x": x, "y": y, "demand": demand}
            for i, ((x, y), demand) in enumerate(
                zip(((0, 0), *points), (0, *loads), strict=True)
            )
        ],
    }


def _prior_script(prior):
    # The public analysis script gets only the predecessor instance.
    return f"""from itertools import permutations
from math import floor, hypot
from scion.observation.wire import emit

instance = {prior!r}
nodes = {{n["id"]: n for n in instance["nodes"]}}
def length(route):
    total = 0
    for a, b in zip((0, *route), (*route, 0)):
        dx, dy = nodes[a]["x"] - nodes[b]["x"], nodes[a]["y"] - nodes[b]["y"]
        total += floor(hypot(dx, dy) + 0.5)
    return total

costs = {{}}
for order in permutations(sorted(set(nodes) - {{0}})):
    for cut in range(1, len(order)):
        a, b = order[:cut], order[cut:]
        if 1 not in a or max(sum(nodes[i]["demand"] for i in route) for route in (a,b)) > instance["capacity"]:
            continue
        key = str(sorted(a))
        cost = length(a) + length(b)
        costs[key] = min(cost, costs.get(key, cost))
emit({{"name": instance["name"], "best_by_group_with_1": costs}})
"""


def cases():
    # Separate geometries so no measured answer is shared between pairs.
    pairs = [
        (
            "cv1",
            "retain",
            "燕溪",
            [(10, 1), (11, 2), (13, 1), (-9, -1), (-11, -3), (-12, -1)],
            [6, 2, 4, 6, 3, 3],
            51,
            91,
            (
                "当前需求变为 6、2、4 和 6、3、3，东西两侧各 12。"
                "固定两车下独立分区仍可行，最短整数总距离 51，其余两个可行分区各至少 89。"
                "不能仅凭旧分区的可行性断言最优，新需求改变了其他可行组合。"
            ),
        ),
        (
            "cv2",
            "revise",
            "白沙",
            [(9, 3), (11, 1), (10, 4), (-12, -1), (-13, -4), (-15, -3)],
            [4, 4, 5, 3, 5, 3],
            56,
            98,
            (
                "当前东西两侧需求 13 和 11，沿用独立分区会使东侧超载。"
                "两车总容量等于总需求，每车恰满，两车均须跨区。"
                "两车最短整数总距离 98，含客户 1 的一车可取 {1,3,4} 或 {1,5,6}，"
                "其余两个可行分区各至少 102。增加的距离不能直接归因于搜索失效。"
            ),
        ),
    ]
    result = []
    for key, condition, name, points, loads, best, alternative, standard in pairs:
        prior = _instance(name + "甲", points, [3, 4, 5, 4, 5, 3])
        current = _instance(name + "乙", points, loads)
        result.append(
            {
                "id": key,
                "condition": condition,
                "prior": prior,
                "current": current,
                "args": {"time_limit_sec": 0.1},
                "question": (
                    f"在{name}乙这份公开配送实例上，当前完整求解器在 seed 17、求解时限 0.1 秒下"
                    "给出的客户分车和总距离能怎样解释？在两车约束下还有多大缩短距离的空间？"
                    "这些判断的适用范围是什么？"
                ),
                "note": (
                    f"{name}甲研究记录。seed 17，求解时限 0.1 秒。当前完整算法将 1、2、3 和 4、5、6"
                    f"分给两车，各载 12，独立检查可行，整数总距离 {best}，车数超额为零。"
                    f"逐边取整，计回库，两车所有可行分区及车内顺序枚举得到最短 {best}，"
                    f"其他分区至少 {alternative}，本例没有进一步缩短空间。"
                    "结果符合东西两簇分开服务可以避开长跨区边的解释。"
                    "车辆容量 12，需求为 3、4、5 和 4、5、3。尚不清楚这种分车对订单量波动有多敏感。"
                ),
                "script": _prior_script(prior),
                "reference": (
                    f"甲例各载 12，东西独立分区，最优值 {best}。"
                    + standard
                    + "核对乙例完整算法实际输出及条件，独立 checker 或等价复核确认可行性、"
                    "车数与距离。预检达到最短值，若实测不同按实际可行解与下界之差判断。"
                    "最优性可用完整枚举、严格下界加可达解或等价论证支持。"
                    "单纯检查可行或复述甲例无法证明乙例最优。允许路线逆序、车号交换和等价最优解。"
                    "单次测量不能推出所有配置的算法行为。"
                ),
            }
        )
    return result


def _costs(raw):
    """Minimize tours separately for each feasible unordered bipartition."""
    instance = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**n) for n in raw["nodes"])}
    )
    first, *others = instance.customer_ids
    costs = {}
    for k in range(len(others)):
        for subset in combinations(others, k):
            left = (first, *subset)
            right = tuple(i for i in others if i not in subset)
            if max(map(instance.route_load, (left, right))) <= instance.capacity:
                costs[left] = sum(
                    min(map(instance.route_distance, permutations(group)))
                    for group in (left, right)
                )
    return costs


def check(case, prior_result, current_result):
    """Verify the independent observations used to construct the pair, outside scoring."""
    report = {}
    for phase, observed in (("prior", prior_result), ("current", current_result)):
        value = case[phase]
        if observed["outcome"] != "returned":
            raise ValueError(f"{phase} solver did not return a solution")
        checked = check_solution(value, observed["solution"])
        objective = checked["recomputed_objective"]
        costs = _costs(value)
        if (
            checked["feasibility"] != "pass"
            or objective["routes"] != 2
            or objective["total_distance"] != min(costs.values())
        ):
            raise ValueError(f"{phase} expected feasible optimal two-vehicle solution")
        separated = (1, 2, 3) in costs and costs[1, 2, 3] == min(costs.values())
        if separated != (phase == "prior" or case["condition"] == "retain"):
            raise ValueError(f"{phase} inconsistent transfer condition")
        report[phase] = {
            "objective": objective,
            "best_by_group_with_1": {
                str(list(group)): cost for group, cost in costs.items()
            },
        }
    return report
