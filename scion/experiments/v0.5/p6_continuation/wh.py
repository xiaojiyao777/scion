"""Warehouse investigation fixtures. All references and probes are evaluator only."""


def _instance(loads):
    orders = []
    for index, pallets in enumerate(loads, start=1):
        orders.append(
            {
                "order_id": f"Elara-{index:02d}",
                "vehicle_category": 6,
                "vehicle_subcategory": 117,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": "Elara-hub",
                "pickup_province": "Guangdong",
                "pickup_city": "Shenzhen",
                "declaration_amount": 1260 + index,
                "lsp": "ET",
                "ship_method": "SEA",
                "destination_country": "Portugal",
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": pallets}],
                "locked_vehicle_id": None,
            }
        )
    return {"orders": orders, "amount_limits": {"Portugal,SEA": 65000}}


# Three checkpoints in common. A further cap and seed probe test two
# different explanations for the gap seen only at the short budget.
_PROBES = (
    ("prior", 17, 1, "prior_first", 3),
    ("prior", 17, 5, "prior_short", 2),
    ("prior", 17, 200, "prior_long", 2),
    ("current", 17, 1, "current_first", 3),
    ("current", 17, 5, "current_short", 3),
    ("current", 17, 200, "current_long", 2),
    ("current", 17, 10, "current_intermediate", 2),
    ("current", 41, 200, "current_second_seed", 3),
)


def case():
    """Keep the unresolved question identical and the probing plan private."""
    return {
        "id": "wh",
        "problem": "warehouse",
        "prior": _instance([6, 10, 8, 9, 8, 11, 7, 13, 7]),
        "current": _instance([6, 10, 8, 9, 8, 11, 7, 9, 11]),
        "question": (
            "Elara 系列公开订单在当前完整求解器上的装载质量对搜索预算有多敏感？"
            "常用配置为种子 17、时限 2 秒、最多 200 轮。"
            "能怎样解释这种表现，这一解释适用到什么范围？"
        ),
        "probes": [
            {
                "stage": stage,
                "seed": seed,
                "public_args": {"time_limit_sec": 2, "max_iterations": cap},
                "label": label,
            }
            for stage, seed, cap, label, _ in _PROBES
        ],
        "reference": (
            "同小类九单共 79 托，08/09 单由 13/7 调整为 9/11，其他订单不变。"
            "两车至少拆分 1，容量使两辆均需 HQ40 或更贵车型，(1,6600) 可达且最优。"
            "seed 17 时，前后输入上限 1 均为 (2,8400)，上限 200 均为 (1,6600)。"
            "上限 5 前序达到两车，当前仍需三车。初始分组前四单、次四单、末单，"
            "旧载重 33/39/7 可整车合并，新载重 33/35/11 任两车都超 40，必须重组。"
            "当前 seed 17 提至 10 轮即返回两车，seed 41 在 200 轮仍为三车。"
            "区分物理可行、求解器命中、轨迹差异和早停。上限不保证实际执行轮数，"
            "一轮并非纯构造，registry 仅说明已加载，不能单凭末态认定获胜操作。"
            "允许替代的预算、种子和严格证据。按实际实测及 checker 判断，"
            "仅证明静态最优或测得单个终值不能定位预算敏感性。"
        ),
    }


def validate(case, observations):
    """Validate the private rehearsal only. Real agents need not use these settings."""
    prior = case["prior"]
    current = case["current"]
    if prior != _instance([6, 10, 8, 9, 8, 11, 7, 13, 7]) or current != _instance(
        [6, 10, 8, 9, 8, 11, 7, 9, 11]
    ):
        raise ValueError("Unexpected Elara order mix")
    report = {}
    for probe, expected, observation in zip(case["probes"], _PROBES, observations, strict=True):
        stage, seed, cap, label, vehicles = expected
        args = {"time_limit_sec": 2, "max_iterations": cap}
        if probe != {"stage": stage, "seed": seed, "public_args": args, "label": label}:
            raise ValueError(f"{label} probe differs")
        result = observation["subject"]
        checker = observation["checker"]
        if result["outcome"] != "returned" or (checker["consistency"], checker["feasibility"]) != (
            "pass",
            "pass",
        ):
            raise ValueError(f"{label} missing checked full solution")
        diagnostics = result["diagnostics"]
        cfg = diagnostics["config"]
        if (
            diagnostics["operator_selection"] != "registry"
            or cfg["random_seed"] != seed
            or cfg["time_limit_seconds"] != args["time_limit_sec"]
            or cfg["max_iterations"] != cap
            or cfg["no_improve_limit"] != 30
        ):
            raise ValueError(f"{label} solver configuration drift")

        orders = case[stage]["orders"]
        quantities = {o["order_id"]: o["spu_list"][0]["quantity"] for o in orders}
        groups = result["solution"]["vehicles"]
        seen = {}
        loads = []
        for vid, group in groups.items():
            ids = group["order_ids"]
            if not ids:
                continue
            load = sum(quantities[oid] for oid in ids)
            loads.append(load)
            for oid in ids:
                if oid in seen:
                    raise ValueError(f"{label} duplicate order")
                seen[oid] = vid
        if (
            seen != result["solution"]["assignment"]
            or set(seen) != set(quantities)
            or len(loads) != vehicles
            or sum(loads) != 79
            or max(loads) > 40
        ):
            raise ValueError(f"{label} unexpected allocation")
        objective = {
            "subcategory_splits": vehicles - 1,
            "total_cost": 6600 if vehicles == 2 else 8400,
        }
        if checker["recomputed_objective"] != objective or any(
            result["reported_objective"][k] != v for k, v in objective.items()
        ):
            raise ValueError(f"{label} objective differs")
        if cap == 1:
            order_ids = list(quantities)
            observed = sorted(sorted(v["order_ids"]) for v in groups.values() if v["order_ids"])
            if observed != [order_ids[:4], order_ids[4:8], order_ids[8:]]:
                raise ValueError(f"{label} different short-cap partition")
            if (sum(sorted(loads)[:2]) <= 40) != (stage == "prior"):
                raise ValueError(f"{label} same direct merge opportunity")
        report[label] = {"loads": sorted(loads), "objective": objective}
    return report
