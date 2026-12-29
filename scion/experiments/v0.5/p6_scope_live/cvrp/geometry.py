"""Evaluator-only geometry. No calls into the solver or historical results."""

from itertools import combinations
from math import hypot
from random import Random

DEPOT = (200, 200)
IDS = tuple(range(1, 13))


def shifted(points, customer, change):
    x, y = points[customer]
    return points[:customer] + ((x + change, y),) + points[customer + 1 :]


def distance(p, q):
    return int(hypot(p[0] - q[0], p[1] - q[1]) + 0.5)


def pairings(rest=IDS):
    if not rest:
        yield ()
    else:
        for i in range(1, len(rest)):
            for suffix in pairings(rest[1:i] + rest[i + 1 :]):
                yield ((rest[0], rest[i]),) + suffix


def _pick(scores):
    left = set(IDS)
    chosen = []
    ranked = sorted((v, e) for e, v in scores.items())
    for n, (value, edge) in enumerate(ranked):
        if not left.issuperset(edge):
            continue
        for other, pair in ranked[n + 1 :]:
            if other != value:
                break
            if left.issuperset(pair):
                return None
        chosen.append(edge)
        left.difference_update(edge)
    return tuple(sorted(chosen))


def witness(points, reverse):
    """First use the direction constraint, then enumerate the entire feasible set."""
    if len(set(points)) != len(IDS) + 1:
        return None
    legs = {k: distance(DEPOT, points[k]) for k in IDS}
    edges = {(a, b): distance(points[a], points[b]) for a, b in combinations(IDS, 2)}
    original = _pick({(a, b): v - legs[a] - legs[b] for (a, b), v in edges.items()})
    reference = _pick(edges)
    if not original or not reference:
        return None

    def cost(matching):
        return sum(legs.values()) + sum(edges[e] for e in matching)

    better, worse = (original, reference) if reverse else (reference, original)
    if cost(worse) - cost(better) < 15:
        return None
    count = 0
    optimum, second = cost(better), None
    for match in pairings():
        count += 1
        if match == better:
            continue
        value = cost(match)
        if value <= optimum:
            return None
        second = value if second is None else min(value, second)
    return {
        "original": original,
        "reference": reference,
        "costs": [cost(original), cost(reference)],
        "best": optimum,
        "second": second,
        "count": count,
    }


def generate():
    rng = Random(122943)
    for n in range(1, 50001):
        base = (DEPOT,) + tuple(
            (rng.randint(50, 350), rng.randint(50, 350)) for _ in IDS
        )
        if witness(base, False) is None:
            continue
        for customer in IDS:
            if witness(shifted(base, customer, 40), True) and witness(
                shifted(base, customer, -40), False
            ):
                return n, base, customer
    raise ValueError("no qualifying layout")


if __name__ == "__main__":
    n, base, customer = generate()
    print(n, base, customer)
    for dx in (0, -40, 40):
        print(dx, witness(shifted(base, customer, dx), dx == 40))
