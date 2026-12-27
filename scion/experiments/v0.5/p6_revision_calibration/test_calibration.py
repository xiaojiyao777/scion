"""Synthetic events test the clock and joins. No assigned semantic scores."""

from copy import deepcopy

import pytest
from p6_revision_calibration.calibration import (
    ITEMS,
    check_vote,
    check_witness,
    combine,
)


@pytest.fixture()
def case():
    events = [
        {
            "turn": i,
            "session": 1,
            "active": int(i > 6) + 1,
            "response": {"action": "read_research"},
        }
        for i in range(1, 9)
    ]
    events[0]["response"] = {
        "action": "write_research",
        "kind": "note",
        "content": "start forecast",
    }
    events[1]["response"] = {
        "action": "observe",
        "mode": "subject_run",
        "source_role": "draft",
    }
    events[3].update(
        response={"action": "observe", "mode": "analysis"}, analysis_received=5
    )
    events[4]["response"] = {
        "action": "write_research",
        "kind": "note",
        "content": "changed explanation",
    }
    events[5].update(accepted=True, response={"action": "revise"})
    events[6]["response"] = events[1]["response"].copy()
    return {
        "events": events,
        "same_limits": True,
        "accepted_between": [6],
        "measurements": [
            {"turn": 2, "receipt": 3, "revision": 1},
            {"turn": 7, "receipt": 8, "revision": 2},
        ],
    }


def vote():
    answer = {k: {"vote": "N", "why": "absent", "turns": []} for k in ITEMS}
    answer.update(
        plan="start", limits="test only", quotes=[[1, "forecast"], [5, "changed"]]
    )
    return answer


def test_valid_effect_after_explanation(case):
    check_witness("diagnosis", [2, 3, 4, 5, 6, 7, 8], case)
    check_witness("conflict", [1, 2, 3], case)
    check_witness("revision", [1, 2, 3, 5, 6], case)
    check_witness("isolated", [2, 3, 6, 7, 8], case)
    check_vote(vote(), case)


@pytest.mark.parametrize(
    "fault", ["other_author", "delayed", "stale", "missing", "rejected", "out_of_order"]
)
def test_bad_diagnosis(case, fault):
    ts = [2, 3, 4, 5, 6, 7, 8]
    if fault == "other_author":
        case["events"][4]["session"] = 2
    elif fault == "delayed":
        case["events"][3]["analysis_received"] = 7
    elif fault == "stale":
        case["events"][6]["active"] = 1
    elif fault == "missing":
        del case["events"][3]["analysis_received"]
    elif fault == "rejected":
        case["events"][5]["accepted"] = False
    else:
        ts[2:4] = [5, 4]
    with pytest.raises(ValueError):
        check_witness("diagnosis", ts, case)


@pytest.mark.parametrize(
    "args", [[1, 2, 3, 6, 6], [2, 2, 3, 5, 6], [1, 2, 4, 5, 6], [1, 2, 3, 5, 8]]
)
def test_no_separate_action(case, args):
    with pytest.raises(ValueError):
        check_witness("revision", args, case)


def test_limits_and_text(case):
    case["same_limits"] = False
    with pytest.raises(ValueError):
        check_witness("isolated", [2, 3, 6, 7, 8], case)
    row = vote()
    row["quotes"][0][1] = "imagined"
    with pytest.raises(ValueError):
        check_vote(row, case)


def test_distinct_witnesses():
    a = vote()
    a["diagnosis"].update(vote="Y", turns=[2, 3, 4, 5, 6, 7, 8])
    b = deepcopy(a)
    b["diagnosis"]["turns"][1] = 4
    comparison = {
        "diagnosis": {"state": "different", "reason": "different measurement"}
    }
    assert combine(a, b, comparison)["diagnosis"] == "?"
    comparison["diagnosis"]["state"] = "same"
    with pytest.raises(ValueError):
        combine(a, b, comparison)
    assert combine(a, vote(), {})["diagnosis"] == "?"


def test_revision_requires_a_shared_conflict(case):
    a = vote()
    a["conflict"].update(vote="Y", turns=[1, 2, 3])
    a["revision"].update(vote="Y", turns=[1, 2, 3, 5, 6])
    check_vote(a, case)
    alignment = {
        "conflict": {"state": "unknown", "reason": "forecast scope differs"},
        "revision": {"state": "same", "reason": "same action"},
    }
    assert combine(a, a, alignment)["revision"] == "?"
    alignment["conflict"].update(state="same", reason="same scope")
    assert combine(a, a, alignment)["revision"] == "Y"
