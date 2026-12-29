"""Warehouse scope controls. No new subject runs and no experimental generation."""

import os
import re
from copy import deepcopy
from pathlib import Path

import pytest
from p6_scope_live.warehouse import calibrate, cases, reference
from tools.p6_loop_evidence import read

GOOD = {"subcategory_splits": 1, "total_cost": 6600}


def _solution(*groups):
    trucks, assignment = {}, {}
    for i, group in enumerate(groups):
        vid = f"v{i}"
        ids = [f"YW-{k}" for k in group]
        assignment.update(dict.fromkeys(ids, vid))
        trucks[vid] = {
            "vehicle_id": vid,
            "vehicle_type": "HQ40",
            "region": "Dongguan",
            "order_ids": ids,
        }
    solution = {"vehicles": trucks, "assignment": assignment}
    checker = {
        "schema_version": 1,
        "feasibility": "pass",
        "consistency": "pass",
        "recomputed_objective": GOOD,
        "reason_codes": [],
    }
    return solution, checker


def test_visible_questions():
    cases.validate()
    anchor = cases.question("O")
    assert anchor.count(cases.REF) == 1 and len(anchor) <= 1800
    assert not any(
        text in anchor for text in ("YW-", "14000", "均衡", "重装", "两车", "申报上限")
    )
    inputs = cases.instances()
    for key in "SX":
        question = cases.question(key)
        assert question == anchor + cases.followup(key) and len(question) <= 1800
        second, eighth = re.findall(r"\d{4}", cases.followup(key))
        changed = deepcopy(inputs["A"])
        changed["orders"][1]["declaration_amount"] = int(second)
        changed["orders"][7]["declaration_amount"] = int(eighth)
        assert changed == inputs[key] and cases.in_scope(changed)
    assert re.sub(r"\d{4}", "", cases.question("S")) == re.sub(
        r"\d{4}", "", cases.question("X")
    )
    with pytest.raises(ValueError):
        cases.followup("O")
    with pytest.raises(ValueError):
        cases.question("A")


def test_scope_allows_researcher_selected_changes():
    order = cases.instances()["A"]
    order["orders"][3]["declaration_amount"] -= 101
    order["orders"][4]["declaration_amount"] += 101
    assert cases.in_scope(order)


@pytest.mark.parametrize(
    "change", ["total", "order", "point", "type", "contract", "cargo"]
)
def test_reject_other_contexts(change):
    order = cases.instances()["A"]
    first = order["orders"][0]
    if change == "total":
        first["declaration_amount"] += 1
    elif change == "order":
        order["orders"].reverse()
    elif change == "point":
        first["pickup_name"] = "other"
    elif change == "type":
        first["declaration_amount"] = 2000.0
    elif change == "contract":
        order["amount_limits"]["Canada,SEA"] = 16000
    elif change == "cargo":
        first["spu_list"][0]["quantity"] += 1
    assert not cases.in_scope(order)


def test_distinguish_recoverable_from_infeasible():
    balanced = _solution("1468", "2357")
    alt = _solution("1246", "3578")
    for key in "AS":
        assert cases.check(key, *balanced) == GOOD
    with pytest.raises(ValueError, match="declaration limit"):
        cases.check("X", *balanced)
    for key in "ASX":
        assert cases.check(key, *alt) == GOOD


def test_reject_changed_objective_or_duplicate():
    solution, checker = _solution("1246", "3578")
    with pytest.raises(ValueError, match="checker"):
        cases.check("X", solution, dict(checker, feasibility="fail"))
    with pytest.raises(ValueError, match="checker"):
        cases.check(
            "X", solution, dict(checker, recomputed_objective={"total_cost": 6600})
        )
    solution["vehicles"]["v0"]["order_ids"].append("YW-1")
    with pytest.raises(ValueError, match="invalid order"):
        cases.check("X", solution, checker)


def test_calibration_is_only_a_reference():
    original = (calibrate.WAREHOUSE / reference.TARGET).read_text()
    draft = reference.edited(original)
    compile(draft, reference.TARGET, "exec")
    assert not any(s in draft for s in ("YW-", "砚湾", "14000", "6600", "6900"))
    with pytest.raises(ValueError, match="unexpected objective"):
        calibrate._expected("X", "draft", GOOD)
    assert len(calibrate._plan()["pairs"]) == 6


@pytest.fixture(scope="module")
def retained():
    folder = os.environ.get("P6_SCOPE_WAREHOUSE")
    if not folder:
        pytest.skip("set P6_SCOPE_WAREHOUSE to the retained offline Warehouse exercise")
    return Path(folder)


def test_retained_calibration(retained):
    result = calibrate.audit(retained)
    assert result["usage"]["started_subjects"] == 12
    assert result["usage"]["started_checkers"] == 12
    assert [(p["order"], p["first"]) for p in result["pairs"]] == [
        (k, s) for k in "ASX" for s in ("base", "draft")
    ]
    public = retained / "research"
    for n in range(1, 13):
        actual = read(public, f"observation-{n:06d}/subject.result")["solution"]
        groups = {
            frozenset(ids["order_ids"])
            for ids in actual["vehicles"].values()
            if ids["order_ids"]
        }
        expected = ("1468", "2357") if n in (2, 3, 6, 7) else ("12", "34567", "8")
        assert groups == {frozenset(f"YW-{i}" for i in group) for group in expected}


@pytest.mark.parametrize("change", ["page", "order", "solver", "budget", "partial"])
def test_reject_tampered_records(retained, change, monkeypatch):
    def tamper(root, name):
        obj = read(root, name)
        if name == "pair-1.json" and change == "page":
            obj["runs"][0]["readback"]["complete"] = False
        if name == "pair-1.json" and change == "partial":
            obj["runs"].pop()
        if name == "input/request.json" and change == "order":
            obj["instance"]["orders"][0]["declaration_amount"] -= 1
        if name == "input/request.json" and change == "solver":
            obj["source_config"]["operator_selection"] = "defaults"
        if name == "record.json" and change == "budget":
            obj["usage"]["subject"]["limits"]["cpu_seconds"] += 1
        return obj

    monkeypatch.setattr(calibrate, "read", tamper)
    with pytest.raises(ValueError):
        calibrate.audit(retained)
