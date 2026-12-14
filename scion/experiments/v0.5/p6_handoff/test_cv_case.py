"""Static and synthetic screening checks. No new solver executions."""

import pytest

from cv_case import (
    ORDERS, PRIMARY, SEQUENCE, SPEC, TAIL, classify, instance, programs, request, route_cost,
    selection,
)


def test_generation():
    inputs = [instance(n) for n in ORDERS]
    assert len(inputs) == 4 == len({repr(v["nodes"]) for v in inputs})
    for order in inputs:
        assert order["name"] == SPEC["name"] and order["allowed_routes"] == 4
        assert sum(n["demand"] for n in order["nodes"]) == 4 * order["capacity"] == 80
        assert len({(n["x"], n["y"]) for n in order["nodes"]}) == 19
    assert request("R") == dict(request("T"), source_role="base")
    assert SPEC["seed"] == 29 and SPEC["public_args"] == {"time_limit_sec": 0.25}


def test_scope():
    base, draft = programs("R"), programs("T")
    assert set(draft) - set(base) == {TAIL}
    assert [p for p in base if base[p] != draft[p]] == [PRIMARY]
    assert b"json" not in draft[TAIL] and b"pairs[:6]" in draft[TAIL]


def test_cost():
    order = dict(allowed_routes=2, depot=0, capacity=4,
                 nodes=[dict(id=i, x=i, y=i, demand=4) for i in range(3)])
    assert route_cost(order, [[1], [2]]) == 8
    for bad in ([[1], [1]], [[1], []], [[1, 2]], [[1, 2], [2]]):
        with pytest.raises(ValueError):
            route_cost(order, bad)
    order["capacity"] = 3
    with pytest.raises(ValueError, match="load"):
        route_cost(order, [[1], [2]])


def rows(net=(1, 0, 1), local=(1, 0, 1)):
    return [
        dict(arm=arm, distance=100 + (net[i // 2] if arm == "R" else 0),
             tail=None if arm == "R" else dict(before=100 + local[i // 2], completed=6,
                                              phase_ms=25, reserve_hit=False),
             solve_ms=145, subject_s=.5, checker_s=.1, action_s=.7)
        for i, arm in enumerate(SEQUENCE)
    ]


@pytest.mark.parametrize("net,local,status", [
    ((2, 0, 1), (1, 0, 1), "gain"), ((2, -1, 1), (2, 0, 1), "inconclusive"),
    ((2, 0, 3), (2, 0, 0), "inconclusive"), ((-1, -1, 0), (1, 0, 0), "loss"),
    ((0, 0, 0), (0, 0, 0), "flat_all_six"),
])
def test_classification(net, local, status):
    assert classify(rows(net, local))["status"] == status


def test_limits_and_order():
    for key, value in (("completed", 0), ("phase_ms", 30.1), ("reserve_hit", True)):
        batch = rows()
        batch[1]["tail"][key] = value
        assert classify(batch)["status"] == "ineligible"
    batch = rows()
    batch[0]["solve_ms"] = 250
    assert classify(batch)["status"] == "ineligible"
    with pytest.raises(ValueError):
        classify(batch[1:])


def test_first_signal():
    cases = [dict(number=n, status="flat_all_six") for n in ORDERS]
    assert selection(cases[:3]) is None and selection(cases) == ORDERS[0]
    cases[1]["status"] = "loss"
    cases[2]["status"] = "gain"
    assert selection(cases[:2]) == selection(cases) == ORDERS[1]
