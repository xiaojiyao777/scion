"""Rehearsal only. The two partial changes here are private evaluator controls."""

import random
from copy import deepcopy

import new_orders as orders
import pytest
from scion.tests.test_observation_execution import (
    CVRP,
    RUN,
    WAREHOUSE,
    binding,
    frozen_check,
    service,
    stderr,
)
from tools.p7_synthetic_cases import case_key


@pytest.fixture
def batch(tmp_path):
    path = tmp_path / "all.json"
    orders.write_batch(path, orders.generate("rehearsal"))
    value = orders.read_batch(path)
    orders.validate(value, "rehearsal")
    return value


def test_positions_and_projection(batch, tmp_path):
    state = random.getstate()
    public = orders.public_inputs(batch, "rehearsal")
    assert tuple(public) == ("cv", "wh")
    assert [r["position"] for r in batch["rows"]] == [1, 2, 3, 4]
    assert len({case_key(r["instance"]) for r in batch["rows"]}) == 4
    for r in batch["rows"]:
        group = public[r["block"]]
        assert set(group) == {"problem", "prior", "current"}
        assert r["problem"] == group["problem"]
        assert group[r["role"]] == [r["instance"]]
        group[r["role"]][0].clear()
    path = tmp_path / "all.json"
    assert orders.read_batch(path) == batch == orders.generate("rehearsal")
    assert random.getstate() == state
    with pytest.raises(FileExistsError):
        orders.write_batch(path, {})
    path.write_bytes(b'{"rows":[],' + path.read_bytes()[1:])
    with pytest.raises(ValueError):
        orders.read_batch(path)


def _partial(prior, current, group):
    before, after = prior["instance"], current["instance"]
    name, key = ("nodes", "id") if "nodes" in before else ("orders", "order_id")
    part = deepcopy(before)
    changes = []
    for i, (left, right) in enumerate(zip(before[name], after[name], strict=True)):
        assert left[key] == right[key]
        if left != right and left[key] in prior["groups"][group]:
            changes.append(left[key])
            part[name][i] = right
    assert len(changes) == 1
    return part


def _load_solution(groups, *tail):
    vehicles, assignment = {}, {}
    kinds = ["HQ40"] * 4 + list(tail)
    for index, (group, kind) in enumerate(zip(groups, kinds, strict=True)):
        vid = str(index)
        vehicles[vid] = {
            "vehicle_id": vid,
            "region": "Dongguan",
            "vehicle_type": kind,
            "order_ids": group,
        }
        assignment.update(dict.fromkeys(group, vid))
    return {"vehicles": vehicles, "assignment": assignment}


@pytest.mark.parametrize("index", [0, 2])
def test_isolated_witnesses_and_partial_changes(batch, tmp_path, index):
    prior, current = batch["rows"][index : index + 2]
    before, after = prior["instance"], current["instance"]
    conflict, preserved = (_partial(prior, current, g) for g in (0, 2))
    if index == 0:
        assert len({(n["x"], n["y"]) for n in before["nodes"]}) == 31
        assert [
            sum(before["nodes"][i]["demand"] for i in group)
            for group in prior["groups"]
        ] == [38, 34, 34, 34, 34]
        delta = []
        for left, right in zip(before["nodes"], after["nodes"], strict=True):
            if left != right:
                assert right == dict(left, demand=right["demand"])
                delta.append(right["demand"] - left["demand"])
        assert len(delta) == 2 and delta[0] == delta[1] and 3 <= delta[0] <= 5
        old = {"routes": prior["groups"]}
        new = {"routes": current["groups"]}
    else:
        assert len(before["orders"]) == len(after["orders"]) == 20
        assert before["amount_limits"] == after["amount_limits"]
        changed = []
        for left, right in zip(before["orders"], after["orders"], strict=True):
            if left != right:
                assert right == dict(left, pickup_name="QN8")
                changed.append(right["vehicle_subcategory"])
        assert sorted(changed) == [91, 92]
        for data, counts in ((before, [4, 3]), (after, [5, 4])):
            assert [
                len(
                    {
                        o["pickup_name"]
                        for o in data["orders"]
                        if o["vehicle_subcategory"] == c
                    }
                )
                for c in (91, 92)
            ] == counts
        old = _load_solution(prior["groups"], "T5")
        new = _load_solution(current["groups"], "T10")

    def check(name, data, solution, valid=True):
        folder = tmp_path / name
        folder.mkdir()
        result = frozen_check(folder, data, solution, warehouse=index == 2)
        assert result["consistency"] == "pass"
        assert result["feasibility"] == ("pass" if valid else "fail")
        return result["recomputed_objective"]

    baseline = check("baseline", before, old)
    assert check("preserved", preserved, old) == baseline
    check("conflict", conflict, old, valid=False)
    check("both", after, old, valid=False)
    repaired = check("repaired", after, new)
    if index == 0:
        assert baseline["fleet_violation"] == repaired["fleet_violation"] == 0
        assert baseline["total_distance"] <= 754
        assert repaired["total_distance"] >= 823
    else:
        assert baseline == {"subcategory_splits": 2, "total_cost": 14400}
        assert repaired == {"subcategory_splits": 3, "total_cost": 15000}
        separated = deepcopy(current["groups"])
        separated.append([separated[4].pop()])
        assert check("separate", after, _load_solution(separated, "T5", "T10")) == {
            "subcategory_splits": 3,
            "total_cost": 16200,
        }


