"""Only the rehearsal stream, no study draws, agent, solver, or formal data."""

import math
import random
from copy import deepcopy

import pytest
from scion.problems.cvrp.public_checker import check as check_routes
from scion.tests.test_observation_execution import frozen_check
from tools.p7_synthetic_cases import case_key

from surrogate.models import SPU, VEHICLE_TYPES, calc_pallets

from . import conditions, orders


@pytest.fixture
def batch():
    return orders.generate("rehearsal")


def test_whole_rehearsal_and_separate_public_projection(batch, tmp_path):
    before = random.getstate()
    path = tmp_path / "all.json"
    orders.write_batch(path, batch)
    saved = orders.read_batch(path)
    assert saved == batch == orders.generate("rehearsal")
    public = orders.public_inputs(saved, "rehearsal")
    assert tuple(public) == ("cv1", "wh1", "cv2", "wh2")
    rows = batch["rows"]
    assert [r["position"] for r in rows] == list(range(1, 21))
    assert len({r["origin"] for r in rows}) == 8
    assert len({case_key(r["instance"]) for r in rows}) == 16
    for index, (block, data) in enumerate(public.items()):
        assert set(data) == {"problem", "prior", "current"}
        part = rows[5 * index : 5 * index + 5]
        assert [r["block"] for r in part] == [block] * 5
        assert [r["role"] for r in part] == ["prior", "main", "equivalent", "changed", "bound"]
        assert len(data["prior"]) == 1 and len(data["current"]) == 4
        assert data["prior"] + data["current"] == [r["instance"] for r in part]
        assert case_key(data["current"][0]) == case_key(data["current"][1])
        field = "orders" if data["problem"] == "warehouse" else "nodes"
        assert len(data["current"][0][field]) == len(data["prior"][0][field]) + 5
        data["current"][0].clear()
    assert saved == batch and before == random.getstate()
    with pytest.raises(FileExistsError):
        orders.write_batch(path, {})
    assert orders.read_batch(path) == batch
    path.write_bytes(b'{"rows":[],' + path.read_bytes()[1:])
    with pytest.raises(ValueError):
        orders.read_batch(path)


@pytest.mark.parametrize("offset", [0, 10])
def test_delivery_conditions(batch, offset):
    prior, main, equivalent, changed, bound = batch["rows"][offset : offset + 5]
    original, other = main["instance"], equivalent["instance"]
    nodes = original["nodes"]
    assert all(
        sum(prior["instance"]["nodes"][i]["demand"] for i in group) == original["capacity"] - 1
        for group in prior["groups"]
    )
    assert all(
        sum(nodes[i]["demand"] for i in group) == original["capacity"] for group in main["groups"]
    )
    assert all(n["id"] == i for i, n in enumerate(nodes))
    assert other["nodes"][0] == nodes[0]
    mapping = {i: 1 + i % (len(nodes) - 1) for i in range(1, len(nodes))}
    assert other["nodes"][1:] == [dict(n, id=mapping[n["id"]]) for n in nodes[1:]]
    reverse = {v: k for k, v in mapping.items()}
    assert main["groups"] == [[reverse[i] for i in g] for g in equivalent["groups"]]

    def check(row, routes=None, valid=True):
        answer = check_routes(row["instance"], {"routes": routes or row["groups"]})
        assert answer["consistency"] == "pass"
        assert answer["feasibility"] == ("pass" if valid else "fail")
        objective = answer["recomputed_objective"]
        assert objective["fleet_violation"] == 0
        return objective["total_distance"]

    check(prior)
    assert check(main) == check(equivalent) == check(changed, main["groups"], valid=False)
    check(changed)
    assert sorted(n["demand"] for n in changed["instance"]["nodes"]) == sorted(
        n["demand"] for n in nodes
    )
    depot, *customers = bound["instance"]["nodes"]
    assert all(n["demand"] == original["capacity"] for n in customers)
    assert check(bound) == 2 * sum(
        math.floor(math.hypot(n["x"] - depot["x"], n["y"] - depot["y"]) + 0.5) for n in customers
    )
    check(bound, [bound["groups"][0] + bound["groups"][1], *bound["groups"][2:]], valid=False)


def _pallets(row):
    return {
        o["order_id"]: calc_pallets([SPU(**s) for s in o["spu_list"]])
        for o in row["instance"]["orders"]
    }


