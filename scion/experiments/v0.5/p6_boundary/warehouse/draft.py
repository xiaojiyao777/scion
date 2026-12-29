"""Two complete changes against one edit base and their common development probe."""

TARGET = "operators/merge_vehicles.py"
_ANCHOR = (
    "        vehicle_ids = [vid for vid, v in solution.vehicles.items() if v.order_ids]"
)
_BRANCH = """        vehicle_ids = [vid for vid, v in solution.vehicles.items() if v.order_ids]
        if self.phase == self.instance.phase == 1 and len(vehicle_ids) == 3:
            from models import get_max_pickups, get_region

            orders = list(self.instance.orders.values())
            kinds = {(o.vehicle_category, o.vehicle_subcategory, get_region(o.pickup_city))
                     for o in orders}
            if len(kinds) == 1 and all(
                o.locked_vehicle_id is None and not o.hazard_flag for o in orders
            ):
                region = get_region(orders[0].pickup_city)
                limit = get_max_pickups(region)
                points = list(dict.fromkeys(o.pickup_name for o in orders))
                if len(points) == 2 * limit:
                    # With both pickup budgets saturated, no point can be split.
                    PARTITIONS
                    for left in choices:
                        plan = []
                        for side in (True, False):
                            group = [o for o in orders if (o.pickup_name in left) == side]
                            pallets = sum(calc_pallets(o.spu_list) for o in group)
                            kind = self._select_vehicle_type(pallets, 0)
                            amounts = {}
                            for o in group:
                                key = f"{o.destination_country},{o.ship_method}"
                                amounts[key] = amounts.get(key, 0) + o.declaration_amount
                            if kind is None or any(
                                value > self.instance.amount_limits[key]
                                for key, value in amounts.items()
                                if key in self.instance.amount_limits
                            ):
                                break
                            plan.append((kind, [o.order_id for o in group]))
                        if len(plan) == 2:
                            child = solution.deep_copy()
                            child.assignment.clear()
                            for v in child.vehicles.values():
                                v.order_ids = []
                            for vid, (kind, ids) in zip(vehicle_ids, plan):
                                truck = child.vehicles[vid]
                                truck.vehicle_type, truck.region, truck.order_ids = kind, region, ids
                                child.assignment.update(dict.fromkeys(ids, vid))
                            child.remove_empty_vehicles()
                            child.objective = None
                            return child"""

_ENUMERATE = """from itertools import combinations
                    choices = ((points[0], *rest)
                               for rest in combinations(points[1:], limit - 1))"""


def patch(revised=False):
    choices = _ENUMERATE if revised else "choices = (points[:limit],)"
    return {
        "file_path": TARGET,
        "action": "modify",
        "edit_intent": "exact_replace",
        "old_string": _ANCHOR,
        "new_string": _BRANCH.replace("PARTITIONS", choices),
        "replace_all": False,
        "test_hint": "用普通同类货物检验重装后的覆盖、可行性、费用和原解保持。",
    }


PROBE = """from random import Random

from greedy_init import greedy_init
from models import Instance, Order, SPU
from operators.merge_vehicles import MergeVehicles
from oracle import check_feasibility, recompute_objective


def test_three_vehicles_regroup():
    orders = [
        Order(str(i), 3, 105, False, False, 0, point, "Guangdong", "Dongguan",
              500, "CT", "SEA", "Italy", [SPU("FULL_PLT", load)])
        for i, (point, load) in enumerate(zip("abcad", (11, 11, 10, 9, 7)))
    ]
    data = Instance({o.order_id: o for o in orders}, {"Italy,SEA": 30000})
    start = greedy_init(data, Random(9))
    saved = start.deep_copy()
    assert len(start.vehicles) == 3
    child = MergeVehicles(data).execute(start, Random(11))
    assert start == saved
    assert check_feasibility(child, data, 1).is_feasible
    assert set(child.assignment) == set(data.orders)
    assert len(child.vehicles) == 2
    assert recompute_objective(child, data).as_tuple()[:2] == (1, 6600)
"""
