"""Bounded end-of-search probe copied into a temporary CVRP policy tree only."""

import json
from functools import cache
from itertools import combinations, islice


class _OutOfTime(Exception):
    pass


def _optimize_pair(instance, customers, incumbent, check_time):
    """Find a strictly shorter split of the two routes, retaining only whole tours."""
    count = len(customers)
    demands = [instance.demand(i) for i in customers]
    total = sum(demands)
    depot = instance.depot
    out = [instance.distance(depot, i) for i in customers]
    back = [instance.distance(i, depot) for i in customers]
    edges = [[instance.distance(i, j) for j in customers] for i in customers]

    @cache
    def path(mask, last):
        # Each state represents a path from the depot visiting mask, ending at last.
        check_time()
        prev = mask ^ (1 << last)
        if not prev:
            return out[last], (customers[last],)
        choices = []
        for j in range(count):
            if prev & (1 << j):
                cost, prefix = path(prev, j)
                choices.append((cost + edges[j][last], prefix))
        cost, prefix = min(choices)
        return cost, prefix + (customers[last],)

    def tour(mask):
        choices = []
        for i in range(count):
            if mask & (1 << i):
                cost, route = path(mask, i)
                choices.append((cost + back[i], route))
        return min(choices)

    result = None
    full = (1 << count) - 1
    try:
        # Keep the first customer on the left to avoid symmetric pairs of partitions.
        for mask in range(1, full, 2):
            check_time()
            load = sum(d for i, d in enumerate(demands) if mask & (1 << i))
            if max(load, total - load) > instance.capacity:
                continue
            a, left = tour(mask)
            b, right = tour(full ^ mask)
            if a + b < incumbent:
                result = left, right
                incumbent = a + b
        return result
    finally:
        path.cache_clear()


def finish(best, context, exit_reserve):
    """Spend only the time set aside, with a small guard for atomic adoption."""
    cutoff = max(exit_reserve, context.remaining_time() - 0.040) + 0.001

    def check_time():
        if context.remaining_time() <= cutoff:
            raise _OutOfTime

    before = best.total_cost
    context.record_objective_probe(
        "pair_before", best, metadata={"routes": json.dumps(best.routes_as_tuples())}
    )
    attempted = completed = 0
    stop = "exhausted"
    try:
        for i, j in islice(combinations(range(len(best.routes)), 2), 3):
            check_time()
            a, b = best.routes[i], best.routes[j]
            if len(a) + len(b) > 12:
                continue
            attempted += 1
            pair = _optimize_pair(
                best.instance, a.customers + b.customers, a.cost + b.cost, check_time
            )
            completed += 1
            if pair:
                trial = best.copy()
                trial.routes[i].customers, trial.routes[j].customers = map(list, pair)
                trial.rebuild_index()
                if trial.is_feasible() and trial.total_cost < before:
                    check_time()
                    best = trial
                    stop = "improved"
                    context.record_best_update(
                        best.routes_as_tuples(),
                        phase="pair",
                        delta_from_previous_best=before - best.total_cost,
                    )
                    break
    except _OutOfTime:
        stop = "deadline"
    context.record_objective_probe(
        "pair_after", best, metadata={"attempted": attempted, "completed": completed, "stop": stop}
    )
    return best
