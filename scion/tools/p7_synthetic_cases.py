"""Reproduce the two synthetic P7 fixture formats without loading a solver or a supplied program."""

from __future__ import annotations

import io
import json
import math
from collections import defaultdict
from contextlib import redirect_stdout
from dataclasses import replace

from tools.generate_cvrp_history_matched_cases import CASE_SPECS, generate_case

from surrogate.data.generate_v3 import build_all_specs, generate_instance

GENERATORS = {"cvrp": "history_matched_v1", "warehouse": "generate_v3"}


def reproduce(problem: str, template: int, seed: int) -> tuple[str, bytes]:
    """One fixed template index and one independent 128-bit word per position."""
    if type(template) is not int or template < 0:
        raise ValueError("template")
    if problem == "cvrp":
        case = generate_case(replace(CASE_SPECS[template], seed=seed))
    elif problem == "warehouse":
        # The stock generator prints a private per-case summary.
        with redirect_stdout(io.StringIO()):
            case = generate_instance(replace(build_all_specs()[template], master_seed=seed))
    else:
        raise ValueError("generator")
    origin = f"{GENERATORS[problem]}/{template}/{seed}"
    return origin, json.dumps(case, sort_keys=True, allow_nan=False).encode()


def _positive_integer(value):
    if type(value) is not int or value <= 0:
        raise ValueError("integer")
    return value


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("number")
    return value


def _cvrp(case):
    # Only the generated coordinate format is supported. A distance multiset
    # match can over-exclude. It cannot certify graph isomorphism.
    if case.get("edge_weights") is not None or case.get("use_integer_cost", True) is not True:
        raise ValueError("distance")
    depot = case.get("depot", 0)
    nodes = case["nodes"]
    ids = [n["id"] for n in nodes]
    if type(depot) is not int or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("node ids")
    if len(nodes) < 2 or depot not in ids:
        raise ValueError("depot")
    data = []
    for node in nodes:
        demand = node["demand"]
        if type(demand) is not int or demand < 0 or (node["id"] == depot and demand != 0):
            raise ValueError("demand")
        data.append((node["id"] == depot, demand, _number(node["x"]), _number(node["y"])))
    rows = []
    for is_depot, demand, x, y in data:
        neighbours = sorted((d, q, math.floor(math.hypot(x - u, y - v) + 0.5)) for d, q, u, v in data)
        rows.append((is_depot, demand, tuple(neighbours)))
    return (
        _positive_integer(case["capacity"]),
        _positive_integer(case["allowed_routes"]),
        tuple(sorted(rows)),
    )


def _warehouse(case):
    # Phase 1 load_instance fields. Preserve multiplicity within each lock
    # group and distinguish a locked singleton from an unlocked order.
    if type(case["amount_limits"]) is not dict:
        raise ValueError("amount limits")
    limits = tuple(sorted((k, _number(v)) for k, v in case["amount_limits"].items()))
    orders, groups, seen = [], defaultdict(list), set()
    for order in case["orders"]:
        oid = order["order_id"]
        if type(oid) is not str or not oid or oid in seen:
            raise ValueError("order")
        seen.add(oid)
        flags = order["urgent"], order["hazard_flag"]
        if any(type(f) is not bool for f in flags):
            raise ValueError("flags")
        labels = tuple(
            order[k]
            for k in (
                "pickup_name",
                "pickup_province",
                "pickup_city",
                "lsp",
                "ship_method",
                "destination_country",
            )
        )
        if not all(isinstance(s, str) for s in labels):
            raise ValueError("order labels")
        packages = tuple(
            sorted((s["packing_type"], _positive_integer(s["quantity"])) for s in order["spu_list"])
        )
        if not packages or not all(isinstance(k, str) for k, _ in packages):
            raise ValueError("packaging")
        item = (
            _number(order["vehicle_category"]),
            _number(order["vehicle_subcategory"]),
            flags,
            _number(order["hazard_quantity"]),
            labels,
            _number(order["declaration_amount"]),
            packages,
        )
        lock = order.get("locked_vehicle_id")
        if lock is None:
            orders.append(item)
        elif isinstance(lock, str) and lock:
            groups[lock].append(item)
        else:
            raise ValueError("lock")
    if not seen:
        raise ValueError("orders")
    return (
        limits,
        tuple(sorted(orders)),
        tuple(sorted(tuple(sorted(g)) for g in groups.values())),
    )


def case_key(case: dict) -> tuple:
    """Infer the format from the body, never from a study or directory label."""
    if type(case) is not dict or ("nodes" in case) == ("orders" in case):
        raise ValueError("case format")
    if "nodes" in case:
        return "cvrp", _cvrp(case)
    return "warehouse", _warehouse(case)
