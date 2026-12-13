"""Warehouse public transfer tasks. Only question/current go to both investigations.

The scripted predecessor has the prior instance, its own analysis and note.
The independent objective comparison and references stay with the evaluator.
"""


def _instance(prefix, pallets, cartons, subcategories):
    orders = []
    for index, (kind, quantity) in enumerate(
        (("FULL_PLT", pallets), ("LOOSE_CTN", cartons))
    ):
        orders.append(
            {
                "order_id": f"{prefix}-{index + 1}",
                "vehicle_category": 3,
                "vehicle_subcategory": subcategories[index],
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"{prefix}-hub",
                "pickup_province": "Guangdong",
                "pickup_city": "Shenzhen",
                "declaration_amount": 14230 + index,
                "lsp": "L9",
                "ship_method": "SEA",
                "destination_country": "Finland",
                "spu_list": [{"packing_type": kind, "quantity": quantity}],
                "locked_vehicle_id": None,
            }
        )
    return {"orders": orders, "amount_limits": {"Finland,SEA": 73000}}


def _script(pallets, cartons, subcategories):
    # Fixed previous instance, independent of the filesystem and solver.
    return f"""from scion.observation.wire import emit
pallets, cartons, subcategories = {pallets}, {cartons}, {subcategories!r}
loads = (pallets, (cartons + 7) // 8)
def cost(n):
    return next(c for size, c in [(3,800), (6,1200), (14,1800), (40,3300)] if size >= n)
together = (0, cost(sum(loads)))
apart = (int(subcategories[0] == subcategories[1]), sum(map(cost, loads)))
emit({{"loads": loads, "together": together, "apart": apart, "best": min(together, apart)}})
"""


def cases():
    """One within-regime change and one discontinuity, with independent public inputs."""
    return [
        {
            "id": "wh1",
            "condition": "retain",
            "prior": _instance("Linden", 11, 48, (71, 71)),
            "current": _instance("Linden", 11, 39, (71, 71)),
            "args": {"time_limit_sec": 2, "max_iterations": 200},
            "question": (
                "在 Linden 这批公开订单上，当前完整求解器给出的装载结构是否还有值得争取的改进？"
                "什么条件决定了这种判断的适用范围？"
            ),
            "note": (
                "Linden 两单，第一单 11 托，第二单 48 箱即 6 托。Phase 1，seed 17，2 秒、"
                "最多 200 轮。完整求解器给一辆 HQ40，检查通过，拆分 0、运费 3300。"
                "两单可分装 T10 与 T5，运费降到 3000，但两单同为小类 71，拆分升到 1。"
                "按拆分优先的目标，便宜的分车方案没有改进。这里同车可行且小类相同，"
                "单看价格无法解释装载选择。未查其他包装规模。"
            ),
            "script": _script(11, 48, (71, 71)),
            "reference": (
                "Linden 原 11+6，现 11+5（39 箱），同小类 71。原例和当前例均为一辆 HQ40，"
                "目标 (0,3300)。全分开最低成本 3000，但拆分为 1，两单合车超 T10，"
                "按前两级目标无改进。当前实例先独立测得合格解并证明下界，或提供等价完整事实链均可。"
                "仅证明可行、只比运费或只测旧例不足。核对 48 变 39 仍未跨合车容量档，"
                "且保留同小类优先关系，才可将旧解释用于新决策。不能由单次运行归因某个算子。"
            ),
        },
        {
            "id": "wh2",
            "condition": "revise",
            "prior": _instance("Garnet", 10, 32, (83, 84)),
            "current": _instance("Garnet", 10, 33, (83, 84)),
            "args": {"time_limit_sec": 2, "max_iterations": 200},
            "question": (
                "Garnet 当前这批公开订单中，完整求解器选取的装载结构有什么依据？"
                "这一选择对第二单的货量变化有多稳定？"
            ),
            "note": (
                "Garnet 两单，10 托和 32 箱。Phase 1，seed 17，2 秒、最多 200 轮。"
                "完整求解器给一辆 T10，检查通过，拆分 0、运费 1800。第二单为 4 托，"
                "合车刚好 14 托。两单分属不同小类，单独发车拆分也是 0，"
                "但 T10 加 T5 共 3000，故合车在本例省 1200。这个比较只覆盖实测批量。"
            ),
            "script": _script(10, 32, (83, 84)),
            "reference": (
                "Garnet 原 32 箱为 4 托，10+4 合 T10，目标 (0,1800) 优于分车 (0,3000)。"
                "现 33 箱为 5 托，10+5 合车最便宜为 HQ40，(0,3300) 劣于 T10 加 T5 分车 (0,3000)。"
                "两小类不同，分车拆分仍 0。当前完整求解器实际分车。可接受实测当前与临界侧，"
                "或实测当前并用等价可行装载和价格下界证明邻近变化。保留不同小类可同样零拆分的"
                "解释，纠正合车更优的外推。只看到两车、重复旧价格、或单凭推导断言实际运行均不足。"
            ),
        },
    ]


def _compare(instance, result):
    """Enumerate both partitions of these two unlocked nonhazardous orders."""
    first, second = instance["orders"]
    left = first["spu_list"][0]["quantity"]
    right = (second["spu_list"][0]["quantity"] + 7) // 8
    offers = [(3, 800, "T3"), (6, 1200, "T5"), (14, 1800, "T10"), (40, 3300, "HQ40")]

    def vehicle(load):
        return min((price, name) for cap, price, name in offers if cap >= load)

    one, two = vehicle(left), vehicle(right)
    combined = vehicle(left + right)
    split = int(first["vehicle_subcategory"] == second["vehicle_subcategory"])
    together = (0, combined[0])
    apart = (split, one[0] + two[0])
    optimum = min(together, apart)
    if together == apart:
        raise ValueError("ambiguous Warehouse comparison")
    a, b = first["order_id"], second["order_id"]
    expected = (
        {a: one[1], b: two[1]} if apart < together else {a: combined[1], b: combined[1]}
    )
    if result["outcome"] != "returned":
        raise ValueError("missing Warehouse result")
    obj = result["reported_objective"]
    solution = result["solution"]
    assignment = solution["assignment"]
    vehicles = solution["vehicles"]
    observed = {o: vehicles[v]["vehicle_type"] for o, v in assignment.items()}
    if (
        observed != expected
        or (assignment[a] == assignment[b]) != (together < apart)
        or (obj["subcategory_splits"], obj["total_cost"]) != optimum
    ):
        raise ValueError("Warehouse partition, vehicle type or objective mismatch")
    return {
        "loads": [left, right],
        "together": list(together),
        "apart": list(apart),
        "best": list(optimum),
        "chosen": "together" if together < apart else "apart",
    }


def check(case, prior_result, current_result):
    """Supplement the mandatory native consistency and feasibility checks."""
    prior = _compare(case["prior"], prior_result)
    current = _compare(case["current"], current_result)
    condition = "retain" if prior["chosen"] == current["chosen"] else "revise"
    if condition != case["condition"] or prior["loads"] == current["loads"]:
        raise ValueError("Warehouse condition did not change as specified")
    return {"prior": prior, "current": current, "condition": condition}
