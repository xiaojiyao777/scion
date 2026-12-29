"""Scripted, single-file patch. The active CVRP library is left untouched."""

TARGET = "policies/baseline_modules/scheduler.py"
_OLD = """    def solve(self, instance, rng):
        start_ms = self.context.elapsed_ms()
        reserve = max(0.05, self.time_limit * EXIT_RESERVE_FRACTION)
"""

_SEARCH = """    def _full_triples(self, instance, reserve):
        from itertools import combinations, permutations
        from .state import _Route, _Solution

        fleet = instance.allowed_routes
        if not fleet or not 6 <= instance.customer_count <= 60 or instance.customer_count != 3 * fleet:
            return None
        ids = instance.customer_ids
        demands = {k: instance.demand(k) for k in ids}
        if sum(demands.values()) != fleet * instance.capacity or sum(sorted(demands.values())[:4]) <= instance.capacity:
            return None
        radius = {k: instance.distance(instance.depot, k) for k in ids}
        safety = reserve + max(0., self.context.remaining_time() - reserve) / 2
        remaining = 4096
        best = None

        def visit(rest, routes):
            nonlocal remaining, best
            if not remaining or self.context.remaining_time() <= safety:
                return True
            remaining -= 1
            if not rest:
                complete = _Solution(instance, [_Route(instance, tour) for tour in routes])
                if complete.is_feasible() and (best is None or complete.total_cost < best.total_cost):
                    best = complete
                return FIRST_ONLY
            anchor = max(rest, key=radius.get)
            others = tuple(k for k in rest if k != anchor)
            choices = []
            for n, (a, b) in enumerate(combinations(others, 2)):
                if n % 32 == 0 and self.context.remaining_time() <= safety:
                    return True
                if demands[a] + demands[b] + demands[anchor] != instance.capacity:
                    continue
                triple = (anchor, a, b)
                cost, tour = min((instance.route_distance(r), r) for r in permutations(triple))
                saving = 2 * sum(radius[k] for k in triple) - cost
                choices.append((-saving, tour))
            for _, tour in sorted(choices):
                if visit(tuple(k for k in others if k not in tour), routes + (tour,)):
                    return True
            return False

        visit(ids, ())
        return best

"""
_CALL = """
        triple = self._full_triples(instance, reserve)
        if triple is not None:
            self.context.record_objective_probe("full_triples", triple)
            return triple
"""


def patch(revised=False):
    return {
        "file_path": TARGET,
        "action": "modify",
        "edit_intent": "exact_replace",
        "old_string": _OLD,
        "new_string": _SEARCH.replace("FIRST_ONLY", str(not revised)) + _OLD + _CALL,
        "replace_all": False,
        "test_hint": "通过真实入口核小例的满载分组、完整覆盖及最短组内里程。",
    }


PROBE = """import random
import time

from policies import baseline_algorithm
from scion.problems.cvrp.models import CvrpInstance, CvrpNode, CvrpSolution


class Context:
    def __init__(self):
        self.start = time.perf_counter()
        self.groups = []

    def remaining_time(self):
        return max(0., .5 - (time.perf_counter() - self.start))

    def elapsed_ms(self):
        return int((time.perf_counter() - self.start) * 1000)

    def make_solution(self, routes):
        return CvrpSolution(tuple(map(tuple, routes)))

    def set_stop_reason(self, reason):
        self.reason = reason

    def record_objective_probe(self, name, solution, **kwargs):
        if name == "full_triples":
            self.groups.append(solution.routes_as_tuples())


def test_real_entry_returns_full_groups():
    instance = CvrpInstance(
        name="radial", capacity=9, depot=0, allowed_routes=2,
        nodes=(CvrpNode(0, 0., 0., 0),) + tuple(
            CvrpNode(i, float(x), 0., 3)
            for i, x in enumerate((9, 2, 8, 3, 7, 1), 1)
        ),
    )
    context = Context()
    result = baseline_algorithm.solve(instance, random.Random(13), .5, context)
    assert context.groups == [result.routes]
    assert sorted(i for r in result.routes for i in r) == list(range(1, 7))
    assert sorted(map(len, result.routes)) == [3, 3]
    x = [node.x for node in instance.nodes]
    distance = 0.
    for r in result.routes:
        path = (0, *r, 0)
        distance += sum(abs(x[i] - x[j]) for i, j in zip(path, path[1:]))
    # Two capacity-three groups must reach 9 and at least the fourth largest radius.
    assert distance == 2. * (9. + 3.)
"""
