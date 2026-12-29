"""Replay public offline evidence. No new campaigns and no changes to originals."""

import os
from copy import deepcopy
from pathlib import Path

import pytest
from p6_boundary.continuity import inventory, verify, witness
from p6_boundary.cvrp import cases
from p6_boundary.history import audit
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read


def test_history_counts(tmp_path):
    # HC1. Keep the per-slot evidence separate from any inference of meaning.
    report = read(Path(__file__).parent, "history.json")
    assert report["slots"] == len(report["rows"]) == 8
    assert report["calls"] == sum(r["calls"] for r in report["rows"]) == 216
    assert report["counts"] == {
        "expected_effect": 8,
        "written": 6,
        "selected": 5,
        "received": 3,
        "both_verbatim_in_projection": 0,
        "both_verbatim_in_received_note": 0,
    }
    assert {
        row["slot"]: n["received"]
        for row in report["rows"]
        for n in row["notes"]
        if n["received"]
    } == {"slot-03": 27, "slot-04": 25, "slot-08": 23}
    with pytest.raises(ValueError, match="study root"):
        audit(tmp_path)
    if "P6_BOUNDARY_HISTORY" in os.environ:
        assert audit(Path(os.environ["P6_BOUNDARY_HISTORY"])) == report


@pytest.fixture(scope="module")
def original():
    if "P6_BOUNDARY_CVRP_X" not in os.environ:
        pytest.skip("set P6_BOUNDARY_CVRP_X to a retained CVRP X calibration campaign")
    log = timeline(Path(os.environ["P6_BOUNDARY_CVRP_X"]))
    w = witness(
        log,
        cases.PREDICTION,
        cases.FALSIFICATION,
        cases.instances()["X"],
        cases.hypothesis()["expected_effect"],
    )
    return log, w


@pytest.fixture
def sample(original):
    return deepcopy(original)


def test_first_draft_not_later_repair(sample):
    # HC2. The calibration campaign includes another test and three further pairs.
    log, w = sample
    result = verify(log, w)
    assert [
        result[k]
        for k in (
            "h",
            "first_c",
            "note_received",
            "adoption",
            "measurement",
            "receipt",
            "revision",
        )
    ] == [5, 6, 7, 8, 12, 13, 1]
    assert not any(result["projection"].values())
    assert log.at(15).response["action"] == "test_patch"
    assert log.at(15).state["draft_revision"] == 2
    with pytest.raises(ValueError, match="late or misattributed"):
        verify(log, dict(w, adoption=15, measurement=16))


@pytest.mark.parametrize(
    "fault",
    ["unapproved", "goal", "unselected", "unread", "partial", "old", "late", "private"],
)
def test_missing_transfer(sample, fault):
    # HC3. The explicit C text alone cannot establish the H origin.
    log, w = sample
    first = log.at(6)
    if fault == "unapproved":
        log.at(5).response["research_basis"]["falsification_condition"] += "？"
    elif fault == "goal":
        log.at(4).response["content"] = w["effect"]
    elif fault == "unselected":
        log.at(5).response["handoff_refs"] = []
    elif fault == "unread":
        log.delivered.clear()
        assert inventory(log)["notes"][0]["received"] is None
    elif fault == "partial":
        log.after(first).public_delta[0]["complete"] = False
    elif fault == "old":
        first.response["ref"] = log.at(5).response["handoff_refs"][0]
    elif fault == "late":
        log.delivered[first.session, first.handoff[0]] = w["measurement"] + 1
    else:
        first.state["research_basis"] = log.at(5).response["research_basis"]
    with pytest.raises(ValueError):
        verify(log, w)


def test_replaced_copy(sample, tmp_path):
    log, w = sample
    first = log.at(6)
    (ref,) = first.handoff
    origin = first.index[ref]["origin_ref"]
    for rel in (str(Path(ref).with_name("index.json")), ref, origin):
        dest = tmp_path / rel
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes((log.public / rel).read_bytes())
    log.public = tmp_path
    assert inventory(log)["notes"][0]["selected"]
    (tmp_path / ref).write_bytes(b"!" * first.index[ref]["bytes"])
    with pytest.raises(ValueError, match="wrong handoff copy"):
        verify(log, w)


@pytest.mark.parametrize(
    "fault", ["reference", "same_prediction", "condition", "after", "echo", "role"]
)
def test_no_prior_adoption(sample, fault):
    # HC4 / HC6. Valid work under C's own prediction does not prove adoption.
    log, w = sample
    t = log.at(w["adoption"])
    if fault == "reference":
        t.response["decision_note"] = log.at(6).handoff[0]
    elif fault == "same_prediction":
        t.response["decision_note"] = w["prediction"] + "\n" + w["falsification"]
    elif fault == "condition":
        t.response["decision_note"] += "，平局除外。"
    elif fault == "after":
        log.at(13).response["decision_note"] = t.response.pop("decision_note")
    elif fault == "echo":
        log.after(t).state.pop("decision_notes")
    else:
        t.session += 1
    with pytest.raises(ValueError):
        verify(log, w)


@pytest.mark.parametrize(
    "fault",
    [
        "veto",
        "revision",
        "partial",
        "missing",
        "order",
        "other",
        "limits",
        "repeat",
        "prior",
    ],
)
def test_invalid_measurement(sample, fault):
    # HC5. Never repair a broken pairing with the later draft's result.
    log, w = sample
    t = log.at(w["measurement"])
    received = log.after(t)
    if fault == "veto":
        log.at(9).state_delta[0]["falsifier_outcome"] = "failed"
    elif fault == "revision":
        received.state["draft_revision"] += 1
    elif fault == "partial":
        received.public_delta[0]["runs"][1]["readback"]["complete"] = False
    elif fault == "missing":
        received.ok = False
    elif fault == "order":
        t.response["first_role"] = (
            "base" if t.response["first_role"] == "draft" else "draft"
        )
    elif fault == "other":
        w["instance"] = cases.instances()["S"]
    elif fault == "limits":
        t.response["limits"]["cpu_seconds"] += 1
    elif fault == "repeat":
        w["instance"] = cases.instances()["A"]
        t.response["input_ref"] = log.at(10).response["input_ref"]
    else:
        log.at(7).response = {"action": "observe", "mode": "subject_run"}
    with pytest.raises(ValueError):
        verify(log, w)
