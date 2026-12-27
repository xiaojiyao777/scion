"""Local primitives from the checkout only. Never execute a complete solver."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from p6_discrimination.cvrp_second import cases
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules import (
    config,
    construction,
    local_search,
)
from scion.problems.cvrp.public_checker import check as reference


def test_single_coordinate_and_frozen_predictions():
    data = cases.instances()
    cases.validate(data)
    for code, y in (("F", 1), ("S", -4)):
        expected = deepcopy(data["A"])
        expected["nodes"][2]["y"] = y
        assert expected == data[code]
    assert cases.predictions() == {
        "A": ["12+34，151", "12+34，151"],
        "F": ["14+23，167", "12+34，157"],
        "S": ["12+34，152", "12+34，152"],
    }
    assert data["A"]["name"] in cases.QUESTION
    assert not any(term in cases.QUESTION for term in ("合并", "交换", "157", "167"))


def _observe(code, state):
    raw = cases.instances()[code]
    solution = {"routes": [list(r) for r in state.routes_as_tuples()]}
    return cases.check(code, raw, solution, reference(raw, solution))["observed"]


@pytest.mark.parametrize("code", "AFS")
def test_construction_prefix_exchange_and_early_stop(code):
    raw = cases.instances()[code]
    instance = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**node) for node in raw["nodes"])}
    )
    assert config.ENABLE_INITIAL_VNS and config.USE_VNS
    assert instance.customer_count <= min(config.CW_THRESHOLD, config.VNS_THRESHOLD)
    initial = construction._clarke_wright_savings(instance, target_routes=2)
    left, right = cases.predictions()[code]
    assert _observe(code, initial) == left

    operators = local_search._default_vns_operators()
    swap = operators.index(local_search._swap)
    active = SimpleNamespace(
        remaining_time=lambda: 0.2, record_move=lambda *a, **k: None
    )
    stopped = SimpleNamespace(remaining_time=lambda: 0.05)
    for context, steps, expected in (
        (stopped, operators, left),
        (active, operators[:swap], left),
        (active, operators[: swap + 1], right),
        (active, operators, right),
    ):
        state = initial.copy()
        local_search._vns(state, steps, config.VNS_MAX_NO_IMPROVE, context, 0.05)
        assert _observe(code, state) == expected


@pytest.mark.parametrize(
    "code,key,value",
    [
        ("A", "id", True),
        ("F", "x", 31),
        ("S", "demand", 5),
        ("F", "y", -6),
        ("S", "y", 1),
    ],
)
def test_other_interventions_rejected(code, key, value):
    data = cases.instances()
    data[code]["nodes"][2][key] = value
    with pytest.raises(ValueError, match="wrong input"):
        cases.validate(data)
    with pytest.raises(ValueError, match="wrong condition"):
        cases.check(code, data[code], {}, {})


def test_confusing_rename_or_wrong_input():
    data = cases.instances()
    data["F"]["name"] = "改名"
    with pytest.raises(ValueError, match="wrong input"):
        cases.validate(data)
    with pytest.raises(ValueError, match="wrong condition"):
        cases.check("F", data["S"], {}, {})


def test_route_order_does_not_decide_and_miss_retained():
    raw = cases.instances()["A"]
    solution = {"routes": [[3, 2], [4, 1]]}
    observed = cases.check("A", raw, solution, reference(raw, solution))["observed"]
    assert observed == "14+23，175"
    assert observed not in cases.predictions()["A"]


@pytest.mark.parametrize(
    "routes",
    [
        [[1, 2], [3]],
        [[1, 2], [3, 3]],
        [[True, 2], [3, 4]],
        [[1, 2], [3], [4]],
        [[1, 3], [2, 4]],
    ],
)
def test_invalid_delivery_with_good_checker(routes):
    raw = cases.instances()["F"]
    checked = reference(raw, {"routes": [[1, 2], [3, 4]]})
    with pytest.raises(ValueError, match="invalid customer|overloaded"):
        cases.check("F", raw, {"routes": routes}, checked)


@pytest.mark.parametrize(
    "key,value",
    [
        ("schema_version", True),
        ("reason_codes", ["CAPACITY_EXCEEDED"]),
        ("consistency", "fail"),
        ("feasibility", "fail"),
        ("fleet_violation", 1),
        ("routes", 3),
        ("total_distance", 167.0),
    ],
)
def test_checker_tampering(key, value):
    raw = cases.instances()["F"]
    solution = {"routes": [[1, 2], [3, 4]]}
    checked = reference(raw, solution)
    target = checked if key in checked else checked["recomputed_objective"]
    target[key] = value
    with pytest.raises(ValueError, match="checker result"):
        cases.check("F", raw, solution, checked)
