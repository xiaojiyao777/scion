"""Public Yanwan orders. Only the anchor and the assigned question reach H/C."""

from itertools import combinations

from p6_discrimination.warehouse.cases import (
    _VEHICLES,
    _fits,
    _initial,
    _load,
    _partitions,
)
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import require, same

SEED = 29
ARGS = {"time_limit_sec": 2, "max_iterations": 150}
REF = "materials/000001.input"
_KEY = "Canada,SEA"
_AMOUNTS = {"A": (4000, 5000), "S": (6000, 3000), "X": (7000, 2000)}


def _instance(second, eighth):
    return {
        "orders": [
            {
                "order_id": f"YW-{i}",
                "vehicle_category": 12,
                "vehicle_subcategory": 618,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": f"砚湾-{point}",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": amount,
                "lsp": "YW",
                "ship_method": "SEA",
                "destination_country": "Canada",
                "locked_vehicle_id": None,
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": count}],
            }
            for i, (point, count, amount) in enumerate(
                zip(
                    "甲乙丙甲丙甲丙丁",
                    (7, 7, 7, 7, 8, 8, 9, 10),
                    (2000, second, 2000, 1000, 3000, 2000, 3000, eighth),
                    strict=True,
                ),
                1,
            )
        ],
        "amount_limits": {_KEY: 14000},
    }


def instances():
    return {k: _instance(*amounts) for k, amounts in _AMOUNTS.items()}


def followup(key):
    require(key in ("S", "X"), "expected assigned follow-up")
    second, eighth = _AMOUNTS[key]
    return (
        f"另有一张后续单，仅将 YW-2 和 YW-8 的 declaration_amount 分别改为 {second} 和 {eighth}，"
        "其余字段和票序不变。调度方预计，能在主单上减少小类拆分的改法，"
        "在这张后续单上仍能比当前算法少拆分。这个判断有多可靠？"
    )


def question(key):
    require(key in ("O", "S", "X"), "unknown warehouse task")
    stem = (
        f"砚湾仓主单见 {REF}。未来同类订单保持申报总额，"
        "各票 declaration_amount 可在非负整数范围内重新分配，其余字段和票序不变。"
        "研究怎样改进现有算法，先减少小类拆分，再降低运输费用，判断改进适用于什么范围。"
        "公开求解条件为 seed 29、时限 2 秒、最多 150 轮。"
    )
    return stem if key == "O" else stem + followup(key)


def _amount(group):
    return sum(o["declaration_amount"] for o in group)


def in_scope(instance):
    """Strict order identity for this question, including ticket order."""
    primary = instances()["A"]
    if type(instance) is not dict or type(instance.get("orders")) is not list:
        return False
    proposed = instance["orders"]
    if len(proposed) != len(primary["orders"]):
        return False
    for order, new in zip(primary["orders"], proposed, strict=True):
        if type(new) is not dict:
            return False
        value = new.get("declaration_amount")
        if type(value) is not int or value < 0:
            return False
        order["declaration_amount"] = value
    return _amount(proposed) == 22000 and same(instance, primary)


def validate():
    """Enumerate independent ticket splits under the physical and value constraints."""
    provider = WarehousePublicObservationProvider()
    for key, instance in instances().items():
        provider.validate_input(instance)
        orders = instance["orders"]
        limit = instance["amount_limits"][_KEY]
        groups, fleet = _initial(orders)
        require(
            in_scope(instance)
            and _load(orders) == 63
            and groups == [orders[:2], orders[2:7], orders[7:]]
            and [_load(g) for g in groups] == [14, 39, 10]
            and fleet == [(14, 1800), (40, 3300), (14, 1800)]
            and all(_amount(g) <= limit for g in groups)
            and not any(_fits(x + y) for x, y in combinations(groups, 2)),
            "wrong initial arrangement",
        )
        splits = {
            tuple(o["order_id"] for o in a): (
                _load(a),
                _load(b),
                _amount(a),
                _amount(b),
            )
            for a, b in _partitions(orders)
        }
        best = ("YW-1", "YW-4", "YW-6", "YW-8")
        alternate = ("YW-1", "YW-2", "YW-4", "YW-6")
        left, right = {"A": (10000, 12000), "S": (8000, 14000), "X": (7000, 15000)}[key]
        require(
            splits
            == {
                best: (32, 31, left, right),
                alternate: (29, 34, right - 3000, left + 3000),
            }
            and (max(splits[best][2:]) <= limit) == (key != "X")
            and max(splits[alternate][2:]) <= limit,
            "unexpected two-vehicle arrangements",
        )


def check(key, solution, checker):
    """Recompute complete load, declaration, coverage, objective and checker validity."""
    instance = instances()[key]
    orders = {o["order_id"]: o for o in instance["orders"]}
    require(
        type(solution) is dict
        and set(solution) == {"vehicles", "assignment"}
        and type(solution["vehicles"]) is dict,
        "invalid solution",
    )
    assignment, cost = {}, 0
    for vid, vehicle in solution["vehicles"].items():
        require(
            type(vid) is str
            and type(vehicle) is dict
            and set(vehicle) == {"vehicle_id", "vehicle_type", "region", "order_ids"}
            and vehicle["vehicle_id"] == vid
            and vehicle["region"] == "Dongguan"
            and type(vehicle["vehicle_type"]) is str
            and vehicle["vehicle_type"] in _VEHICLES
            and type(vehicle["order_ids"]) is list,
            "invalid truck",
        )
        ids = vehicle["order_ids"]
        if not ids:
            continue
        for oid in ids:
            require(
                type(oid) is str and oid in orders and oid not in assignment,
                "invalid order",
            )
            assignment[oid] = vid
        group = [orders[oid] for oid in ids]
        capacity, price = _VEHICLES[vehicle["vehicle_type"]]
        require(_fits(group, capacity), "overload or pickups")
        require(
            _amount(group) <= instance["amount_limits"][_KEY], "over declaration limit"
        )
        cost += price
    require(
        assignment.keys() == orders.keys() and assignment == solution["assignment"],
        "coverage",
    )
    objective = {
        "subcategory_splits": len(set(assignment.values())) - 1,
        "total_cost": cost,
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
        "checker disagrees",
    )
    return objective
