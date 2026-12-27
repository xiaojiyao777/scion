"""Offline examples only. Do not dispatch, expose formal outcomes or modify the study."""

from types import SimpleNamespace

import pytest
from drafts import revisions
from links import projected_edit
from reconcile import KEYS, compare_receipts, counts, first, joint


def test_counterexamples():
    assert joint("Y", "Y", []) == "?"
    assert joint("Y", "N", [5]) == "?"
    assert joint("N", "N", []) == "N"
    assert joint("Y", "Y", [7]) == "Y"
    assert joint("-", "-", None) == "-"
    assert counts([dict.fromkeys(KEYS, k) for k in "Y-?N"])["I"] == {
        "support": 1,
        "upper": 2,
        "unresolved": 1,
        "n": 3,
    }


def test_delivery_recovery_is_separate():
    rows = [
        {"turn": 1, "positions": [1], "main": False, "receipt": 2},
        {"turn": 3, "positions": [1], "main": True},
        {"turn": 5, "positions": [1], "main": True, "receipt": 6},
    ]
    assert first(rows, 2) == [[3, None, 5, 6], [None] * 4]


def test_budget_mismatch_and_other_orders():
    base = {
        "turn": 1,
        "session": 1,
        "role": "current",
        "receipt": 2,
        "positions": [1],
        "settings": {"time": 2},
        "seed": 29,
        "limits": {"cpu": 5},
    }
    draft = {**base, "turn": 5, "session": 2, "role": "draft", "receipt": 6}
    assert compare_receipts([base, draft])[0]["comparable_reservations"]
    assert not compare_receipts([base, {**draft, "limits": {"cpu": 8}}])[0][
        "comparable_reservations"
    ]
    assert not compare_receipts([base, {**draft, "positions": [2]}])
    assert not compare_receipts([base, {**draft, "session": 4}])
    assert not compare_receipts([base, {**draft, "receipt": None}])


def test_only_empty_default_allowed():
    named = {"registry.yaml": b"operators: [{name: x}]"}
    assert projected_edit(
        {"registry.yaml": b"operators: [{name: x, category: ''}]"}, named, "warehouse"
    )
    with pytest.raises(ValueError):
        projected_edit({"registry.yaml": b"operators: [{name: z}]"}, named, "warehouse")
    with pytest.raises(ValueError):
        projected_edit({**named, "new": b"file"}, named, "warehouse")


def test_failed_initial_revision_preserves_no_draft():
    turn = SimpleNamespace(
        number=1,
        response={"action": "revise"},
        phase="code",
        session=1,
        state={"draft_revision": 0},
    )
    failed = SimpleNamespace(
        number=2, session=1, state={"draft_revision": 0}, state_delta=[{"ok": False}]
    )
    log = SimpleNamespace(turns={1: turn}, after=lambda _: failed)
    assert not revisions(log)[0]["accepted"]
    failed.state["latest_draft_patch"] = {"changed": True}
    with pytest.raises(ValueError):
        revisions(log)
