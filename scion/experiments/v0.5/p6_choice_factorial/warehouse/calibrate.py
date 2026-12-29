"""Offline calibration and read-only audit of the Rongpu problem."""

import argparse
import json
import os
from itertools import combinations
from pathlib import Path

import pytest
from p6_discrimination import exercise
from p6_discrimination.warehouse.cases import (
    _fits,
    _initial,
    _label,
    _load,
    _partitions,
)
from p6_falsification_live.warehouse.calibrate import Trial as WarehouseTrial
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import require, same

from . import cases

HERE = Path(__file__).resolve().parents[2]
FILES = (
    "p6_choice_factorial/warehouse/cases.py",
    "p6_choice_factorial/warehouse/calibrate.py",
    "p6_choice_factorial/warehouse/design.md",
    "p6_discrimination/exercise.py",
    "p6_discrimination/warehouse/cases.py",
    "p6_falsification_live/warehouse/calibrate.py",
    "p6_counterevidence/conditions.py",
    "p6_counterevidence/exercise.py",
)


class Trial(WarehouseTrial):
    """Reuse the single-subcategory solution check, replace the contrast."""

    def __init__(self):
        self.QUESTION = cases.QUESTION
        self.instances = cases.instances

    def predictions(self):
        result = {}
        for code, instance in self.instances().items():
            groups, fleet = _initial(instance["orders"])
            start = _label(len(groups) - 1, sum(price for _, price in fleet))
            merge = any(_fits(a + b) for a, b in combinations(groups, 2))
            result[code] = [start, _label(1, 6600) if merge else start]
        return result

    def validate(self, data):
        require(same(data, self.instances()), "different intervention")
        for code, instance in data.items():
            WarehousePublicObservationProvider().validate_input(instance)
            orders = instance["orders"]
            groups, fleet = _initial(orders)
            require(
                _load(orders) == 66
                and all(6 < _load([o]) <= 14 for o in orders)
                and sum(o["declaration_amount"] for o in orders)
                <= instance["amount_limits"]["Chile,SEA"]
                and groups == [orders[:2], orders[2:6], orders[6:]]
                and fleet == [(14, 1800), (40, 3300), (14, 1800)]
                and [_load(group) for group in groups] == [14, 39, 13],
                "wrong capacities or grouping",
            )
            require(
                len({o["pickup_name"] for o in orders}) == (4 if code == "A" else 3)
                and _fits(groups[0] + groups[2]) == (code == "F")
                and (orders[:2] + [orders[3], orders[5]], orders[2::2])
                in list(_partitions(orders)),
                "wrong pickup contrast or missing two-truck solution",
            )


def calibrate(mode, root):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(exercise, "PROBLEMS", {"wh": Trial()})
        mp.setattr(exercise, "HERE", HERE)
        mp.setattr(exercise, "FILES", FILES)
        if mode == "run":
            exercise.run(root)
        return exercise.audit(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["audit", "run"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    result = calibrate(args.mode, args.root.absolute())
    print(json.dumps(result["contrasts"], indent=2, ensure_ascii=False))
