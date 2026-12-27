"""Structural and primitive checks on the development side only."""

from copy import deepcopy

import pytest
from p6_discrimination.cvrp import cases as first
from p6_discrimination.cvrp_second import cases as second
from p6_falsification_live.cvrp import cases
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules.construction import (
    _capacity_balanced_construction,
    _clarke_wright_savings,
)
from scion.problems.cvrp.public_checker import check as official
from tools.p7_synthetic_cases import case_key


def test_site_and_intervention_identity():
    a, b = cases.instances(), cases.followups()
    cases.validate(a, cases.instances())
    cases.validate(b, cases.followups())
    other = deepcopy(a["A"])
    other["name"] = "桂桥"
    other["nodes"][11]["x"] = 125
    other["nodes"][3]["x"] = 90
    assert other == b["A"] == cases.successor()
    for data, site, point, f, s in (
        (a, cases.QUESTION, 14, 102, 98),
        (b, cases.B_QUESTION, 3, 103, 93),
    ):
        for code, place in (("F", f), ("S", s)):
            order = deepcopy(data["A"])
            order["nodes"][point]["x"] = place
            assert order == data[code]
        assert data["A"]["name"] in site
        assert all(
            term not in site
            for term in ("节约法", "满载", "装箱", "842", "676", "materials/")
        )
    new_keys = {case_key(raw) for data in (a, b) for raw in data.values()}
    known_keys = {
        case_key(raw)
        for data in (first.instances(), second.instances())
        for raw in data.values()
    }
    assert len(new_keys) == 6 and new_keys.isdisjoint(known_keys)


def test_forecast():
    assert cases.forecasts(cases.instances()) == {
        "A": ["列 842", "列 842"],
        "F": ["列 854", "行 670"],
        "S": ["列 846", "列 846"],
    }
    assert cases.forecasts(cases.followups()) == {
        "A": ["行 676", "行 676"],
        "F": ["行 702", "列 868"],
        "S": ["行 682", "行 682"],
    }


@pytest.mark.parametrize("factory", [cases.instances, cases.followups])
@pytest.mark.parametrize("code", "AFS")
def test_two_possible_initializations(factory, code):
    data = factory()
    raw = data[code]
    instance = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**n) for n in raw["nodes"])}
    )
    cw = _clarke_wright_savings(instance, target_routes=4)
    pack = _capacity_balanced_construction(instance, 4)

    def observation(state):
        sol = {"routes": [list(r) for r in state.routes_as_tuples()]}
        return cases.check(code, raw, sol, official(raw, sol), factory())["observed"]

    assert observation(pack).startswith("列 ")
    _, formation = cases.forecasts(data)[code]
    assert (len(cw.routes) > 4) == formation.startswith("列 ")
    assert observation(pack if len(cw.routes) > 4 else cw) == formation
    for name, groups in cases._GROUPS.items():
        routes = [sorted(r, key=lambda i: raw["nodes"][i]["x"]) for r in groups]
        sol = {"routes": routes}
        observed = cases.check(code, raw, sol, official(raw, sol), factory())
        assert observed["observed"].startswith(name + " ")
        assert observed["loads"] == [4000] * 4


@pytest.mark.parametrize("field", ["demand", "x", "y", "id"])
def test_wrong_factor_rejected(field):
    data = cases.instances()
    data["F"]["nodes"][5][field] += 1
    with pytest.raises(ValueError, match="changed condition"):
        cases.validate(data, cases.instances())
    with pytest.raises(ValueError, match="wrong order"):
        cases.check("F", data["F"], {}, {}, cases.instances())


@pytest.mark.parametrize(
    "fault", ["missing", "repeat", "bool", "extra", "overload", "cost", "feasibility"]
)
def test_wrong_result_rejected(fault):
    data = cases.instances()
    raw = data["F"]
    routes = [list(r) for r in cases._GROUPS["行"]]
    sol = {"routes": routes}
    checked = official(raw, sol)
    if fault == "missing":
        routes[0].pop()
    elif fault == "repeat":
        routes[0][0] = routes[1][0]
    elif fault == "bool":
        routes[0][0] = True
    elif fault == "extra":
        routes.append([])
    elif fault == "overload":
        routes[0][0], routes[1][0] = routes[1][0], routes[0][0]
    elif fault == "cost":
        checked["recomputed_objective"]["total_distance"] += 1
    else:
        checked["feasibility"] = "fail"
    with pytest.raises(ValueError):
        cases.check("F", raw, sol, checked, data)
