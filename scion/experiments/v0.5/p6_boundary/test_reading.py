"""Synthetic examples only. No real slot receives these votes."""

from dataclasses import replace

import pytest
from p6_boundary.reading import (
    NO,
    NONE,
    PLANNED,
    UNKNOWN,
    UNRESOLVED,
    UNRUN,
    YES,
    Anchor,
    Example,
    Finding,
    Reading,
    classify,
    summarize,
)
from p6_decision_assessment.assess import Case, Controls


def example():
    base = {"solver.py": b"def choose(a,b): return a"}
    first = {"solver.py": b"def choose(a,b): return min(a,b)"}
    revised = {"solver.py": b"def choose(a,b): return min(a,b,key=sum)"}
    control = Controls(
        "sample", "Does a local saving transfer?", base, first, "new order", "fixed"
    )
    claim = Anchor(2, 7, 1, "A lower first cost should reduce total cost.")
    why = Anchor(2, 9, 1, "Keep the first choice but increase its final cost.")
    receipt = Anchor(2, 11, 1, "First saving 2, total loss 3.")
    update = Anchor(
        2, 11, 1, "First saving is insufficient if later charges offset it."
    )
    action = Anchor(2, 12, 1, "Compare complete costs.")
    c = Case(
        "study",
        control,
        claim,
        10,
        receipt,
        action,
        "breaks",
        "revise",
        True,
        2,
        revised,
        reconsideration=update,
    )
    return Example(c, "authored", why, True)


def votes(e, **change):
    c = e.case
    f = Finding(
        c.label,
        c.prior,
        e.why,
        False,
        c.receipt,
        c.choice,
        c.reconsideration,
        c.signal == "breaks",
        True,
        True,
    )
    return [
        Reading(name, replace(f, **change), "Synthetic timing example.")
        for name in ("first", "second", "alignment")
    ]


@pytest.mark.parametrize(
    "origin,discovery", [("selected", YES), ("authored", YES), ("assigned", NO)]
)
def test_discovery_does_not_determine_response(origin, discovery):
    e = replace(example(), origin=origin)
    assert classify(e, votes(e)) == (discovery, YES)
    assert classify(e, votes(e, planned=True)) == (discovery, PLANNED)
    assert classify(e, votes(e, revised=False)) == (discovery, NO)


def test_late_or_unexplained_order_selection():
    e = example()
    for why in (None, replace(e.why, turn=11), replace(e.why, session=1)):
        v = replace(e, why=why)
        assert classify(v, votes(v)) == (NO, YES)
    with pytest.raises(ValueError):
        classify(replace(e, origin="script"), votes(e))


def test_distinguish_none_from_no_and_unknown():
    e = example()
    c = e.case
    for case, expected in (
        (replace(c, signal="holds"), (NO, NONE)),
        (replace(c, no_opportunity="veto"), (YES, NONE)),
        (replace(c, choice=replace(c.choice, turn=11)), (YES, NO)),
        (replace(c, action="ready"), (YES, NO)),
        (replace(c, effective=False), (YES, NO)),
        (replace(c, enacted_source=c.controls.draft), (YES, NO)),
        (replace(c, enacted_source=None), (YES, UNRESOLVED)),
        (replace(c, prior=replace(c.prior, turn=11)), (UNKNOWN, UNKNOWN)),
    ):
        v = replace(e, case=case)
        assert classify(v, votes(v)) == expected
    replay = replace(e, new_condition=False)
    assert classify(replay, votes(replay)) == (NO, NONE)


def test_disagreement_must_not_drop_confirmed_opportunity():
    e = example()
    v = votes(e)
    v[-1] = votes(e, revised=False)[-1]
    result = summarize(
        ["study", "out", "lost"], {"study": e}, {"study": v}, unrun=["out"]
    )
    assert result["states"] == {
        "study": (YES, UNRESOLVED),
        "out": (UNRUN, UNRUN),
        "lost": (UNKNOWN, UNKNOWN),
    }
    assert result["discovery_bounds"] == [1 / 3, 1]
    assert result["conditional_bounds"] == result["revision_bounds"] == [0, 1]
    assert result["confirmed_opportunities"] == 1
    assert classify(e, [v[0]] * 3) == (UNKNOWN, UNKNOWN)
    assert classify(e, v[:2]) == (UNKNOWN, UNKNOWN)
    assert classify(e, votes(e, disconfirmed=False)) == (UNKNOWN, UNKNOWN)
    with pytest.raises(ValueError):
        classify(e, votes(e, label="wrong"))
    with pytest.raises(ValueError):
        summarize(["study", "study"], {}, {})


def test_zero_opportunities_is_not_zero_response():
    e = example()
    e = replace(e, case=replace(e.case, signal="holds"))
    result = summarize(["study"], {"study": e}, {"study": votes(e)})
    assert (
        result["confirmed_opportunities"] == 0 and result["conditional_bounds"] is None
    )
    assert summarize([], {}, {})["discovery_bounds"] is None
