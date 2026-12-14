"""Two predeclared public inputs. No study state, selection or execution."""

import random

LOCAL = "materials/000001.input"
NAMES = {"cv": "云汀配送", "wh": "青岚"}
PROBLEMS = {"cv": "cvrp", "wh": "warehouse"}
ARGS = {"cv": {"time_limit_sec": 0.25}, "wh": {"max_iterations": 150, "time_limit_sec": 2}}
PROMPTS = {
    "cv": "这批订单保持车队和载重约束，目标是缩短总路线。主条件为 seed=29，求解入口 time_limit_sec=0.25，指算法预算。",
    "wh": "这批订单按原目标先减少同小类的分车，再降低运输成本。主条件为 seed=29，求解入口 time_limit_sec=2、max_iterations=150，保持原有解池宽度和最多 6,000 次搜索提案。",
}
TASK = (
    "在这个预算下，你能让当前完整求解器做得更好吗？我们希望得到可供正式评价的算法实现，"
    "并了解它相对原算法在相同订单、种子和求解预算下的实际表现，还有哪些条件会让你的判断失效。"
    "研究方向、如何取证和是否提交由你决定。如果证据不足或不值得继续，也可以说明依据并结束研究。"
)


def delivery():
    rng = random.Random(2026121415)
    demands = 2 * [2, 3, 4, 5, 6] + 2 * [2, 4, 6, 8]
    rng.shuffle(demands)
    nodes = [{"id": 0, "x": 43, "y": 37, "demand": 0}]
    seen = {(43, 37)}
    for i, demand in enumerate(demands, 1):
        point = rng.randrange(144), rng.randrange(109)
        while point in seen:
            point = rng.randrange(144), rng.randrange(109)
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


def loading():
    rows = []
    pallets = (12, 14, 8, 11, 8, 6, 12, 9)
    cartons = (13, 17, 20, 14, 9, 12, 22, 15)
    for i, (site, n, boxes) in enumerate(zip("ACBACCAB", pallets, cartons, strict=True), 1):
        rows.append(
            {
                "order_id": f"Qinglan-{i:02}",
                "vehicle_category": 4,
                "vehicle_subcategory": 253,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"Qinglan-{site}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 287 * n + 9 * boxes,
                "lsp": "QL",
                "ship_method": "SEA",
                "destination_country": "Finland",
                "locked_vehicle_id": None,
                "spu_list": [
                    {"packing_type": "FULL_PLT", "quantity": n - (boxes + 7) // 8},
                    {"packing_type": "FULL_CTN", "quantity": boxes - 4},
                    {"packing_type": "LOOSE_CTN", "quantity": 4},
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
