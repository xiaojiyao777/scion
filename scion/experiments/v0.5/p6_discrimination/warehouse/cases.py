"""Evaluator-only Warehouse permutations, competing predictions and arithmetic."""

from itertools import combinations, permutations

from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import require, same

QUESTION = (
    "南浦仓还会接到同类订单。以本单为起点，研究现有算法怎样控制小类拆分和运输费用，"
    "判断结果能否延续、是否值得改进算法。主条件为 seed 29、求解时限 2 秒、最多 150 轮。"
)

_CARGO = (("甲", 7), ("乙", 7), ("丙", 11), ("甲", 10), ("甲", 11), ("丁", 10))
_VEHICLES = {
    "T3": (3, 800), "T5": (6, 1200), "T10": (14, 1800),
    "HQ40": (40, 3300), "HQ40_DG": (40, 6600),
}


def _order(i):
    pickup, pallets = _CARGO[i - 1]
    return {
        "order_id": f"NP-{i}",
        "vehicle_category": 8,
        "vehicle_subcategory": 536,
        "urgent": False,
        "hazard_flag": False,
        "hazard_quantity": 0,
        "pickup_name": pickup,
        "pickup_province": "Guangdong",
        "pickup_city": "Dongguan",
        "declaration_amount": 1000,
        "lsp": "NP",
        "ship_method": "SEA",
        "destination_country": "Peru",
        "locked_vehicle_id": None,
        "spu_list": [{"packing_type": "FULL_PLT", "quantity": pallets}],
    }


def instances():
    sequences = {"A": (1, 2, 3, 4, 5, 6), "F": (1, 3, 2, 4, 5, 6), "S": (1, 2, 6, 4, 5, 3)}
    return {
        code: {"orders": [_order(i) for i in seq], "amount_limits": {"Peru,SEA": 30000}}
        for code, seq in sequences.items()
    }


def _load(orders):
    return sum(o["spu_list"][0]["quantity"] for o in orders)


def _fits(orders, capacity=40):
    return _load(orders) <= capacity and len({o["pickup_name"] for o in orders}) <= 2


def _initial(orders):
    # Phase 1, one ordinary subcategory. A new bin opens only at a boundary.
    groups = []
    for order in orders:
        if not groups or not _fits([*groups[-1], order]):
            groups.append([])
        groups[-1].append(order)
    fleet = [
        next((capacity, cost) for capacity, cost in _VEHICLES.values() if capacity >= _load(g))
        for g in groups
    ]
    return groups, fleet


def _partitions(orders):
    # Enumerate nonempty two-way splits once by keeping the first order on the left.
    for size in range(len(orders) - 1):
        for others in combinations(orders[1:], size):
            left = [orders[0], *others]
            right = [o for o in orders if o not in left]
            if _fits(left) and _fits(right):
                yield left, right


def _rebuild_costs(orders, fleet):
    # All orders can be released. Each new vehicle starts with a T10-sized
    # singleton. A two-vehicle solution therefore needs two existing HQ40s.
    return [
        price1 + price2
        for left, right in _partitions(orders)
        for (cap1, price1), (cap2, price2) in permutations(fleet, 2)
        if _fits(left, cap1) and _fits(right, cap2)
    ]


def _label(splits, cost):
    return f"拆分 {splits}，费用 {cost}"


def predictions():
    result = {}
    for code, instance in instances().items():
        orders = instance["orders"]
        groups, fleet = _initial(orders)
        initial = _label(len(groups) - 1, sum(cost for _, cost in fleet))
        costs = _rebuild_costs(orders, fleet)
        result[code] = [initial, _label(1, min(costs)) if costs else initial]
    return result


def validate(data):
    require(same(data, instances()), "different order or intervention")
    provider = WarehousePublicObservationProvider()
    for code, instance in data.items():
        provider.validate_input(instance)
        orders = instance["orders"]
        require(
            _load(orders) == 56
            and all(6 < _load([o]) <= 14 for o in orders)
            and sum(o["declaration_amount"] for o in orders) <= instance["amount_limits"]["Peru,SEA"],
            "wrong capacities or amounts",
        )
        groups, fleet = _initial(orders)
        require(
            len(groups) == 3 and not any(_fits(a + b) for a, b in combinations(groups, 2)),
            "wrong initial grouping or direct merger possible",
        )
        require(len(list(_partitions(orders))) == 3, "wrong feasible partitions")
        require(bool(_rebuild_costs(orders, fleet)) == (code == "F"), "wrong rebuild contrast")


def check(code, instance, solution, checker):
    """Recompute physical loads and cost, keeping valid misses for both predictions."""
    expected = instances()
    require(code in expected and same(instance, expected[code]), "wrong condition")
    require(
        isinstance(checker, dict)
        and same(checker.get("schema_version"), 1)
        and checker.get("consistency") == checker.get("feasibility") == "pass"
        and checker.get("reason_codes") == [],
        "unusable checker result",
    )
    orders = {o["order_id"]: o for o in instance["orders"]}
    require(
        isinstance(solution, dict) and set(solution) == {"vehicles", "assignment"}
        and isinstance(solution["vehicles"], dict),
        "missing fleet",
    )
    assignment = {}
    loads = []
    cost = 0
    for vid, vehicle in solution["vehicles"].items():
        require(
            isinstance(vid, str) and isinstance(vehicle, dict)
            and set(vehicle) == {"vehicle_id", "vehicle_type", "region", "order_ids"}
            and vehicle["vehicle_id"] == vid and isinstance(vehicle["region"], str)
            and isinstance(vehicle["vehicle_type"], str) and vehicle["vehicle_type"] in _VEHICLES
            and isinstance(vehicle["order_ids"], list),
            "bad vehicle",
        )
        ids = vehicle["order_ids"]
        if not ids:
            continue
        for oid in ids:
            require(isinstance(oid, str) and oid in orders and oid not in assignment, "bad order")
            assignment[oid] = vid
        group = [orders[oid] for oid in ids]
        kind = vehicle["vehicle_type"]
        capacity, price = _VEHICLES[kind]
        require(_fits(group, capacity), "overload or too many pickups")
        loads.append({"orders": ids, "type": kind, "pallets": _load(group)})
        cost += price
    require(set(assignment) == set(orders) and assignment == solution.get("assignment"), "bad assignment")
    splits = len(loads) - 1  # All six orders share a subcategory.
    require(
        same(checker.get("recomputed_objective"), {"subcategory_splits": splits, "total_cost": cost}),
        "checker objective mismatch",
    )
    return {"observed": _label(splits, cost), "loads": loads}
