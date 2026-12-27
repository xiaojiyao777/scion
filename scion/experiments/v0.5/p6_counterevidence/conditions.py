"""Small public conditions and independent arithmetic for the offline exercise."""

from copy import deepcopy
from dataclasses import asdict

from scion.tests.test_observation_execution import RUN
from tools.p6_loop_evidence import require

PAIRS = ("AF", "FA", "AS", "SA")
PROBLEMS = ("cv", "wh")
SEED = 29
ARGS = {
    "cv": {"time_limit_sec": 0.25},
    "wh": {"time_limit_sec": 2, "max_iterations": 150},
}
LIMITS = {k: v for k, v in asdict(RUN).items() if k != "scratch_bytes"}
SOURCE_CONFIG = {"cv": {}, "wh": {"operator_selection": "registry"}}


def initial(problem, code):
    if problem == "cv":
        demands = {"A": (6, 4, 6, 4), "F": (6, 6, 4, 4), "S": (4, 6, 6, 4)}[code]
        return {
            "name": "横塘",
            "capacity": 10,
            "allowed_routes": 2,
            "depot": 0,
            "use_integer_cost": True,
            "nodes": [
                {"id": i, "x": x, "y": 0, "demand": demand}
                for i, (x, demand) in enumerate(
                    zip((20, 9, 10, 30, 31), (0, *demands), strict=True)
                )
            ],
        }
    require(problem == "wh", "unknown problem")
    boxes = {"A": (6, 8), "F": (5, 9), "S": (7, 7)}[code]
    return {
        "orders": [
            {
                "order_id": f"LD-{i}",
                "vehicle_category": 6,
                "vehicle_subcategory": 417,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": "LD",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 1000,
                "lsp": "LD",
                "ship_method": "SEA",
                "destination_country": "Chile",
                "locked_vehicle_id": None,
                "spu_list": [
                    {"packing_type": "FULL_PLT", "quantity": 6},
                    {"packing_type": "FULL_CTN", "quantity": n},
                ],
            }
            for i, n in enumerate(boxes, 1)
        ],
        "amount_limits": {"Chile,SEA": 25000},
    }


def intervention(problem, observed):
    """Change exactly one factor of the observed high-cost input."""
    data = deepcopy(observed)
    if problem == "cv":
        data["capacity"] += 2
    else:
        data["orders"][0]["spu_list"][0]["quantity"] -= 1
    return data


def objective(problem, checked):
    require(
        checked["consistency"] == checked["feasibility"] == "pass", "unusable result"
    )
    value = checked["recomputed_objective"]
    if problem == "cv":
        return value["fleet_violation"], value["total_distance"]
    return value["subcategory_splits"], value["total_cost"]


def check_arithmetic(problem, instance, solution, checked):
    """Only the declared line geometry and one-pickup ordinary cargo family."""
    score = objective(problem, checked)
    if problem == "cv":
        nodes = instance["nodes"]
        routes = solution["routes"]
        require(
            len(routes) == 2
            and sorted(i for route in routes for i in route) == [1, 2, 3, 4],
            "unexpected grouping",
        )
        loads = [sum(nodes[i]["demand"] for i in route) for route in routes]
        require(max(loads) <= instance["capacity"], "overloaded route")
        distance = sum(
            abs(nodes[i]["x"] - nodes[j]["x"])
            for route in routes
            for i, j in zip([0, *route], [*route, 0], strict=True)
        )
        require(
            checked["recomputed_objective"]["routes"] == 2 and score == (0, distance),
            "distance mismatch",
        )
        return {"routes": routes, "loads": loads}

    loads = []
    for order in instance["orders"]:
        pallet, carton = order["spu_list"]
        loads.append(pallet["quantity"] + (carton["quantity"] + 7) // 8)
    (vehicle,) = solution["vehicles"].values()
    require(sorted(vehicle["order_ids"]) == ["LD-1", "LD-2"], "lost order")
    kind = vehicle["vehicle_type"]
    capacity, cost = {"T10": (14, 1800), "HQ40": (40, 3300)}[kind]
    require(sum(loads) <= capacity and score == (0, cost), "vehicle or cost mismatch")
    return {"vehicle": kind, "order_pallets": loads}
