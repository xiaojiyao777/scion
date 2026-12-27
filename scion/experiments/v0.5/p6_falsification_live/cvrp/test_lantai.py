"""Independent checks of the predicted deterministic construction."""

from copy import deepcopy

import pytest
from p6_falsification_live.cvrp import author, cases
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules.construction import (
    _capacity_balanced_construction,
    _clarke_wright_savings,
)
from scion.problems.cvrp.public_checker import check as official
from tools.p7_synthetic_cases import case_key


def test_new_input_projection():
    data = author.instances()
    author.validate(data)
    assert author.predictions() == {
        "A": ["行 2124", "行 2124"],
        "S": ["行 2126", "行 2126"],
        "F": ["行 2216", "列 2196"],
    }
    for code, y in (("F", 508), ("S", 553)):
        changed = deepcopy(data["A"])
        changed["nodes"][8]["y"] = y
        assert changed == data[code]
    assert (
        len(
            {
                case_key(raw)
                for src in (data, cases.instances(), cases.followups())
                for raw in src.values()
            }
        )
        == 9
    )
    assert "岚台" in author.QUESTION
    assert all(
        term not in author.QUESTION
        for term in ("节约法", "满载", "装箱", "2124", "2196", "materials/")
    )


@pytest.mark.parametrize("code", "AFS")
def test_initial_construction_optimal(code):
    raw = author.instances()[code]
    instance = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**n) for n in raw["nodes"])}
    )
    result = _clarke_wright_savings(instance, target_routes=4)
    assert (len(result.routes) > 4) == (code == "F")
    if len(result.routes) > 4:
        result = _capacity_balanced_construction(instance, 4)
    sol = {"routes": [list(r) for r in result.routes_as_tuples()]}
    observed = author.check(code, raw, sol, official(raw, sol))
    assert observed["observed"] == author.predictions()[code][1]
    alternatives = []
    for group in cases._GROUPS.values():
        routes = [sorted(r, key=lambda i: raw["nodes"][i]["y"]) for r in group]
        solution = {"routes": routes}
        checked = official(raw, solution)
        author.check(code, raw, solution, checked)
        alternatives.append(checked["recomputed_objective"]["total_distance"])
    assert len(set(alternatives)) == 2 and result.total_cost == min(alternatives)


@pytest.mark.parametrize("field", ["x", "y", "demand", "id"])
def test_reject_extra_change(field):
    data = author.instances()
    data["F"]["nodes"][1][field] += 1
    with pytest.raises(ValueError, match="wrong native order"):
        author.validate(data)
    with pytest.raises(ValueError, match="wrong native order"):
        author.check("F", data["F"], {}, {})


def test_real_group_but_wrong_report():
    raw = author.instances()["F"]
    routes = [
        sorted(r, key=lambda i: raw["nodes"][i]["y"]) for r in cases._GROUPS["行"]
    ]
    sol = {"routes": routes}
    checked = official(raw, sol)
    assert author.check("F", raw, sol, checked)["observed"] == "行 2216"
    checked["recomputed_objective"]["total_distance"] = 2196
    with pytest.raises(ValueError, match="wrong checker"):
        author.check("F", raw, sol, checked)