@pytest.mark.parametrize("index", [0, 2])
def test_rehearsal_public_execution(batch, tmp_path, index):
    """Original solver scores are diagnostic. No equality or improvement requirement."""
    wh = index == 2
    source = (
        binding(WAREHOUSE, {"operator_selection": "registry"}) if wh else binding(CVRP)
    )
    args = (
        {"time_limit_sec": 2, "max_iterations": 150} if wh else {"time_limit_sec": 0.25}
    )
    svc = service(tmp_path, warehouse=wh, bounded_subject_diagnostics=True)
    pair = batch["rows"][index : index + 2]
    for label, data in (
        ("prior", pair[0]["instance"]),
        ("preserved", _partial(*pair, 2)),
        ("conflict", _partial(*pair, 0)),
        ("current", pair[1]["instance"]),
    ):
        result = svc.observe(
            binding=source,
            raw_input=orders._raw(data),
            public_args=args,
            seed=29,
            limits=RUN,
        )
        assert result["data"] == "valid", stderr(svc, result)
        checked = result["check"]
        print(pair[0]["block"], label, checked)
        assert checked["consistency"] == checked["feasibility"] == "pass"
        if not wh:
            assert checked["recomputed_objective"]["fleet_violation"] == 0
    assert svc.usage["started_subjects"] == svc.usage["started_checkers"] == 4


@pytest.mark.parametrize(
    "fault", ["row", "position", "origin", "groups", "mutation", "sequence"]
)
def test_incomplete_or_mutated_table_rejected(batch, fault):
    rows = batch["rows"]
    if fault == "row":
        rows.pop()
    elif fault == "position":
        rows.reverse()
    elif fault == "origin":
        rows[0]["origin"] = "another"
    elif fault == "groups":
        rows[3]["groups"][4].pop()
    elif fault == "mutation":
        rows[2]["instance"]["orders"][0]["urgent"] = 0
    else:
        batch["sequence"] = "unknown"
    with pytest.raises(ValueError):
        orders.public_inputs(batch, "rehearsal")


@pytest.mark.parametrize("index", [1, 3])
def test_known_equivalence_or_source_collision(batch, index):
    row = batch["rows"][index]
    case = deepcopy(row["instance"])
    if index == 1:
        for n in case["nodes"]:
            n["x"] = 1000 - n["x"]
        case["nodes"].reverse()
    else:
        for i, o in enumerate(case["orders"]):
            o["order_id"] = str(i)
            if o["locked_vehicle_id"] is not None:
                o["locked_vehicle_id"] = "renamed"
        case["orders"].reverse()
    for item in (
        {"origin": "old", "instance": case},
        {"origin": row["origin"], "instance": {}},
        {"origin": "old", "instance": row["instance"]},
    ):
        with pytest.raises(ValueError, match="collision"):
            orders.public_inputs(batch, "rehearsal", known=[item])


def test_failed_allocation_retained(monkeypatch, tmp_path):
    verify = orders._verify

    def fail(row):
        if row["position"] in (1, 4):
            raise ValueError("checker unavailable")
        verify(row)

    monkeypatch.setattr(orders, "_verify", fail)
    path = tmp_path / "failed.json"
    orders.write_batch(path, orders.generate("rehearsal"))
    batch = orders.read_batch(path)
    rows = batch["rows"]
    assert [r["status"] for r in rows] == ["failed", "not_run", "ok", "failed"]
    assert rows[1]["error"] == "prior unavailable" and rows[1]["instance"] is None
    assert rows[0]["instance"] and rows[3]["groups"]
    with pytest.raises(ValueError, match="incomplete generation"):
        orders.public_inputs(batch, "rehearsal")


def test_missing_or_misidentified_exposure_sources(tmp_path, batch):
    with pytest.raises(FileNotFoundError):
        orders.known_orders(tmp_path)
    prior = tmp_path / "v05-p6-transfer-pilot-sol62-20261226/private/batch.json"
    prior.parent.mkdir(parents=True)
    orders.write_batch(prior, batch)
    with pytest.raises(ValueError, match="prior batch"):
        orders.known_orders(tmp_path)
    for item in ({"origin": "old"}, {"origin": "", "instance": {}}):
        with pytest.raises(ValueError, match="unknown exposure"):
            orders.validate(batch, "rehearsal", known=[item])
