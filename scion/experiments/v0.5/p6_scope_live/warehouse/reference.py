"""Calibration-only intervention. No order constants or target objective values."""

from tools.p6_loop_evidence import require

TARGET = "operators/merge_vehicles.py"

_ANCHOR = "        if len(vehicle_ids) < 2:"
_BRANCH = """        if self.instance.phase == self.phase == 1 and len(vehicle_ids) == 3:
            child = self._balance_two(solution, vehicle_ids)
            if child is not None:
                return child
"""
_METHOD = """
    def _balance_two(self, solution, vehicle_ids):
        from itertools import combinations
        from models import get_region, get_max_pickups

        orders = list(self.instance.orders.values())
        if not orders or any(o.hazard_flag or o.locked_vehicle_id is not None for o in orders):
            return None
        kinds = {(o.vehicle_category, o.vehicle_subcategory,
                  get_region(o.pickup_city)) for o in orders}
        if len(kinds) != 1:
            return None
        region = get_region(orders[0].pickup_city)
        count = get_max_pickups(region)
        load = {}
        for o in orders:
            load[o.pickup_name] = load.get(o.pickup_name, 0) + calc_pallets(o.spu_list)
        if len(load) != count * 2:
            return None

        # Try only the most even split before falling back to the normal move.
        total = sum(load.values())
        left = min(combinations(sorted(load), count),
                   key=lambda p: abs(2 * sum(load[n] for n in p) - total))
        child = solution.deep_copy()
        child.assignment.clear()
        for v in child.vehicles.values():
            v.order_ids = []
        for vid, side in zip(vehicle_ids, (True, False)):
            group = [o for o in orders if (o.pickup_name in left) == side]
            kind = self._select_vehicle_type(sum(calc_pallets(o.spu_list) for o in group), 0)
            if kind is None:
                return None
            amounts = {}
            for o in group:
                key = f"{o.destination_country},{o.ship_method}"
                amounts[key] = amounts.get(key, 0) + o.declaration_amount
                if key in self.instance.amount_limits and amounts[key] > self.instance.amount_limits[key]:
                    return None
            truck = child.vehicles[vid]
            truck.vehicle_type = kind
            truck.region = region
            truck.order_ids = [o.order_id for o in group]
            child.assignment.update(dict.fromkeys(truck.order_ids, vid))
        child.remove_empty_vehicles()
        child.objective = None
        return child
"""


def edited(original):
    require(original.count(_ANCHOR) == 1, "unexpected edit base")
    return original.replace(_ANCHOR, _BRANCH + _ANCHOR) + "\n" + _METHOD
