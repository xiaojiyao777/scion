"""Small deterministic tests only. No full solver run, provider, or archived script."""

import json
from itertools import permutations

import cv_delivery as cv
import pytest
from scion.problems.cvrp.models import CvrpInstance, CvrpNode
from scion.problems.cvrp.policies.baseline_modules.state import _Route, _Solution


def sample():
    nodes = tuple(CvrpNode(i, x, 0, int(i != 0)) for i, x in enumerate([0, -5, 5, -6, 6, 8, 12]))
    instance = CvrpInstance("line", 2, 0, nodes, allowed_routes=3)
    return _Solution(instance, [_Route(instance, line) for line in ((1, 2), (3, 4), (5, 6))])


class Clock:
    def __init__(self, ticks=100):
        self.ticks = ticks
        self.probes = []
        self.updates = []

    def remaining_time(self):
        self.ticks -= 1
        return 0.080 if self.ticks >= 0 else 0.051

    def record_best_update(self, routes, **metadata):
        self.updates.append((routes, metadata))

    def record_objective_probe(self, name, solution, *, metadata):
        self.probes.append((name, solution.total_cost, metadata))


@pytest.mark.parametrize("capacity", [3, 4, 5])
def test_small_repartition_matches_capacity_constrained_enumeration(capacity):
    nodes = tuple(
        CvrpNode(i, x, i % 2, demand)
        for i, (x, demand) in enumerate([(0, 0), (3, 1), (-3, 2), (-5, 0), (5, 2), (-9, 1)])
    )
    instance = CvrpInstance("test", capacity, 0, nodes, allowed_routes=2)
    result = cv.repartition(instance, instance.customer_ids, lambda: False)
    expected = min(
        instance.route_distance(row[:k]) + instance.route_distance(row[k:])
        for row in permutations(instance.customer_ids)
        for k in range(1, len(row))
        if max(instance.route_load(row[:k]), instance.route_load(row[k:])) <= capacity
    )
    assert all(result)
    assert sorted(result[0] + result[1]) == list(instance.customer_ids)
    assert max(map(instance.route_load, result)) <= capacity
    assert sum(map(instance.route_distance, result)) == expected


def test_strictly_better_or_keep_untouched_incumbent():
    incumbent = sample()
    clock = Clock()
    improved = cv.refine(incumbent, clock, 0.05)
    assert improved.is_feasible()
    assert incumbent.routes_as_tuples() == ((1, 2), (3, 4), (5, 6))
    assert improved.routes_as_tuples()[2] == (5, 6)
    assert len(clock.updates) == 1
    assert (
        clock.updates[0][1]["delta_from_previous_best"]
        == incumbent.total_cost - improved.total_cost
        > 0
    )
    assert json.loads(clock.probes[0][2]["routes"])[2] == [5, 6]
    assert clock.probes[1][2]["stop"] == "improved"
    again = Clock()
    assert cv.refine(improved, again, 0.05) is improved
    assert not again.updates
    assert again.probes[1][2]["completed"] == 3


@pytest.mark.parametrize("ticks", [0, 1, 3, 4, 5, 6])
def test_deadline_before_during_or_just_before_commit_keeps_original(ticks):
    initial = sample()
    clock = Clock(ticks)
    assert cv.refine(initial, clock, 0.05) is initial
    assert not clock.updates and clock.probes[-1][2]["stop"] == "deadline"
    assert initial.routes_as_tuples() == ((1, 2), (3, 4), (5, 6))


def test_size_limit_precedes_exponential_work():
    instance = CvrpInstance(
        "long", 7, 0, tuple(CvrpNode(i, i, 0, int(i > 0)) for i in range(22)), allowed_routes=3
    )
    best = _Solution(instance, [_Route(instance, range(k, k + 7)) for k in (1, 8, 15)])
    clock = Clock()
    assert cv.refine(best, clock, 0.05) is best
    assert clock.probes[1][2]["attempted"] == 0
    assert clock.probes[1][2]["stop"] == "size"


def test_temporary_tree_changes_only_tail_and_scheduler():
    base, tree = cv.programs("R"), cv.programs("T")
    tail_path = "policies/baseline_modules/tail.py"
    assert tree.keys() - base.keys() == {tail_path}
    assert [k for k in base if base[k] != tree[k]] == [cv.ref.SCHEDULER]
    for key in [tail_path, cv.ref.SCHEDULER]:
        compile(tree[key], key, "exec")
    scheduler = tree[cv.ref.SCHEDULER]
    assert scheduler.index(b"self._initial_solution") < scheduler.index(b"reserve += 0.030")
    assert scheduler.index(b"reserve = original_reserve") < scheduler.index(b"best = refine(")


@pytest.fixture
def records(monkeypatch):
    monkeypatch.setattr(cv, "opening", lambda a, b: True)
    return [
        {
            "plan": plan,
            "result": {
                "distance": 100 if plan["arm"] == "R" or plan["case"] == "old" else 95,
                "tail": {"before": 100, "tail_overrun": False} if plan["arm"] == "T" else None,
                "solve_overrun": False,
                "process_overrun": False,
                "observation_overrun": False,
            },
        }
        for plan in cv.matrix()
    ]


def test_fixed_matrix_opposite_orders_and_old_ties(records):
    assert len(records) == 40
    assert "".join(r["plan"]["arm"] for r in records) == "RTTR" * 10
    data = cv.compare(records)
    assert data["stable"] and data["repeated"] == [1, 2, 3, 17, 31, 41]
    assert [p["outcome"] for p in data["pairs"]] == ["gain"] * 12 + ["tie"] * 8


def test_old_loss_and_positive_local_with_negative_net(records):
    records[-2]["result"]["distance"] = 101
    records[-2]["result"]["tail"]["before"] = 104
    data = cv.compare(records)
    assert not data["stable"] and len(data["repeated"]) == 6
    last = data["pairs"][-1]
    assert (last["net"], last["local"], last["gap"]) == (-1, 3, 4)


@pytest.mark.parametrize(
    "code", ["process_overrun", "observation_overrun", "solve_overrun", "tail_overrun", "not_run"]
)
def test_unusable_arm_keeps_denominator_and_blocks_claim(records, code):
    if code == "not_run":
        del records[1]["result"]
    elif code == "tail_overrun":
        records[1]["result"]["tail"][code] = True
    else:
        records[1]["result"][code] = True
    data = cv.compare(records)
    assert not data["stable"] and 1 not in data["repeated"]
    assert len(data["pairs"]) == 20 and data["pairs"][0]["outcome"] == "incomplete"


def test_mismatched_opening_blocks_stability(records, monkeypatch):
    monkeypatch.setattr(cv, "opening", lambda a, b: False)
    assert not cv.compare(records)["stable"]


@pytest.mark.parametrize("fault", ["arm", "case", "order", "seed"])
def test_reject_allocation_changes(records, fault):
    records[0]["plan"][fault] = "wrong"
    with pytest.raises(ValueError, match="allocation"):
        cv.compare(records)
