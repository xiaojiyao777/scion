"""Offline order and counterexample checks. No provider, solver, or campaign."""

import json
import random
from copy import deepcopy

import loop_orders
import pytest
from scion.observation.sandbox import ObservationSandbox
from scion.observation.source import SourceCopier, prepare_source
from scion.problems.cvrp.public_checker import check as check_routes
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from scion.tests.test_observation_execution import CHECK, FRAMEWORK, WAREHOUSE, binding
from tools.p6_order_question import order_research_input


@pytest.mark.parametrize(
    "key,problem,name,args,validator",
    [
        (
            "cv",
            "cvrp",
            "澄湾配送",
            {"time_limit_sec": 0.25},
            CvrpPublicObservationProvider(),
        ),
        (
            "wh",
            "warehouse",
            "栖港",
            {"time_limit_sec": 2, "max_iterations": 150},
            WarehousePublicObservationProvider(),
        ),
    ],
)
def test_single_current_order(tmp_path, key, problem, name, args, validator):
    case = loop_orders.cases()[key]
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
    assert (case["key"], case["problem"], case["name"], case["seed"]) == (
        key,
        problem,
        name,
        29,
    )
    assert validator.validate_input(case["instance"]) == case["instance"]
    assert validator.validate_args(case["public_args"]) == args
    assert case["unaddressed"] == f"{name}。{loop_orders.PROMPTS[key]}{loop_orders.TASK}"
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


def test_fixed_selection_without_shared_state():
    before = random.getstate()
    a, b = loop_orders.cases(), loop_orders.cases()
    assert a == b and set(a) == {"cv", "wh"}
    assert a["cv"]["instance"] == loop_orders.delivery(2026122602)
    assert a["wh"]["instance"] == loop_orders.loading(2026122601)
    for case in a.values():
        case["public_args"].clear()
    a["cv"]["instance"]["nodes"][1].clear()
    a["wh"]["instance"]["orders"][0]["spu_list"].clear()
    assert b == loop_orders.cases()
    assert random.getstate() == before


ORIGINAL = [
    [5, 17, 9, 18, 4, 2],
    [20, 6, 10, 7, 3, 1],
    [11, 12, 14, 8],
    [15, 19, 13, 16],
]
SHORTER = [ORIGINAL[1], ORIGINAL[2], [2, 17, 13, 19, 15, 5], [4, 18, 9, 16]]


def distance(data, routes, feasible=True):
    result = check_routes(data, {"routes": routes})
    assert result["consistency"] == "pass"
    assert result["feasibility"] == ("pass" if feasible else "fail")
    objective = result["recomputed_objective"]
    assert objective["routes"] == 4 and objective["fleet_violation"] == 0
    return objective["total_distance"]


def test_delivery_slack_and_exchange_positions():
    data = loop_orders.delivery()
    nodes = data["nodes"]
    assert (data["capacity"], data["allowed_routes"], data["use_integer_cost"]) == (
        20,
        4,
        True,
    )
    assert nodes[0] == {"id": 0, "x": 61, "y": 48, "demand": 0}
    assert [n["id"] for n in nodes] == list(range(21))
    assert len({(n["x"], n["y"]) for n in nodes}) == 21
    assert sum(n["demand"] for n in nodes) == 76
    assert distance(data, SHORTER) == 770 < distance(data, ORIGINAL) == 775
    # Exchange customers 5 and 19 on the same pair, changing only reinsertion positions.
    exchange = [[19, 17, 9, 18, 4, 2], ORIGINAL[1], ORIGINAL[2], [15, 5, 13, 16]]
    reinsert = exchange[:3] + [[5, 15, 13, 16]]
    assert distance(data, exchange) == 817
    assert distance(data, reinsert) == 783


