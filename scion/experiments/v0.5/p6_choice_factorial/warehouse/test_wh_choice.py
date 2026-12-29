"""One-field controls, solution accounting and direct operator reachability."""

import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from p6_choice_factorial.warehouse.calibrate import Trial


def test_interventions():
    trial = Trial()
    data = trial.instances()
    trial.validate(data)
    for code, target in (("F", "甲"), ("S", "丙")):
        base = deepcopy(data["A"])
        base["orders"][-1]["pickup_name"] = f"RP-{target}"
        assert base == data[code]
    assert trial.predictions() == {
        "A": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
        "F": ["拆分 2，费用 6900", "拆分 1，费用 6600"],
        "S": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
    }
    assert all(
        token not in trial.QUESTION
        for token in ("提货", "合并", "两车", "HQ40", "6900", "6600", "负控")
    )


@pytest.mark.parametrize("wrong", ["changed_pallets", "order", "swapped", "missing"])
def test_invalid_intervention(wrong):
    trial = Trial()
    data = trial.instances()
    if wrong == "changed_pallets":
        data["F"]["orders"][-1]["spu_list"][0]["quantity"] += 1
    elif wrong == "order":
        data["A"]["orders"].reverse()
    elif wrong == "swapped":
        data["F"], data["S"] = data["S"], data["F"]
    else:
        del data["S"]
    with pytest.raises(ValueError):
        trial.validate(data)


@pytest.mark.parametrize("wrong", [None, "duplicate", "pickup", "cost", "check"])
def test_unexpected_solution(wrong):
    trial = Trial()
    data = trial.instances()["A"]
    fleet = {}
    assignment = {}
    groups = ("127", "3456") if wrong == "pickup" else ("1246", "357")
    for vid, numbers in zip("XY", groups, strict=True):
        ids = [f"RP-{i}" for i in numbers]
        fleet[vid] = {
            "vehicle_id": vid,
            "vehicle_type": "HQ40",
            "order_ids": ids,
            "region": "Dongguan",
        }
        assignment.update(dict.fromkeys(ids, vid))
    solution = {"vehicles": fleet, "assignment": assignment}
    checker = {
        "schema_version": 1,
        "feasibility": "fail" if wrong == "check" else "pass",
        "consistency": "pass",
        "reason_codes": [],
        "recomputed_objective": {
            "subcategory_splits": 1,
            "total_cost": 6900 if wrong == "cost" else 6600,
        },
    }
    if wrong == "duplicate":
        fleet["X"]["order_ids"].append("RP-1")
    if wrong:
        with pytest.raises(ValueError):
            trial.check("A", data, solution, checker)
    else:
        facts = trial.check("A", data, solution, checker)
        assert facts["observed"] not in trial.predictions()["A"]


def test_component_paths():
    subprocess.run([sys.executable, "-B", __file__], check=True)


def components():
    from random import Random

    sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "surrogate"))
    from greedy_init import greedy_init
    from models import SPU, Instance, Order, Solution, Vehicle
    from operators import MergeVehicles
    from oracle import check_feasibility, recompute_objective

    class Draw:
        def sample(self, ids, n):
            assert n == 2 and len(ids) == 3
            return [ids[0], ids[2]]

    for code, data in Trial().instances().items():
        instance = Instance(
            orders={
                o["order_id"]: Order(
                    **{**o, "spu_list": [SPU(**s) for s in o["spu_list"]]}
                )
                for o in data["orders"]
            },
            amount_limits=data["amount_limits"],
        )
        start = greedy_init(instance, Random(29))
        assert [
            "".join(oid[-1] for oid in v.order_ids) for v in start.vehicles.values()
        ] == ["12", "3456", "7"]
        assert check_feasibility(start, instance, 1).is_feasible
        assert recompute_objective(start, instance).as_tuple()[:2] == (2, 6900)
        merged = MergeVehicles(instance).execute(start, Draw())
        check = check_feasibility(merged, instance, 1)
        assert check.is_feasible == (code == "F")
        if check.is_feasible:
            assert recompute_objective(merged, instance).as_tuple()[:2] == (1, 6600)
        else:
            assert check.violations[0].startswith("H3:")
        witness = Solution({}, {})
        for vid, numbers in (("X", "1246"), ("Y", "357")):
            ids = [f"RP-{i}" for i in numbers]
            witness.vehicles[vid] = Vehicle(vid, "HQ40", "Dongguan", ids)
            witness.assignment.update(dict.fromkeys(ids, vid))
        assert check_feasibility(witness, instance, 1).is_feasible
        assert recompute_objective(witness, instance).as_tuple()[:2] == (1, 6600)


if __name__ == "__main__":
    components()
