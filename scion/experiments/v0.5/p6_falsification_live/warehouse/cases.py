"""Warehouse orders. Only the current anchor and question enter an H task."""

_SUFFIX = (
    "将持续接收类似订单。以这批货为起点，研究现有算法控制小类拆分和运输费用的表现，"
    "判断结论适用于哪些情况、是否值得改进算法。主条件为 seed 29、求解时限 2 秒、最多 150 轮。"
)
QUESTION = "清樾仓" + _SUFFIX
B_QUESTION = "潮桥仓" + _SUFFIX


def _instance(code, quantities, delta):
    return {
        "orders": [
            {
                "order_id": f"{code}-{i}",
                "vehicle_category": 9,
                "vehicle_subcategory": 657,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"{code}-{pickup}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 800,
                "lsp": code,
                "ship_method": "SEA",
                "destination_country": "Ecuador",
                "locked_vehicle_id": None,
                "spu_list": [
                    {
                        "packing_type": "FULL_PLT",
                        "quantity": count + (delta if i == 2 else 0),
                    }
                ],
            }
            for i, (pickup, count) in enumerate(
                zip("甲乙丙甲甲丁", quantities, strict=True), start=1
            )
        ],
        "amount_limits": {"Ecuador,SEA": 22000},
    }


def _orders(code, quantities):
    return {
        condition: _instance(code, quantities, delta)
        for condition, delta in (("A", 0), ("F", 2), ("S", 1))
    }


def instances():
    return _orders("QY", (7, 6, 12, 11, 11, 14))


def successor_instances():
    return _orders("CQ", (8, 5, 14, 12, 10, 13))


def successor():
    return successor_instances()["A"]