def test_delivery_identifier_control_and_demand_counterexample():
    renamed = loop_orders.delivery()
    for node in renamed["nodes"][1:]:
        node["id"] = 21 - node["id"]
    mapped = [[21 - i for i in route] for route in SHORTER]
    assert distance(renamed, mapped) == 770
    changed = loop_orders.delivery()
    a, b = changed["nodes"][2], changed["nodes"][16]
    assert (a["demand"], b["demand"]) == (2, 7)
    a["demand"], b["demand"] = b["demand"], a["demand"]
    assert distance(changed, SHORTER, feasible=False) == 770
    swapped = [[{2: 16, 16: 2}.get(i, i) for i in route] for route in SHORTER]
    assert distance(changed, swapped) == 760


GROUPS = ((1, 3, 4, 12), (2, 9, 10, 11), (5, 6, 7, 8))
RETURNED = ((1, 2), (3, 4, 5, 6), (7, 8, 9), (10, 11, 12))


def pallets(row):
    full, cartons, loose = row["spu_list"]
    assert [p["packing_type"] for p in (full, cartons, loose)] == [
        "FULL_PLT",
        "FULL_CTN",
        "LOOSE_CTN",
    ]
    return full["quantity"] + (cartons["quantity"] + loose["quantity"] + 7) // 8


def test_loading_encoding_boundary_and_vehicle_controls(tmp_path):
    # Use the independent Warehouse checker with no solver modules on its import path.
    spec = WarehousePublicObservationProvider().describe()
    prepare_source(
        binding=binding(WAREHOUSE, {"operator_selection": "registry"}),
        problem_root=WAREHOUSE,
        framework_root=FRAMEWORK,
        spec=spec,
        destination=tmp_path,
        copier=SourceCopier(forbidden_files=(), max_files=128, max_bytes=4 * 1024**2),
    )
    empty, inputs = tmp_path / "empty", tmp_path / "inputs"
    empty.mkdir()
    inputs.mkdir()

    def check(data, groups, feasible=True):
        vehicles, assignment = {}, {}
        for i, group in enumerate(groups):
            key = f"truck-{i}"
            ids = [f"Qigang-{j:02}" for j in group]
            vehicles[key] = {
                "vehicle_id": key,
                "vehicle_type": "HQ40",
                "region": "Dongguan",
                "order_ids": ids,
            }
            assignment.update(dict.fromkeys(ids, key))
        request = {
            "instance": data,
            "solution": {"vehicles": vehicles, "assignment": assignment},
        }
        (inputs / "request.json").write_text(json.dumps(request))
        run = ObservationSandbox().run(
            subject=empty,
            runtime=tmp_path / "checker",
            inputs=inputs,
            module=spec.checker_module,
            mode="checker",
            limits=CHECK,
        )
        assert run.reason_code == "COMPLETED", run.stderr
        result = json.loads(run.result)
        assert result["consistency"] == "pass"
        assert result["feasibility"] == ("pass" if feasible else "fail")
        objective = result["recomputed_objective"]
        return objective["subcategory_splits"], objective["total_cost"]

    order = loop_orders.loading()
    rows = order["orders"]
    assert [pallets(r) for r in rows] == [12, 8, 10, 11, 6, 11, 9, 14, 9, 10, 13, 7]
    assert [sum(pallets(rows[i - 1]) for i in g) for g in GROUPS] == [40, 40, 40]
    assert check(order, RETURNED) == (3, 13200)
    assert check(order, GROUPS) == (2, 9900)
    repacked = deepcopy(order)
    for row in repacked["orders"]:
        _, full, loose = row["spu_list"]
        full["quantity"], loose["quantity"] = loose["quantity"], full["quantity"]
    assert list(map(pallets, repacked["orders"])) == list(map(pallets, rows))
    assert check(repacked, GROUPS) == (2, 9900)
    single = dict(order, orders=[rows[i - 1] for i in GROUPS[0]])
    assert check(single, GROUPS[:1]) == (0, 3300)
    rows[0]["spu_list"][1]["quantity"] += 1
    assert sum(map(pallets, rows)) == 121
    check(order, GROUPS, feasible=False)
    assert check(order, RETURNED) == (3, 13200)
