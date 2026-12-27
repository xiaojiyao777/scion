"""Trusted checkout primitives and negatives, without running a research session."""

from copy import deepcopy

import pytest
from p6_discrimination.cvrp import cases
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules import construction
from scion.problems.cvrp.public_checker import check as reference


def test_single_site_and_predictions():
    data = cases.instances()
    cases.validate(data)
    for code, x in (("F", 70), ("S", 55)):
        expected = deepcopy(data["A"])
        expected["nodes"][6]["x"] = x
        assert data[code] == expected
    assert cases.predictions() == {
        "A": ["列 450", "列 450"],
        "F": ["行 470", "列 490"],
        "S": ["列 460", "列 460"],
    }
    assert data["A"]["name"] in cases.QUESTION
    assert all(s not in cases.QUESTION for s in ("分组", "横坐标", "450", "470", "490"))


@pytest.mark.parametrize("code", "AFS")
def test_checkout_construction_and_exact_alternative(code):
    raw = cases.instances()[code]
    instance = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**node) for node in raw["nodes"])}
    )
    first = construction._clarke_wright_savings(instance, target_routes=3)
    assert len(first.routes) == 4
    assert any({1, 5} <= set(route.customers) for route in first.routes)
    fallback = construction._capacity_balanced_construction(instance, 3)
    columns = {"routes": [list(route) for route in fallback.routes_as_tuples()]}
    rows = {"routes": [[9, 8, 7], [4, 5, 6], [1, 2, 3]]}
    for solution, expected in (
        (columns, cases.predictions()[code][1]),
        (rows, "行 470"),
    ):
        checked = reference(raw, solution)
        facts = cases.check(code, raw, solution, checked)
        assert facts["observed"] == expected
        assert facts["loads"] == [90, 90, 90]


@pytest.mark.parametrize(
    "code, node, key, value",
    [
        ("F", 1, "y", 1),
        ("S", 6, "x", 70),
        ("A", 1, "id", True),
        ("A", 1, "demand", 23),
        ("F", 6, "x", 50),
    ],
)
def test_wrong_condition(code, node, key, value):
    data = cases.instances()
    data[code]["nodes"][node][key] = value
    with pytest.raises(ValueError, match="different order"):
        cases.validate(data)
    with pytest.raises(ValueError, match="wrong condition"):
        cases.check(code, data[code], {}, {})


def test_keep_feasible_result_neither_model_predicts():
    raw = cases.instances()["F"]
    detour = {"routes": [[1, 7, 4], [2, 5, 8], [3, 6, 9]]}
    facts = cases.check("F", raw, detour, reference(raw, detour))
    assert facts["observed"] == "列 500"
    assert facts["observed"] not in cases.predictions()["F"]


@pytest.mark.parametrize(
    "routes",
    [
        [[1, 2, 3], [4, 5, 6], [7, 8]],
        [[1, 2, 3], [4, 5, 6], [7, 8, 8]],
        [[True, 2, 3], [4, 5, 6], [7, 8, 9]],
        [[1, 2, 3], [4, 5, 6], [7], [8, 9]],
        [[1, 2, 4], [3, 5, 6], [7, 8, 9]],
    ],
)
def test_cannot_attach_valid_check_to_bad_routes(routes):
    raw = cases.instances()["F"]
    checked = reference(raw, {"routes": [[1, 2, 3], [4, 5, 6], [7, 8, 9]]})
    with pytest.raises(ValueError, match="invalid customer|overload"):
        cases.check("F", raw, {"routes": routes}, checked)


@pytest.mark.parametrize(
    "key, value",
    [
        ("schema_version", True),
        ("reason_codes", ["ROUTES_INVALID"]),
        ("consistency", "fail"),
        ("feasibility", "fail"),
        ("fleet_violation", 1),
        ("routes", 2),
        ("total_distance", 490.0),
    ],
)
def test_checker_conflicts(key, value):
    raw = cases.instances()["F"]
    solution = {"routes": [[1, 2, 3], [4, 5, 6], [7, 8, 9]]}
    checked = reference(raw, solution)
    target = checked if key in checked else checked["recomputed_objective"]
    target[key] = value
    with pytest.raises(ValueError, match="checker"):
        cases.check("F", raw, solution, checked)
