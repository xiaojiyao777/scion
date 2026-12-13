"""Independent small controls. No archived input or live solver required."""

from itertools import permutations

import cv_pair
import cv_probe
import pytest
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules.state import _Route, _Solution


def customer_set(points):
    nodes = tuple(CvrpNode(i, x, 0, int(i > 0)) for i, x in enumerate(points))
    return CvrpInstance("line", 2, 0, nodes, allowed_routes=3)


def example():
    problem = customer_set([0, -4, 4, -5, 5, 20, 21])
    return _Solution(problem, [_Route(problem, pair) for pair in ((1, 2), (3, 4), (5, 6))])


class Context:
    def __init__(self, checks=10000):
        self.remaining = checks
        self.updates = []
        self.probes = []

    def remaining_time(self):
        self.remaining -= 1
        return 0.09 if self.remaining >= 0 else 0.049

    def record_best_update(self, routes, **kwargs):
        self.updates.append((routes, kwargs))

    def record_objective_probe(self, name, solution, metadata):
        self.probes.append((name, solution.total_cost, metadata))


def test_capacity_and_exact_subproblem_preserve_unselected_route():
    initial = example()
    original = initial.routes_as_tuples()
    context = Context()
    current = cv_pair.finish(initial, context, 0.05)
    problem = current.instance
    brute = min(
        problem.route_distance(row[:2]) + problem.route_distance(row[2:])
        for row in permutations((1, 2, 3, 4))
    )
    assert current.total_cost == brute + initial.routes[2].cost < initial.total_cost
    assert current.routes_as_tuples()[2] == original[2]
    assert initial.routes_as_tuples() == original
    assert current.is_feasible()
    assert context.probes[-1][2]["stop"] == "improved"
    assert (
        context.updates[0][1]["delta_from_previous_best"] == initial.total_cost - current.total_cost
    )
    assert len(context.updates) == 1
    assert cv_pair.finish(current, Context(), 0.05) is current


@pytest.mark.parametrize("checks", [0, 3, 7])
def test_timeout_keeps_complete_incumbent(checks):
    initial = example()
    original = initial.routes_as_tuples()
    context = Context(checks)
    assert cv_pair.finish(initial, context, 0.05) is initial
    assert initial.routes_as_tuples() == original
    assert not context.updates and context.probes[-1][2]["stop"] == "deadline"


def test_pair_size_and_work_bound():
    nodes = tuple(CvrpNode(i, i, 0, int(i > 0)) for i in range(29))
    instance = CvrpInstance("long", 7, 0, nodes, allowed_routes=4)
    best = _Solution(instance, [_Route(instance, range(i, i + 7)) for i in range(1, 29, 7)])
    context = Context()
    assert cv_pair.finish(best, context, 0.05) is best
    assert context.probes[-1][2]["attempted"] == 0
    assert not context.updates


def rows():
    return [
        {
            "plan": row,
            "evidence": {
                "A": {"distance": 500},
                "B": {"distance": 550},
                "C": {"distance": 510, "before": 550, "phase_ms": 35},
            }[row["arm"]],
        }
        for row in cv_probe.matrix()
    ]


def test_stage_gain_can_hide_full_regression():
    data = rows()
    pairs = cv_probe.comparisons(data)
    assert len(data) == 24 and len(pairs) == 8
    for pair in pairs:
        assert pair["phase_gain"] == 40
        assert pair["reservation_cost"] == 50
        assert pair["net"] == -10


@pytest.mark.parametrize("fault", ["seed", "arm", "duplicate", "missing", "order"])
def test_refuse_unpaired_comparison(fault):
    data = rows()
    if fault == "duplicate":
        data[1] = data[0]
    elif fault == "missing":
        data.pop()
    else:
        data[1]["plan"][fault] = None
    with pytest.raises(ValueError, match="allocation"):
        cv_probe.comparisons(data)


def test_cost_and_failure_retained_but_excluded():
    data = rows()
    data[0].pop("evidence")
    data[3]["evidence"]["phase_ms"] = 41
    results = cv_probe.comparisons(data)
    assert len(results) == 8 and "no valid" in results[0]["incomplete"]
    assert "outside" in results[1]["incomplete"]
    assert all("net" not in unit for unit in results[:2])


def test_checker_rejects_missing_customer_and_foreign_objective():
    data = {
        "name": "line",
        "capacity": 2,
        "depot": 0,
        "allowed_routes": 3,
        "use_integer_cost": True,
        "nodes": [vars(node) for node in example().instance.nodes],
    }
    with pytest.raises(ValueError, match="infeasible"):
        cv_probe.checked(data, {"routes": [[1, 2], [3, 4], [5]]})
    with pytest.raises(ValueError, match="checker replay"):
        cv_probe.checked(data, {"routes": [[1, 2], [3, 4], [5, 6]]}, {"feasibility": "pass"})


@pytest.mark.parametrize("fault", ["same_length", "unavailable", "wrong_scope", "duplicate"])
def test_projection_refuses_ambiguous_or_unavailable_note(tmp_path, monkeypatch, fault):
    monkeypatch.setattr(cv_probe, "PUBLIC", tmp_path)
    library = tmp_path / "continuity"
    library.mkdir()
    (tmp_path / "materials").mkdir()
    (tmp_path / "materials" / "000013.note").write_bytes(b"abc")
    (library / "note").write_bytes(b"abd" if fault == "same_length" else b"abc")
    item = {
        "origin_ref": "materials/000013.note",
        "ref": "note",
        "origin_scope": "session-000001",
        "availability": "available",
        "missing_dependencies": [],
        "bytes": 3,
    }
    if fault == "wrong_scope":
        item["origin_scope"] = "import-000001/session-000001"
    if fault == "unavailable":
        item["availability"] = "unavailable"
    cv_probe.save(
        library / "index.json", {"entries": [item, item] if fault == "duplicate" else [item]}
    )
    with pytest.raises(KeyError if fault == "wrong_scope" else ValueError):
        cv_probe.check_closure()


def test_no_improvement_with_false_attribution_is_rejected():
    instance = {
        "name": "line",
        "capacity": 2,
        "depot": 0,
        "allowed_routes": 3,
        "use_integer_cost": True,
        "nodes": [vars(node) for node in example().instance.nodes],
    }
    solution = {"routes": [[1, 2], [3, 4], [5, 6]]}
    distance = cv_probe.checked(instance, solution)
    diag = {
        "solver_algorithm_best_update_trace": [],
        "solver_algorithm_objective_probes": [
            {
                "name": "pair_before",
                "total_distance": distance,
                "elapsed_ms": 20,
                "metadata": {"routes": "[[1,2],[3,4],[5,6]]"},
            },
            {
                "name": "pair_after",
                "total_distance": distance,
                "elapsed_ms": 30,
                "metadata": {"attempted": 1, "completed": 1, "stop": "improved"},
            },
        ],
    }
    with pytest.raises(ValueError, match="false improvement"):
        cv_probe.verify_probe(instance, distance, solution, diag)