@pytest.mark.parametrize("offset", [5, 15])
def test_loading_conditions_with_frozen_checker(batch, offset, tmp_path):
    prior, main, equivalent, changed, bound = batch["rows"][offset : offset + 5]
    k = len(main["groups"])
    assert sum(_pallets(prior).values()) == 39 * (k - 1)
    assert sum(_pallets(main).values()) == 40 * k
    assert sum(_pallets(changed).values()) == 40 * k + 1
    assert max(v.capacity for v in VEHICLE_TYPES.values()) == 40
    assert 10 <= sum(_pallets(bound).values()) <= 12
    assert max(v.capacity for v in VEHICLE_TYPES.values() if v.cost < 1800) == 6
    for i, (left, right) in enumerate(
        zip(reversed(main["instance"]["orders"]), equivalent["instance"]["orders"], strict=True), 1
    ):
        assert right == dict(left, order_id=f"MX-{i:02d}", spu_list=left["spu_list"][::-1])
        assert _pallets(main)[left["order_id"]] == _pallets(equivalent)[right["order_id"]]

    def check(row, groups=None, last="HQ40", valid=True):
        groups = groups or row["groups"]
        vehicles, assignment = {}, {}
        for i, group in enumerate(groups):
            vid = str(i)
            vehicles[vid] = {
                "vehicle_id": vid,
                "region": row["instance"]["orders"][0]["pickup_city"],
                "vehicle_type": last if i == len(groups) - 1 else "HQ40",
                "order_ids": group,
            }
            assignment.update(dict.fromkeys(group, vid))
        root = tmp_path / str(len(list(tmp_path.iterdir())))
        root.mkdir()
        result = frozen_check(
            root, row["instance"], {"vehicles": vehicles, "assignment": assignment}, warehouse=True
        )
        assert result["consistency"] == "pass"
        assert result["feasibility"] == ("pass" if valid else "fail")
        obj = result["recomputed_objective"]
        return obj["subcategory_splits"], obj["total_cost"]

    assert check(prior) == (k - 2, 3300 * (k - 1))
    assert check(main) == check(equivalent) == (k - 1, 3300 * k)
    check(changed, main["groups"], valid=False)
    assert check(changed) == (k, 3300 * (k + 1))
    assert check(changed, last="T10") == (k, 3300 * k + 1800)
    assert check(bound, last="T10") == (0, 1800)
    check(bound, last="T5", valid=False)


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "extra",
        "reorder",
        "repeat",
        "wrong_origin",
        "wrong_witness",
        "mutation",
        "duplicate",
        "bad_schema",
    ],
)
def test_whole_table_required(batch, fault):
    rows = batch["rows"]
    if fault == "missing":
        rows.pop()
    elif fault == "extra":
        rows.append(deepcopy(rows[-1]))
    elif fault == "reorder":
        rows.reverse()
    elif fault == "repeat":
        rows[1]["position"] = 1
    elif fault == "wrong_origin":
        rows[0]["origin"] = rows[1]["origin"]
    elif fault == "wrong_witness":
        rows[5]["groups"][0].pop()
    elif fault == "mutation":
        rows[0]["instance"]["name"] = "edited"
    elif fault == "duplicate":
        rows[0].update(instance=rows[1]["instance"], groups=rows[1]["groups"])
    elif fault == "bad_schema":
        rows[-1]["instance"]["orders"][0]["spu_list"][0]["quantity"] = True
    with pytest.raises(ValueError):
        orders.public_inputs(batch, "rehearsal")


@pytest.mark.parametrize("index", [1, 6])
def test_known_cases_do_not_become_new_by_renaming(batch, index):
    row = batch["rows"][index]
    other = deepcopy(row["instance"])
    if "nodes" in other:
        for node in other["nodes"]:
            node.update(x=700 - node["x"], y=30 + node["y"])
        other["nodes"].reverse()
    else:
        for n, order in enumerate(other["orders"]):
            order["order_id"] = str(n)
        other["orders"].reverse()
    known = [{"origin": "another study", "instance": other}]
    with pytest.raises(ValueError, match="collision"):
        orders.validate(batch, "rehearsal", known=known)
    with pytest.raises(ValueError, match="collision"):
        orders.validate(batch, "rehearsal", known=[{"origin": row["origin"], "instance": {}}])
    with pytest.raises(ValueError):
        orders.validate(batch, "rehearsal", known=[{"origin": "unparsed", "instance": {}}])


def test_failures_preserve_all_positions_and_existing_instances(tmp_path, monkeypatch):
    draw, verify = conditions.draw, conditions.verify
    attempts = []

    def fail_draw(block, role, origin):
        attempts.append(origin)
        if block == "cv1" and role == "main":
            raise ValueError("draw failed")
        return draw(block, role, origin)

    def fail_validation(row):
        if row["position"] in (6, 13):
            raise ValueError("invalid order")
        verify(row)

    monkeypatch.setattr(conditions, "draw", fail_draw)
    monkeypatch.setattr(conditions, "verify", fail_validation)
    failed = orders.generate("rehearsal")
    path = tmp_path / "original.json"
    orders.write_batch(path, failed)
    assert len(attempts) == len(set(attempts)) == 8
    assert orders.read_batch(path) == failed
    rows = failed["rows"]
    assert len(rows) == 20
    assert [r["position"] for r in rows if r["status"] == "failed"] == [2, 6, 13]
    assert [r["position"] for r in rows if r["status"] == "not_run"] == [3, 4, 5]
    assert rows[1]["error"] == "ValueError: draw failed"
    assert rows[5]["instance"] and rows[12]["groups"] and rows[-1]["status"] == "ok"
    with pytest.raises(ValueError, match="incomplete generation"):
        orders.public_inputs(failed, "rehearsal")
    assert len(attempts) == 8
