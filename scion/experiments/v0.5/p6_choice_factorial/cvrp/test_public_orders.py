"""No new native benchmark, checker or provider invocation."""

from copy import deepcopy

import pytest
from p6_choice_factorial.cvrp import cases, order
from p6_choice_factorial.cvrp.audit import phases
from p6_counterevidence.conditions import initial
from p6_discrimination.cvrp import cases as coast
from p6_discrimination.cvrp_second import cases as crossing
from p6_discrimination.exercise import compare
from p6_falsification_live.cvrp import author
from p6_falsification_live.cvrp import cases as previous
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules.construction import (
    _capacity_balanced_construction,
    _clarke_wright_savings,
)
from tools.p7_synthetic_cases import case_key


def test_new_public_inputs():
    keys = {case_key(raw) for src in (cases, order) for raw in src.instances().values()}
    assert len(keys) == 6
    for prior in (
        previous.instances(),
        previous.followups(),
        author.instances(),
        coast.instances(),
        crossing.instances(),
        {c: initial("cv", c) for c in "AFS"},
    ):
        assert keys.isdisjoint(case_key(raw) for raw in prior.values())


@pytest.mark.parametrize(
    ("task", "customer", "s", "f", "predicted"),
    [
        (cases, 12, 312, 332, ("交错 4242", "交错 4246", "交错 4286", "按行 2912")),
        (order, 10, 523, 539, ("交错 11112", "交错 11118", "交错 11150", "按行 7838")),
    ],
)
def test_conditions_and_counterexample(task, customer, s, f, predicted):
    data = task.instances()
    task.validate(data)
    assert data["A"] == task.instance()
    a, b, c, d = predicted
    assert task.predictions() == {"A": [a, a], "S": [b, b], "F": [c, d]}
    for code, x in (("S", s), ("F", f)):
        raw = task.instance()
        raw["nodes"][customer]["x"] = x
        assert raw == data[code]
    assert data["A"]["name"] in task.QUESTION
    assert not any(
        term in task.QUESTION
        for term in (
            "按行",
            "交错",
            "装箱",
            "满载",
            "构造",
            "materials/",
            *(v.split()[1] for v in predicted),
        )
    )
    data["F"]["nodes"][1]["demand"] += 1
    with pytest.raises(ValueError, match="changed condition"):
        task.validate(data)


@pytest.mark.parametrize("task", [cases, order])
@pytest.mark.parametrize("code", "ASF")
def test_primitive_divergence_and_independent_witness(task, code):
    raw = task.instances()[code]
    native = CvrpInstance(
        **{**raw, "nodes": tuple(CvrpNode(**n) for n in raw["nodes"])}
    )
    cap = raw["allowed_routes"]
    savings = _clarke_wright_savings(native, cap)
    packed = _capacity_balanced_construction(native, cap)
    assert (len(savings.routes) == cap) == (code == "F")
    assert task._partition(packed.routes_as_tuples()) == task._COVERS["交错"]
    assert packed.total_cost == task.costs(raw)["交错"]
    if code == "F":
        assert task._partition(savings.routes_as_tuples()) == task._COVERS["按行"]
        assert savings.total_cost == task.costs(raw)["按行"]
    for name, cover in task._COVERS.items():
        sol = {"routes": [sorted(r, key=lambda i: raw["nodes"][i]["x"]) for r in cover]}
        value = task.costs(raw)[name]
        imitation = {
            "schema_version": 1,
            "consistency": "pass",
            "feasibility": "pass",
            "recomputed_objective": {
                "fleet_violation": 0,
                "total_distance": float(value),
                "routes": cap,
            },
            "reason_codes": [],
        }
        assert task.check(code, raw, sol, imitation)["observed"] == f"{name} {value}"
        imitation["recomputed_objective"]["total_distance"] += 1
        with pytest.raises(ValueError, match="wrong checker"):
            task.check(code, raw, sol, imitation)


def test_stability_is_insufficient_and_disagreement_rejected():
    forecast = order.predictions()
    sessions = {
        o: [{"code": c, "observed": "按行 7838"} for c in o] for o in ("ASFA", "AFSA")
    }
    assert compare(forecast, sessions)["separates_predictions"] is False
    mixed = deepcopy(sessions)
    mixed["AFSA"][0]["observed"] = "交错 11112"
    assert compare(forecast, mixed)["outcomes"]["A"]["verdict"] == "unstable"


def test_missing_probes_do_not_support_attribution():
    with pytest.raises(ValueError, match="missing initial probes"):
        phases({"solver_algorithm_objective_probes": []}, {})
