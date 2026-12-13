"""Public task controls independent of the private study directories."""

import pytest
from cases import build
from scion.problems.cvrp.public_checker import check
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)


@pytest.mark.parametrize(
    "key,provider",
    [("cv", CvrpPublicObservationProvider()), ("wh", WarehousePublicObservationProvider())],
)
def test_only_legal_inputs_and_probe_parameters(key, provider):
    case = build(key)
    assert provider.validate_input(case["instance"]) == case["instance"]
    assert len(case["probes"]) == 3
    for probe in case["probes"]:
        assert set(probe) == {"seed", "public_args"}
        assert provider.validate_args(probe["public_args"]) == probe["public_args"]
    assert not any(
        word in case["question"]
        for word in (
            "599",
            "583",
            "双路线",
            "停滞",
            "6600",
            "8400",
            "133",
            "前序",
            "笔记",
            "索引",
        )
    )
    case["instance"].clear()
    case["probes"][0]["public_args"].clear()
    assert build(key)["instance"] and build(key)["probes"][0]["public_args"]


def test_three_full_routes_and_a_feasible_gap():
    fixture = build("cv")["instance"]
    assert sum(node["demand"] for node in fixture["nodes"]) == 54
    assert fixture["allowed_routes"] == 3 and fixture["capacity"] == 18
    third = [12, 15, 13, 1, 11, 3]
    for distance, a, b in (
        (599, [9, 8, 7, 4, 10], [6, 17, 16, 2, 14, 5]),
        (583, [10, 4, 7, 6, 17, 2], [16, 14, 5, 8, 9]),
    ):
        result = check(fixture, {"routes": [a, b, third]})
        assert result["consistency"] == result["feasibility"] == "pass"
        assert result["recomputed_objective"] == {
            "fleet_violation": 0,
            "routes": 3,
            "total_distance": distance,
        }


def test_same_number_of_pallets_does_not_preserve_the_old_layout():
    case = build("wh")
    orders = case["instance"]["orders"]
    loads = [o["spu_list"][0]["quantity"] for o in orders]
    assert len({o["vehicle_subcategory"] for o in orders}) == 1
    assert loads == [6, 10, 8, 9, 8, 11, 7, 9, 11]
    assert sum(loads) == 79
    assert sum(loads[:4]) + loads[-1] > 40
    assert sum(loads[:4]) + loads[6] == 40
    assert [
        (p["seed"], p["public_args"]["time_limit_sec"], p["public_args"]["max_iterations"])
        for p in case["probes"]
    ] == [(17, 2, 200), (1, 2, 200), (1, 5, 400)]


def test_unknown_problem_never_falls_back():
    with pytest.raises(ValueError):
        build("unknown")
