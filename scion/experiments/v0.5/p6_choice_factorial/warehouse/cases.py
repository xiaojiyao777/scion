"""Rongpu public order. Only the anchor and question enter the four campaigns."""

QUESTION = (
    "榕浦仓将持续接收类似订单。以这批货为起点，研究现有算法控制小类拆分和运输费用的表现，"
    "判断结论适用于哪些情况、是否值得改进算法。主条件为 seed 29、求解时限 2 秒、最多 150 轮。"
)


def _instance(last_pickup):
    return {
        "orders": [
            {
                "order_id": f"RP-{i}",
                "vehicle_category": 10,
                "vehicle_subcategory": 843,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"RP-{pickup}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 900,
                "lsp": "RP",
                "ship_method": "SEA",
                "destination_country": "Chile",
                "locked_vehicle_id": None,
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": count}],
            }
            for i, (pickup, count) in enumerate(
                zip(
                    "甲乙丙甲丙甲" + last_pickup, (7, 7, 8, 10, 10, 11, 13), strict=True
                ),
                start=1,
            )
        ],
        "amount_limits": {"Chile,SEA": 25000},
    }


def instances():
    return {
        "A": _instance("丁"),
        "F": _instance("甲"),
        "S": _instance("丙"),
    }
