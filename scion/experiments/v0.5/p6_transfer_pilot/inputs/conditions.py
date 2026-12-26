"""Problem-owned public instances and private feasibility witnesses. No solver."""

from copy import deepcopy
from random import Random

from scion.problems.cvrp.public_checker import check as check_routes
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)

from surrogate.models import SPU, VEHICLE_TYPES, calc_pallets, get_max_pickups


def _shuffle(rng, groups):
    indexed = [(i, j, value) for i, group in enumerate(groups) for j, value in enumerate(group)]
    rng.shuffle(indexed)
    ids = [[None] * len(group) for group in groups]
    for position, (i, j, _) in enumerate(indexed, 1):
        ids[i][j] = position
    return [value for _, _, value in indexed], ids


def _delivery(block, prior, rng):
    capacity, count = (29, 4) if block == "cv1" else (31, 5)
    loads = []
    for _ in range(count - prior):
        a, b = rng.randint(2, 4), rng.randint(4, 6)
        loads.append([a, 12 - a, b, 12 - b, capacity - 24 - prior])
    demands, groups = _shuffle(rng, loads)
    coordinates = [(x, y) for x in range(181) for y in range(141) if (x, y) != (90, 70)]
    nodes = [{"id": 0, "x": 90, "y": 70, "demand": 0}]
    for i, (x, y) in enumerate(rng.sample(coordinates, len(demands)), 1):
        nodes.append({"id": i, "x": x, "y": y, "demand": demands[i - 1]})
    return {
        "name": "北屿配送" if block == "cv1" else "苇洲配送",
        "capacity": capacity,
        "allowed_routes": len(groups),
        "depot": 0,
        "use_integer_cost": True,
        "nodes": nodes,
    }, groups


def _loading(block, prior, rng):
    city, count = ("Dongguan", 3) if block == "wh1" else ("Shenzhen", 4)
    groups = []
    for i in range(count - prior):
        a, b = rng.randint(4, 6), rng.randint(7, 9)
        group = []
        for j, load in enumerate((a, 16 - a, 6 - prior, b, 18 - b)):
            boxes, loose = rng.choice((8, 16)), rng.randint(1, 4)
            site = (i + j % get_max_pickups(city)) % 4
            group.append(
                {
                    "vehicle_category": 6,
                    "vehicle_subcategory": 417,
                    "urgent": False,
                    "hazard_flag": False,
                    "hazard_quantity": 0,
                    "pickup_name": f"LD-{site}",
                    "pickup_province": "Guangdong",
                    "pickup_city": city,
                    "declaration_amount": 301 * load + rng.randint(1, 90),
                    "lsp": "LD",
                    "ship_method": "SEA",
                    "destination_country": "Chile",
                    "locked_vehicle_id": None,
                    "spu_list": [
                        {"packing_type": "FULL_PLT", "quantity": load - boxes // 8},
                        {"packing_type": "FULL_CTN", "quantity": boxes - loose},
                        {"packing_type": "LOOSE_CTN", "quantity": loose},
                    ],
                }
            )
        groups.append(group)
    orders, ids = _shuffle(rng, groups)
    for i, order in enumerate(orders, 1):
        order["order_id"] = f"LD-{i:02d}"
    return {"orders": orders, "amount_limits": {"Chile,SEA": 25000}}, [
        [orders[i - 1]["order_id"] for i in group] for group in ids
    ]


def draw(block, role, origin):
    make = _delivery if block.startswith("cv") else _loading
    return make(block, int(role == "prior"), Random(origin))


def _map_groups(groups, mapping):
    return [[mapping[i] for i in group] for group in groups]


def derive(main, role):
    data, groups = deepcopy((main["instance"], main["groups"]))
    if "nodes" in data:
        nodes = data["nodes"]
        if role == "equivalent":
            mapping = {n["id"]: 1 + n["id"] % (len(nodes) - 1) for n in nodes[1:]}
            for node in nodes[1:]:
                node["id"] = mapping[node["id"]]
            groups = _map_groups(groups, mapping)
        elif role == "changed":
            a, b = groups[0][0], groups[1][1]
            nodes[a]["demand"], nodes[b]["demand"] = nodes[b]["demand"], nodes[a]["demand"]
            groups[0][0], groups[1][1] = b, a
        elif role == "bound":
            groups = [[group[0]] for group in groups]
            data["nodes"] = [nodes[0]] + [dict(nodes[i], demand=data["capacity"]) for (i,) in groups]
        else:
            raise ValueError("unknown condition")
    else:
        orders = data["orders"]
        if role == "equivalent":
            orders.reverse()
            mapping = {}
            for i, order in enumerate(orders, 1):
                new_id = f"MX-{i:02d}"
                mapping[order["order_id"]] = new_id
                order["order_id"] = new_id
                order["spu_list"].reverse()
            groups = _map_groups(groups, mapping)
        elif role == "changed":
            moved = groups[0].pop(0)
            order = next(o for o in orders if o["order_id"] == moved)
            order["spu_list"][1]["quantity"] += 1
            groups.append([moved])
        elif role == "bound":
            groups = [[groups[0][0], groups[0][2]]]
            data["orders"] = [o for o in orders if o["order_id"] in groups[0]]
        else:
            raise ValueError("unknown condition")
    return data, groups


def vehicle_types(role, groups):
    types = ["HQ40"] * len(groups)
    if role in ("changed", "bound"):
        types[-1] = "T10"
    return types


def verify(row):
    """Check the constructed witness and the active public schema, without search."""
    data, groups = row["instance"], row["groups"]
    if row["problem"] == "cvrp":
        CvrpPublicObservationProvider().validate_input(data)
        checked = check_routes(data, {"routes": groups})
        if checked["feasibility"] != "pass" or checked["recomputed_objective"]["fleet_violation"] != 0:
            raise ValueError("invalid delivery witness")
        return

    WarehousePublicObservationProvider().validate_input(data)
    orders = {o["order_id"]: o for o in data["orders"]}
    if sorted(i for group in groups for i in group) != sorted(orders):
        raise ValueError("missing or repeated order")
    for group, kind in zip(groups, vehicle_types(row["role"], groups), strict=True):
        rows = [orders[i] for i in group]
        city = rows[0]["pickup_city"]
        if any(
            o["vehicle_category"] != 6
            or o["vehicle_subcategory"] != 417
            or o["pickup_city"] != city
            or o["locked_vehicle_id"] is not None
            or o["hazard_flag"]
            or o["ship_method"] != "SEA"
            or o["destination_country"] != "Chile"
            for o in rows
        ):
            raise ValueError("outside loading family")
        load = sum(calc_pallets([SPU(**s) for s in o["spu_list"]]) for o in rows)
        if (
            load > VEHICLE_TYPES[kind].capacity
            or len({o["pickup_name"] for o in rows}) > get_max_pickups(city)
            or sum(o["declaration_amount"] for o in rows) > data["amount_limits"]["Chile,SEA"]
        ):
            raise ValueError("invalid loading witness")
