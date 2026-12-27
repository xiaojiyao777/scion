"""Private allocation and witnesses. Project only native public orders to research."""

import json
from copy import deepcopy
from pathlib import Path
from random import Random

from scion.problems.cvrp.public_checker import check as check_routes
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p7_synthetic_cases import case_key

from surrogate.models import SPU, VEHICLE_TYPES, calc_pallets, get_max_pickups

GENERATOR = "p6-public-inquiry-v1"
BLOCKS = {"cv": "cvrp", "wh": "warehouse"}
STUDIES = Path("/home/clawd/research/scion-experiments")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _raw(value):
    return (
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def write_batch(path, batch):
    with Path(path).open("xb") as stream:
        stream.write(_raw(batch))


def read_batch(path):
    raw = Path(path).read_bytes()
    batch = json.loads(raw)
    _require(raw == _raw(batch), "noncanonical or duplicate fields in input record")
    return batch


def _number(rng, records, group_size, name):
    order = list(range(len(records)))
    rng.shuffle(order)
    ids = [None] * len(order)
    result = []
    for i, source in enumerate(order, 1):
        ids[source] = i if name == "id" else f"QN-{i:02d}"
        result.append({name: ids[source], **records[source]})
    return result, [ids[i : i + group_size] for i in range(0, len(ids), group_size)]


def _delivery(rng):
    points = rng.sample([(x, y) for x in range(260, 272) for y in range(44, 56)], 6)
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        for x, y in ((0, 0), (1, 0), (2, 0), (2, 1), (1, 1), (0, 1)):
            points.append(
                (
                    50 + sx * (4 * x + rng.randint(1, 4)),
                    50 + sy * (4 * y + rng.randint(1, 4)),
                )
            )
    demands = []
    for load in (38, 34, 34, 34, 34):
        a, b, c = rng.randint(3, 5), rng.randint(4, 7), rng.randint(5, 8)
        demands.extend((a, 11 - a, b, 11 - b, c, load - 22 - c))
    nodes, groups = _number(
        rng,
        [
            {"x": x, "y": y, "demand": d}
            for (x, y), d in zip(points, demands, strict=True)
        ],
        6,
        "id",
    )
    return {
        "name": "南浦配送",
        "capacity": 40,
        "allowed_routes": 5,
        "depot": 0,
        "use_integer_cost": True,
        "nodes": [{"id": 0, "x": 50, "y": 50, "demand": 0}, *nodes],
    }, groups


def _loading(rng):
    records = []
    for index, sites in enumerate(("1122", "3344", "5555", "6677", "8888")):
        if index < 4:
            a, b = rng.randint(7, 8), rng.randint(7, 13)
            loads = (a, 15 - a, b, 20 - b)
        else:
            loads = (1, 2, 1, 2)
        for j, (load, site) in enumerate(zip(loads, sites, strict=True)):
            packages = [{"packing_type": "FULL_CTN", "quantity": rng.randint(1, 8)}]
            if load > 1:
                packages.append({"packing_type": "FULL_PLT", "quantity": load - 1})
            records.append(
                {
                    "vehicle_category": 9,
                    "vehicle_subcategory": 91 + index // 2,
                    "urgent": False,
                    "hazard_flag": False,
                    "hazard_quantity": 0,
                    "pickup_name": f"QN{site}",
                    "pickup_province": "Guangdong",
                    "pickup_city": "Dongguan",
                    "declaration_amount": 378 * load + rng.randint(1, 99),
                    "lsp": "QN",
                    "ship_method": "SEA",
                    "destination_country": "Peru",
                    "locked_vehicle_id": "QNM" if index == 4 and j < 2 else None,
                    "spu_list": packages,
                }
            )
    orders, groups = _number(rng, records, 4, "order_id")
    return {"orders": orders, "amount_limits": {"Peru,SEA": 21000}}, groups


def _current(rng, prior):
    data, groups = deepcopy((prior["instance"], prior["groups"]))
    if prior["block"] == "cv":
        delta = rng.randint(3, 5)
        for node in (rng.choice(groups[0][1:]), rng.choice(groups[2])):
            data["nodes"][node]["demand"] += delta
        groups[1].append(groups[0].pop(0))
    else:
        orders = {o["order_id"]: o for o in data["orders"]}
        moved = rng.choice(groups[0][:2])
        for oid in (moved, rng.choice(groups[2])):
            orders[oid]["pickup_name"] = "QN8"
        groups[0].remove(moved)
        groups[4].append(moved)
    return data, groups


def _verify(row):
    data, groups = row["instance"], row["groups"]
    if row["block"] == "cv":
        CvrpPublicObservationProvider().validate_input(data)
        result = check_routes(data, {"routes": groups})
        _require(
            result["feasibility"] == "pass"
            and result["recomputed_objective"]["fleet_violation"] == 0,
            "delivery witness",
        )
    else:
        WarehousePublicObservationProvider().validate_input(data)
        orders = {o["order_id"]: o for o in data["orders"]}
        _require(
            sorted(i for group in groups for i in group) == sorted(orders), "coverage"
        )
        end = "T5" if row["role"] == "prior" else "T10"
        for group, kind in zip(groups, ["HQ40"] * 4 + [end], strict=True):
            cargo = [orders[i] for i in group]
            load = sum(calc_pallets([SPU(**s) for s in o["spu_list"]]) for o in cargo)
            _require(
                all(
                    o["vehicle_category"] == 9
                    and o["pickup_city"] == "Dongguan"
                    and not o["hazard_flag"]
                    and o["destination_country"] == "Peru"
                    and o["ship_method"] == "SEA"
                    for o in cargo
                )
                and load <= VEHICLE_TYPES[kind].capacity
                and len({o["pickup_name"] for o in cargo})
                <= get_max_pickups("Dongguan")
                and sum(o["declaration_amount"] for o in cargo)
                <= data["amount_limits"]["Peru,SEA"],
                "loading witness",
            )
        locked = {
            oid for oid, o in orders.items() if o["locked_vehicle_id"] is not None
        }
        _require(len(locked) == 2 and locked.issubset(groups[-1]), "lock grouping")
    case_key(data)


def generate(sequence):
    """Draw once per fixed position. Retain failures without changing other assignments."""
    _require(sequence in ("rehearsal", "pilot"), "unknown sequence")
    rows = []
    for block, problem in BLOCKS.items():
        for role in ("prior", "current"):
            rows.append(
                {
                    "position": len(rows) + 1,
                    "block": block,
                    "problem": problem,
                    "role": role,
                    "origin": f"{GENERATOR}/{sequence}/{block}/{role}",
                    "status": "not_run",
                    "instance": None,
                    "groups": None,
                    "error": None,
                }
            )
    for i, row in enumerate(rows):
        try:
            rng = Random(row["origin"])
            if row["role"] == "prior":
                data, groups = (_delivery if row["block"] == "cv" else _loading)(rng)
            elif rows[i - 1]["status"] == "ok":
                data, groups = _current(rng, rows[i - 1])
            else:
                row["error"] = "prior unavailable"
                continue
            row.update(instance=data, groups=groups)
            _verify(row)
            row["status"] = "ok"
        except Exception as exc:  # noqa: BLE001 - preserve input and position even if a checker fails
            row.update(status="failed", error=f"{type(exc).__name__}: {exc}")
    return {"generator": GENERATOR, "sequence": sequence, "rows": rows}


def validate(batch, sequence, *, known=()):
    """Never draw a different sequence to validate an existing allocation."""
    _require(
        isinstance(batch, dict)
        and batch.get("sequence") == sequence
        and batch.get("generator") == GENERATOR,
        "wrong sequence",
    )
    rows = batch.get("rows")
    _require(
        type(rows) is list
        and len(rows) == 4
        and all(isinstance(r, dict) and r.get("status") == "ok" for r in rows),
        "incomplete generation",
    )
    _require(_raw(batch) == _raw(generate(sequence)), "allocation replay mismatch")
    origins = {row["origin"] for row in rows}
    bodies = {_raw(row["instance"]) for row in rows}
    keys = {case_key(row["instance"]) for row in rows}
    _require(len(origins) == len(bodies) == len(keys) == 4, "repeated order")
    for source in known:
        origin = source.get("origin")
        _require(
            type(origin) is str and origin and "instance" in source,
            "unknown exposure origin or body",
        )
        _require(
            origin not in origins
            and _raw(source["instance"]) not in bodies
            and case_key(source["instance"]) not in keys,
            "known exposure collision",
        )


def public_inputs(batch, sequence, *, known=()):
    """Return detached problem data only. The same four positions serve every arm."""
    validate(batch, sequence, known=known)
    result = {block: {"problem": problem} for block, problem in BLOCKS.items()}
    for row in batch["rows"]:
        result[row["block"]][row["role"]] = [deepcopy(row["instance"])]
    return result


def _unique(items):
    obj = dict(items)
    _require(len(obj) == len(items), "duplicate JSON field")
    return obj


def known_orders(root=STUDIES):
    """Read only the named previous batch and actual public calibration instances."""
    root = Path(root)

    def path(name):
        p = root / name
        _require(p.resolve(strict=True) == p and p.is_file(), "aliased public record")
        return p

    old = read_batch(path("v05-p6-transfer-pilot-sol62-20261226/private/batch.json"))
    generator = "p6-public-transfer-v1"
    _require(
        old["generator"] == generator
        and old["sequence"] == "pilot"
        and len(old["rows"]) == 20,
        "prior batch",
    )
    known = []
    for block in ("cv1", "wh1", "cv2", "wh2"):
        for role in ("prior", "main", "equivalent", "changed", "bound"):
            source = "prior" if role == "prior" else "main"
            row = old["rows"][len(known)]
            _require(
                row["position"] == len(known) + 1
                and (row["block"], row["role"], row["status"]) == (block, role, "ok")
                and row["origin"] == f"{generator}/pilot/{block}/{source}",
                "prior order position",
            )
            known.append({"origin": row["origin"], "instance": row["instance"]})

    def observe(folder, n):
        name = (
            f"{folder}/campaign/public_research/observation-{n:06d}/input/instance.json"
        )
        instance = json.loads(path(name).read_bytes(), object_pairs_hook=_unique)
        known.append({"origin": name, "instance": instance})
        return _raw(instance)

    calibration = "v05-p6-counterevidence-20261227/record-01"
    expected = {
        f"{b}-{p}": "completed" for b in BLOCKS for p in ("AF", "FA", "AS", "SA")
    }
    status = json.loads(
        path(calibration + "/positions.json").read_bytes(), object_pairs_hook=_unique
    )
    _require(status == expected, "incomplete calibration")
    copies = {}
    for slot in expected:
        block, pair = slot.split("-")
        for n, label in enumerate(pair + ("Y" if "F" in pair else ""), 1):
            raw = observe(f"{calibration}/{slot}", n)
            _require(
                copies.setdefault((block, label), raw) == raw, "calibration mismatch"
            )
    integrated = "v05-p6-controlled-inquiry-20261227/integrated-06"
    for slot in ("inquiry0", "inquiry1", "test_u4_real_candidate_slot0"):
        block = "wh" if slot == "inquiry1" else "cv"
        for n in (1, 2, 3):
            raw = observe(f"{integrated}/{slot}", n)
            _require(
                copies.setdefault((block, "tiny"), raw) == raw,
                "integrated input mismatch",
            )
    _require(
        len({case_key(item["instance"]) for item in known}) == 26, "known content count"
    )
    return known
