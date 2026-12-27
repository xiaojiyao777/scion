"""Check intervention scope, actual construction, possible path and failure cases."""

import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from p6_falsification_live.warehouse import cases
from p6_falsification_live.warehouse.calibrate import Trial


@pytest.fixture(params=("QY", "CQ"))
def trial(request):
    return Trial(request.param)


def test_predictions_and_scope(trial):
    data = trial.instances()
    trial.validate(data)
    assert cases.successor() == Trial("CQ").instances()["A"] != cases.instances()["A"]
    assert all(
        token not in trial.QUESTION
        for token in ("阈值", "重装", "干预", "HQ40", "6900", "6600", "托数")
    )
    for code, delta in (("F", 2), ("S", 1)):
        base = deepcopy(data["A"])
        base["orders"][1]["spu_list"][0]["quantity"] += delta
        assert base == data[code]
    assert trial.predictions() == {
        "A": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
        "S": ["拆分 2，费用 6900", "拆分 2，费用 6900"],
        "F": ["拆分 2，费用 8400", "拆分 1，费用 6600"],
    }


@pytest.mark.parametrize("bad", ["second_field", "permutation", "swapped", "other"])
def test_extra_change(trial, bad):
    data = trial.instances()
    if bad == "second_field":
        data["F"]["orders"][1]["declaration_amount"] += 1
    elif bad == "permutation":
        data["F"]["orders"].reverse()
    elif bad == "swapped":
        data["F"], data["S"] = data["S"], data["F"]
    else:
        data["F"] = Trial(
            "QY" if data["F"]["orders"][0]["lsp"] == "CQ" else "CQ"
        ).instances()["F"]
    with pytest.raises(ValueError):
        trial.validate(data)


def test_actual_algorithms():
    subprocess.run([sys.executable, "-B", __file__], check=True)


def components():
    from dataclasses import asdict
    from random import Random

    sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "surrogate"))
    from greedy_init import greedy_init
    from models import SPU, Instance, Order
    from operators import DestroyRebuild
    from scion.problems.warehouse_delivery.public_checker import check

    class Draw:
        def randint(self, lo, hi):
            assert (lo, hi) == (2, 4)
            return 2

        def sample(self, ids, n):
            assert n == 2 and len(ids) == 3
            return ids[1:]

        def shuffle(self, items):
            if len(items) == 4:
                assert [x[-1] for x in items] == list("3456")
                self.destinations = iter([1, 0, 0, 1])
            else:
                items.insert(0, items.pop(next(self.destinations)))

    for task in ("QY", "CQ"):
        trial = Trial(task)
        for code, data in trial.instances().items():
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
            assert [
                "".join(oid[-1] for oid in v.order_ids) for v in init.vehicles.values()
            ] == ["12", "345", "6"]
            plans = [init]
            if code == "F":
                plans.append(DestroyRebuild(instance).execute(init, Draw()))
            for i, plan in enumerate(plans):
                raw = asdict(plan)
                raw.pop("objective")
                facts = trial.check(code, data, raw, check(data, raw))
                assert facts["observed"] == trial.predictions()[code][i]


@pytest.mark.parametrize(
    "bad",
    [
        "none",
        "lost",
        "duplicate",
        "vehicle",
        "overload",
        "pickup",
        "check",
        "wrong_input",
        "wrong_objective",
    ],
)
def test_check_solution(trial, bad):
    data = trial.instances()["A"]
    ids = [x["order_id"] for x in data["orders"]]
    vehicles = {}
    assignment = {}
    for vid, slots in (("X", "1245"), ("Y", "36")):
        batch = [ids[int(i) - 1] for i in slots]
        vehicles[vid] = {
            "vehicle_id": vid,
            "vehicle_type": "HQ40",
            "order_ids": batch,
            "region": "Dongguan",
        }
        assignment.update(dict.fromkeys(batch, vid))
    sol = {"vehicles": vehicles, "assignment": assignment}
    checker = {
        "schema_version": 1,
        "feasibility": "pass",
        "consistency": "pass",
        "reason_codes": [],
        "recomputed_objective": {"subcategory_splits": 1, "total_cost": 6600},
    }
    if bad == "none":
        facts = trial.check("A", data, sol, checker)
        assert facts["observed"] not in trial.predictions()["A"]
        return
    if bad == "lost":
        vehicles["X"]["order_ids"].pop()
    if bad == "duplicate":
        vehicles["Y"]["order_ids"].append(ids[0])
    if bad == "vehicle":
        assignment[ids[1]] = "Y"
    if bad == "overload":
        vehicles["X"]["vehicle_type"] = "T10"
    if bad == "pickup":
        vehicles["X"]["order_ids"].remove(ids[1])
        vehicles["Y"]["order_ids"].append(ids[1])
        assignment[ids[1]] = "Y"
    if bad == "check":
        checker["feasibility"] = "fail"
    if bad == "wrong_objective":
        checker["recomputed_objective"]["total_cost"] = 6900
    if bad == "wrong_input":
        data = trial.instances()["F"]
    with pytest.raises(ValueError):
        trial.check("A", data, sol, checker)


if __name__ == "__main__":
    components()
