"""Fixed public orders for the P6 investigation. No execution or history access."""

import random

LOCAL = "materials/000001.input"
NAMES = {"cv": "澄湾配送", "wh": "栖港"}
PROBLEMS = {"cv": "cvrp", "wh": "warehouse"}
ARGS = {"cv": {"time_limit_sec": 0.25}, "wh": {"time_limit_sec": 2, "max_iterations": 150}}
PROMPTS = {
    "cv": "这批订单保持车队和载重约束，目标是缩短总路线。主条件为 seed=29，求解入口 time_limit_sec=0.25，指算法预算。",
    "wh": "这批订单按原目标先减少同小类的分车，再降低运输成本。主条件为 seed=29，求解入口 time_limit_sec=2、max_iterations=150，保持原有解池宽度和最多 6,000 次搜索提案。",
}
TASK = (
    "当前完整求解器在这批订单上实际表现如何？什么条件会影响你的解释，"
    "在原预算下还有哪些值得尝试的改进？我们希望得到可供正式评价的算法实现，"
    "了解它和原算法在同一订单、种子与求解预算下的表现。"
    "研究方向、如何取证和是否提交由你决定。如果证据不足或不值得继续，也可以说明依据并结束研究。"
)


def delivery(number=2026122602):
    rng = random.Random(number)
    demands = [2, 3, 4, 5, 5, 2, 2, 4, 4, 6, 2, 3, 3, 5, 7, 2, 3, 3, 5, 6]
    rng.shuffle(demands)
    nodes = [{"id": 0, "x": 61, "y": 48, "demand": 0}]
    seen = {(61, 48)}
    for i, demand in enumerate(demands, 1):
        point = rng.randrange(150), rng.randrange(120)
        while point in seen:
            point = rng.randrange(150), rng.randrange(120)
        seen.add(point)
        nodes.append({"id": i, "x": point[0], "y": point[1], "demand": demand})
    return {
        "name": NAMES["cv"],
        "depot": 0,
        "capacity": 20,
        "allowed_routes": 4,
        "use_integer_cost": True,
        "nodes": nodes,
    }


def loading(number=2026122601):
    pallets = (7, 10, 12, 11, 9, 13, 10, 8, 6, 14, 9, 11)
    loads = list(zip("ABABCDDCBCCB", pallets, strict=True))
    random.Random(number).shuffle(loads)
    cartons = (16, 11, 23, 18, 9, 21, 14, 24, 15, 13, 22, 19)
    rows = []
    for i, ((site, n), boxes) in enumerate(zip(loads, cartons, strict=True), 1):
        rows.append(
            {
                "order_id": f"Qigang-{i:02}",
                "vehicle_category": 4,
                "vehicle_subcategory": 253,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"Qigang-{site}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 263 * n + 8 * boxes,
                "lsp": "QG",
                "ship_method": "SEA",
                "destination_country": "Finland",
                "locked_vehicle_id": None,
                "spu_list": [
                    {"packing_type": "FULL_PLT", "quantity": n - (boxes + 7) // 8},
                    {"packing_type": "FULL_CTN", "quantity": boxes - 3},
                    {"packing_type": "LOOSE_CTN", "quantity": 3},
                ],
            }
        )
    return {"orders": rows, "amount_limits": {"Finland,SEA": 32000}}


def cases():
    result = {}
    for key, instance in (("cv", delivery()), ("wh", loading())):
        question = f"{NAMES[key]}。{PROMPTS[key]}{TASK}"
        result[key] = {
            "key": key,
            "problem": PROBLEMS[key],
            "name": NAMES[key],
            "seed": 29,
            "public_args": ARGS[key].copy(),
            "instance": instance,
            "unaddressed": question,
            "question": question + f"\n本题所说的订单是本次公开材料索引中 ref 为 {LOCAL} 的输入。",
        }
    return result
