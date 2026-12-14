"""No solver calls. Check the planned qualification and fallback boundaries."""

import pytest

import wh_case as wh


@pytest.mark.parametrize("sizes", wh.CASES)
def test_fresh_order(sizes):
    data = wh.instance(sizes)
    orders = data["orders"]
    assert sum(o["declaration_amount"] for o in orders) <= data["amount_limits"]["Finland,SEA"]
    assert len({o["pickup_name"] for o in orders}) == 3
    full, legal = wh.partitions(data)
    assert full > 1 and list(legal) == [99]
    assert sorted(o for group in legal[99] for o in group) == [o["order_id"] for o in orders]


def primary():
    return [
        dict(seed=seed, role=role, delivered=role == "draft", subject_wall=2,
             objective=[1, 6600] if role == "draft" else [2, 8400])
        for seed, role in wh.RUNS[:4]
    ]


@pytest.mark.parametrize("index", range(4))
def test_deadline(index):
    rows = primary()
    assert wh.qualifies(rows)
    rows[index]["subject_wall"] = 2.001
    assert not wh.qualifies(rows)


@pytest.mark.parametrize("index", range(4))
def test_tie_or_no_hit(index):
    rows = primary()
    rows[index].update(objective=[1, 6600], delivered=False)
    assert not wh.qualifies(rows)


def test_wrong_seed():
    rows = primary()
    rows[-1]["seed"] = 41
    with pytest.raises(ValueError, match="primary order"):
        wh.qualifies(rows)
