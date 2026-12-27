"""Check the two order swaps, a reachable rebuild and incompatible evidence."""

import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from p6_discrimination.warehouse import cases


def test_interventions_and_predictions():
    data = cases.instances()
    cases.validate(data)
    for code, i, j in (("F", 1, 2), ("S", 2, 5)):
        expected = deepcopy(data["A"])
        orders = expected["orders"]
        orders[i], orders[j] = orders[j], orders[i]
        assert data[code] == expected
    assert cases.predictions() == {
        "A": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
        "F": ["拆分 2，费用 8400", "拆分 1，费用 6600"],
        "S": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
    }
    assert all(
        token not in cases.QUESTION
        for token in ("顺序", "重装", "HQ40", "6900", "6600")
    )


def test_checkout_initialization_and_one_possible_rebuild():
    # Keep surrogate's top-level imports out of the test runner.
    subprocess.run([sys.executable, "-B", __file__], check=True)


def _exercise_components():
    from dataclasses import asdict
    from random import Random

    sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "surrogate"))
    from greedy_init import greedy_init
    from models import SPU, Instance, Order
    from operators import DestroyRebuild
    from scion.problems.warehouse_delivery.public_checker import check

    class ExampleDraw:
        """Release the first and last truck, then place order 1 on the second."""

        def randint(self, low, high):
            assert (low, high) == (2, 4)
            return 2

        def sample(self, ids, n):
            assert n == 2
            return [ids[0], ids[2]]

        def shuffle(self, items):
            if items == ["NP-1", "NP-3", "NP-6"]:
                self.destinations = iter([1, 0, 0])
            else:
                items.insert(0, items.pop(next(self.destinations)))

    for code, data in cases.instances().items():
        instance = Instance(
            orders={
                o["order_id"]: Order(
                    **{**o, "spu_list": [SPU(**s) for s in o["spu_list"]]}
                )
                for o in data["orders"]
            },
            amount_limits=data["amount_limits"],
        )
        init = greedy_init(instance, Random(29))
        groups = [[s[-1] for s in v.order_ids] for v in init.vehicles.values()]
        assert ["".join(g) for g in groups] == {
            "A": ["12", "345", "6"],
            "F": ["13", "245", "6"],
            "S": ["12", "645", "3"],
        }[code]
        trials = [init]
        if code == "F":
            trials.append(DestroyRebuild(instance).execute(init, ExampleDraw()))
        for i, trial in enumerate(trials):
            raw = asdict(trial)
            raw.pop("objective")
            facts = cases.check(code, data, raw, check(data, raw))
            assert facts["observed"] == cases.predictions()[code][i]


@pytest.mark.parametrize(
    "field, value",
    [
        ("order_id", "NEW"),
        ("urgent", 0),
        ("pickup_name", "丁"),
        ("locked_vehicle_id", "X"),
    ],
)
def test_reject_changed_order(field, value):
    data = cases.instances()
    data["F"]["orders"][0][field] = value
    with pytest.raises(ValueError, match="different order"):
        cases.validate(data)
    with pytest.raises(ValueError, match="wrong condition"):
        cases.check("F", data["F"], {}, {})


def test_reject_relabelled_control():
    data = cases.instances()
    data["S"] = data["F"]
    with pytest.raises(ValueError, match="different order"):
        cases.validate(data)


def _two_trucks():
    solution = {"vehicles": {}, "assignment": {}}
    for vid, group in (("X", "1245"), ("Y", "36")):
        ids = ["NP-" + digit for digit in group]
        solution["vehicles"][vid] = {
            "vehicle_id": vid,
            "vehicle_type": "HQ40",
            "region": "Dongguan",
            "order_ids": ids,
        }
        solution["assignment"].update(dict.fromkeys(ids, vid))
    checker = {
        "schema_version": 1,
        "consistency": "pass",
        "feasibility": "pass",
        "reason_codes": [],
        "recomputed_objective": {"subcategory_splits": 1, "total_cost": 6600},
    }
    return solution, checker


def test_preserve_feasible_miss_and_same_solution_across_inputs():
    solution, checker = _two_trucks()
    for code, data in cases.instances().items():
        facts = cases.check(code, data, solution, checker)
        assert [group["pallets"] for group in facts["loads"]] == [35, 21]
        assert (facts["observed"] in cases.predictions()[code]) == (code == "F")


@pytest.mark.parametrize(
    "flaw", ["lost", "duplicate", "assignment", "overload", "pickups"]
)
def test_reject_mismatched_solution(flaw):
    solution, checker = _two_trucks()
    first, second = solution["vehicles"].values()
    if flaw == "lost":
        first["order_ids"].pop()
    elif flaw == "duplicate":
        first["order_ids"].append("NP-2")
    elif flaw == "assignment":
        solution["assignment"]["NP-2"] = "Y"
    elif flaw == "overload":
        second["vehicle_type"] = "T10"
    else:
        first["order_ids"].remove("NP-2")
        second["order_ids"].append("NP-2")
        solution["assignment"]["NP-2"] = "Y"
    with pytest.raises(ValueError):
        cases.check("F", cases.instances()["F"], solution, checker)


@pytest.mark.parametrize(
    "field, value",
    [
        ("schema_version", True),
        ("consistency", "fail"),
        ("feasibility", "fail"),
        ("reason_codes", ["SOLUTION_INVALID"]),
        ("subcategory_splits", True),
        ("total_cost", 6900),
    ],
)
def test_reject_checker_conflict(field, value):
    solution, checker = _two_trucks()
    target = checker if field in checker else checker["recomputed_objective"]
    target[field] = value
    with pytest.raises(ValueError, match="checker"):
        cases.check("F", cases.instances()["F"], solution, checker)


if __name__ == "__main__":
    _exercise_components()
