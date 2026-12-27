"""Boundary checks on generated rehearsal witnesses, without running solvers."""

from collections import Counter

import pytest
from inputs.orders import generate
from replay_analysis import (
    add_usage,
    inspect_solution,
    lower_bounds,
    outcome,
    score,
    variations,
)
from scion.problems.cvrp.public_checker import check


@pytest.fixture(scope="module")
def cases():
    return {(r["block"], r["role"]): r for r in generate("rehearsal")["rows"]}


@pytest.mark.parametrize("block", ("cv1", "cv2"))
def test_delivery_bound_and_capacity(cases, block):
    row = cases[block, "bound"]
    bound = lower_bounds("cv", "bound", row["instance"])
    facts = check(row["instance"], {"routes": row["groups"]})
    assert (
        list(score("cv", facts["recomputed_objective"])) == bound["minimum_objective"]
    )
    original = {"routes": cases[block, "main"]["groups"]}
    change = cases[block, "changed"]["instance"]
    result = check(change, original)
    assert inspect_solution("cv", change, original, result)["overload"] > 0
    with pytest.raises(ValueError, match="feasibility"):
        inspect_solution("cv", change, original, dict(result, feasibility="pass"))


@pytest.mark.parametrize("block", ("wh1", "wh2"))
def test_loading_bound_and_cost(cases, block):
    main = cases[block, "main"]
    groups = main["groups"]
    n = len(groups)
    changed = cases[block, "changed"]["instance"]
    bound = cases[block, "bound"]["instance"]
    assert lower_bounds("wh", "bound", bound)["minimum_objective"] == [0, 1800]
    assert lower_bounds("wh", "changed", changed)["minimum_vehicles"] == n + 1
    vans = {
        str(i): {"vehicle_type": "HQ40", "order_ids": g} for i, g in enumerate(groups)
    }
    vans["empty"] = {"vehicle_type": "T3", "order_ids": []}
    solution = {"vehicles": vans}
    fact = {
        "consistency": "pass",
        "feasibility": "fail",
        "recomputed_objective": {"subcategory_splits": n - 1, "total_cost": 3300 * n},
    }
    assert inspect_solution("wh", changed, solution, fact)["overload"] == 1
    with pytest.raises(ValueError, match="objective"):
        inspect_solution("wh", changed, solution, dict(fact, recomputed_objective={}))


def test_priority_ties_and_incomplete():
    assert outcome((0, 10), (1, 1)) == "loss"
    assert outcome((1, 5000), (0, 6000)) == "win"
    assert outcome((0, 8), (0, 8)) == "tie"
    assert outcome(None, (0, 1)) == "incomplete"
    assert outcome(None, None) == "incomplete"
    assert variations({"comparison": "incomplete"}, {"comparison": "tie"}) == [
        "incomplete"
    ]
    one = {"comparison": "tie", "base": {"objective": 5}, "candidate": {"objective": 5}}
    two = dict(one, comparison="loss", base={"objective": 4})
    assert variations(one, two) == ["direction", "base"]


def test_missing_cpu_is_not_zero():
    total = Counter()
    add_usage(total, {"started": False, "wall_seconds": 0.2, "cpu_seconds": None})
    assert total["unknown_cpu"] == 1 and "cpu_seconds" not in total
