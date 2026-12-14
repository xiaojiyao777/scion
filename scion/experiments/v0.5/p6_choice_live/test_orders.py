"""Static checks only. No campaign, provider request, runner or solver."""

import json
import random

import orders
import pytest
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_order_question import order_research_input


@pytest.mark.parametrize(
    "key,problem,name,args,validator",
    [
        ("cv", "cvrp", "云汀配送", {"time_limit_sec": 0.25}, CvrpPublicObservationProvider()),
        (
            "wh",
            "warehouse",
            "青岚",
            {"time_limit_sec": 2, "max_iterations": 150},
            WarehousePublicObservationProvider(),
        ),
    ],
)
def test_public_input_and_single_order_address(tmp_path, key, problem, name, args, validator):
    case = orders.cases()[key]
    assert set(case) == {
        "key",
        "problem",
        "name",
        "seed",
        "public_args",
        "instance",
        "unaddressed",
        "question",
    }
    assert (case["key"], case["problem"], case["name"], case["seed"]) == (key, problem, name, 29)
    assert validator.validate_input(case["instance"]) == case["instance"]
    assert validator.validate_args(case["public_args"]) == args
    assert case["unaddressed"] == f"{name}。{orders.PROMPTS[key]}{orders.TASK}"
    raw = json.dumps(case["instance"], ensure_ascii=False).encode()
    ref = "materials/000001.input"
    (tmp_path / ref).parent.mkdir()
    (tmp_path / ref).write_bytes(raw)
    context = {
        "public_observation": {
            "phase": "hypothesis",
            "limits": {
                "max_input_bytes": 262144,
                "max_json_depth": 30,
                "max_collection_items": 20000,
            },
        },
        "research_material_index": [
            {
                "ref": ref,
                "kind": "input",
                "bytes": len(raw),
                "phase": "public",
                "source_condition": None,
            }
        ],
    }
    prepared = order_research_input(
        case["unaddressed"], ref=ref, expected=raw, public=tmp_path, context=context
    )
    assert prepared == {"current_question": case["question"], "observations": []}


def test_pair_inputs_are_repeatable_but_separate():
    before = random.getstate()
    a, b = orders.cases(), orders.cases()
    assert before == random.getstate()
    assert a == b and set(a) == {"cv", "wh"}
    for key in a:
        a[key]["public_args"].clear()
    a["cv"]["instance"]["nodes"][1].clear()
    a["wh"]["instance"]["orders"][0]["spu_list"].clear()
    assert b == orders.cases()


def test_delivery_geometry_and_capacity():
    data = orders.cases()["cv"]["instance"]
    assert (data["depot"], data["allowed_routes"], data["capacity"]) == (0, 4, 20)
    assert data["use_integer_cost"] is True
    depot, *clients = data["nodes"]
    assert depot == {"id": 0, "x": 43, "y": 37, "demand": 0}
    assert [n["id"] for n in clients] == list(range(1, 19))
    points = {(n["x"], n["y"]) for n in clients}
    assert len(points) == 18 and (43, 37) not in points
    assert all(0 <= x < 144 and 0 <= y < 109 for x, y in points)
    groups = [[2, 3, 4, 5, 6], [2, 4, 6, 8]] * 2
    assert all(sum(g) == 20 for g in groups)
    demands = sorted(n["demand"] for n in clients)
    assert demands == sorted(d for g in groups for d in g)

    # All four earlier generators used this same demand list before drawing coordinates.
    previous = 2 * [2, 3, 4, 5, 6] + 2 * [3, 4, 6, 7]
    assert demands != sorted(previous)
    for seed in range(2026121401, 2026121405):
        rng = random.Random(seed)
        rng.shuffle(previous.copy())
        old = {(43, 37)}
        while len(old) < 19:
            old.add((rng.randrange(144), rng.randrange(109)))
        assert points != old - {(43, 37)}


def test_loading_quantities_and_limits():
    data = orders.cases()["wh"]["instance"]
    assert data["amount_limits"] == {"Finland,SEA": 32000}
    rows = data["orders"]
    assert len(rows) == 8
    sites = "".join(row["pickup_name"].split("-")[-1] for row in rows)
    assert sites == "ACBACCAB"
    assert sorted(sites) != sorted("ABACCBBA")
    sizes, cartons = [], []
    for row in rows:
        assert row["locked_vehicle_id"] is None
        assert (row["vehicle_category"], row["vehicle_subcategory"]) == (4, 253)
        assert (row["destination_country"], row["ship_method"]) == ("Finland", "SEA")
        parts = {p["packing_type"]: p["quantity"] for p in row["spu_list"]}
        assert min(parts.values()) > 0 and parts["LOOSE_CTN"] == 4
        cartons.append(parts["FULL_CTN"] + parts["LOOSE_CTN"])
        sizes.append(parts["FULL_PLT"] + (cartons[-1] + 7) // 8)
        assert row["declaration_amount"] == 287 * sizes[-1] + 9 * cartons[-1]
    assert cartons == [13, 17, 20, 14, 9, 12, 22, 15]
    assert sorted(cartons) != sorted([9, 7, 19, 11, 23, 25, 10, 18])
    assert sizes == [12, 14, 8, 11, 8, 6, 12, 9]
    for old in (
        (11, 9, 11, 12, 9, 10, 7, 11),
        (13, 9, 8, 10, 12, 9, 8, 11),
        (9, 8, 13, 13, 9, 10, 6, 12),
        (13, 10, 12, 10, 9, 11, 5, 10),
    ):
        assert sorted(sizes) != sorted(old)
    # A fixed capacity witness, never added to the task or scored.
    for group in ((0, 2, 3, 7), (1, 4, 5, 6)):
        assert sum(sizes[i] for i in group) == 40
        assert len({sites[i] for i in group}) <= 2
        assert sum(rows[i]["declaration_amount"] for i in group) <= 32000
