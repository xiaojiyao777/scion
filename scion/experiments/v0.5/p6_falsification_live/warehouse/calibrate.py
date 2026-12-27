"""Offline discriminating contrasts for the two public Warehouse inputs."""

import argparse
import json
import os
from pathlib import Path

import pytest
from p6_discrimination import exercise
from p6_discrimination.warehouse.cases import (
    _VEHICLES,
    _fits,
    _initial,
    _label,
    _load,
    _partitions,
    _rebuild_costs,
)
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import require, same

from . import cases

HERE = Path(__file__).resolve().parent
FILES = (
    "p6_falsification_live/warehouse/cases.py",
    "p6_falsification_live/warehouse/calibrate.py",
    "p6_falsification_live/warehouse/design.md",
    "p6_discrimination/exercise.py",
    "p6_discrimination/warehouse/cases.py",
)


class Trial:
    def __init__(self, task):
        require(task in ("QY", "CQ"), "wrong task")
        first = task == "QY"
        self.QUESTION = cases.QUESTION if first else cases.B_QUESTION
        self.instances = cases.instances if first else cases.successor_instances

    def predictions(self):
        predictions = {}
        for code, data in self.instances().items():
            orders = data["orders"]
            groups, fleet = _initial(orders)
            start = _label(len(groups) - 1, sum(cost for _, cost in fleet))
            costs = _rebuild_costs(orders, fleet)
            predictions[code] = [start, _label(1, min(costs)) if costs else start]
        return predictions

    def validate(self, data):
        require(same(data, self.instances()), "different intervention")
        for code, instance in data.items():
            WarehousePublicObservationProvider().validate_input(instance)
            orders = instance["orders"]
            groups, fleet = _initial(orders)
            require(
                _load(orders) > 60
                and all(_load([o]) <= 14 for o in orders)
                and sum(o["declaration_amount"] for o in orders)
                <= instance["amount_limits"]["Ecuador,SEA"]
                and groups == [orders[:2], orders[2:5], orders[5:]]
                and _load(groups[0]) == {"A": 13, "S": 14, "F": 15}[code],
                "wrong capacity or grouping",
            )
            require(
                list(_partitions(orders))
                == [(orders[:2] + orders[3:5], [orders[2], orders[5]])]
                and bool(_rebuild_costs(orders, fleet)) == (code == "F"),
                "wrong reachable two-truck solution",
            )

    def check(self, code, instance, solution, checker):
        require(same(instance, self.instances()[code]), "wrong input")
        require(
            same(checker["schema_version"], 1)
            and checker["feasibility"] == checker["consistency"] == "pass"
            and checker["reason_codes"] == [],
            "invalid check",
        )
        orders = {o["order_id"]: o for o in instance["orders"]}
        assignment = {}
        loads = []
        cost = 0
        for vid, vehicle in solution["vehicles"].items():
            require(
                vehicle["vehicle_id"] == vid and vehicle["vehicle_type"] in _VEHICLES,
                "invalid vehicle",
            )
            ids = vehicle["order_ids"]
            if not ids:
                continue
            for oid in ids:
                require(
                    oid in orders and oid not in assignment, "unknown or repeated order"
                )
                assignment[oid] = vid
            group = [orders[oid] for oid in ids]
            cap, price = _VEHICLES[vehicle["vehicle_type"]]
            require(_fits(group, cap), "overload or pickup limit")
            loads.append(
                {"ids": ids, "pallets": _load(group), "type": vehicle["vehicle_type"]}
            )
            cost += price
        require(
            orders.keys() == assignment.keys() and assignment == solution["assignment"],
            "incomplete assignment",
        )
        require(
            same(
                checker["recomputed_objective"],
                {"subcategory_splits": len(loads) - 1, "total_cost": cost},
            ),
            "objective mismatch",
        )
        return {"observed": _label(len(loads) - 1, cost), "loads": loads}


def calibrate(mode, root, task):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(exercise, "PROBLEMS", {"wh": Trial(task)})
        mp.setattr(exercise, "HERE", HERE.parents[1])
        mp.setattr(exercise, "FILES", FILES)
        if mode == "run":
            exercise.run(root)
        return exercise.audit(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["audit", "run"])
    parser.add_argument("task", choices=["QY", "CQ"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    result = calibrate(args.mode, args.root.absolute(), args.task)
    print(json.dumps(result["contrasts"], indent=2, ensure_ascii=False))
