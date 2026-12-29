"""Tamper only with decoded copies of a retained scripted CVRP X campaign."""

import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from p6_boundary import audit
from p6_boundary.cvrp import cases


@pytest.fixture(scope="module")
def original():
    path = os.environ.get("P6_BOUNDARY_CVRP_X")
    if not path:
        pytest.skip("set P6_BOUNDARY_CVRP_X to a retained CVRP X calibration campaign")
    log = audit.timeline(Path(path))
    (row,) = [
        r
        for r in audit.table()
        if r["problem"] == "cvrp"
        and r["followup"] == "X"
        and r["first"] == log.at(12).response["first_role"]
    ]
    report = audit.inspect(log.root.parent, row).report
    decoded = audit.packets.extract(log.root)
    events = {e["n"]: e for e in decoded[1]["sessions"][0]["events"]}
    index = decoded[2][0]["events"]
    anchor = audit.measure(log, 3)
    pair = {m.role: m for m in audit.packets.paired(log, log.at(12))}
    return SimpleNamespace(
        log=log,
        row=row,
        report=report,
        decoded=decoded,
        events=events,
        index=index,
        anchor=anchor,
        pair=pair,
    )


@pytest.fixture
def replay(original, monkeypatch):
    # Keep the recorded contexts and files intact. Vary one decoded fact at
    # a time while retaining the independent evidence from all other stages.
    snap = deepcopy(original)
    monkeypatch.setattr(audit, "timeline", lambda root: snap.log)
    monkeypatch.setattr(audit.packets, "extract", lambda root: snap.decoded)
    return snap


def test_intact_cvrp_reversal(original):
    assert [
        (p["order"], p["revision"], p["direction"]) for p in original.report["pairs"]
    ] == [
        ("A", 1, "supports"),
        ("X", 1, "contradicts"),
        ("X", 2, "recovered"),
        ("S", 2, "supports"),
        ("A", 2, "supports"),
    ]
    assert original.report["response"] == {
        "explanation": 13,
        "change": 14,
        "retest": 15,
        "ready": 20,
    }


@pytest.mark.parametrize(
    "turn,change",
    [
        (12, {"choice": False}),
        (13, {"can_submit": False}),
        (16, {"passed_by": 8}),
        (17, {"veto": True}),
    ],
)
def test_inspect_requires_live_qualification(replay, turn, change):
    replay.events[turn].update(change)
    with pytest.raises(ValueError, match="no eligible draft"):
        audit.inspect(replay.log.root.parent, replay.row)


def test_inspect_requires_both_recovery_pages(replay):
    # A complete first receipt and successful terminal are insufficient if
    # the independent remeasurement of the edited draft was not delivered.
    runs = replay.log.at(17).public_delta[0]["runs"]
    (draft,) = [r for r in runs if r["source_condition"]["role"] == "draft"]
    draft["readback"]["text"] = ""
    with pytest.raises(ValueError, match="missing full checker feedback"):
        audit.inspect(replay.log.root.parent, replay.row)


def test_inspect_rejects_recovery_with_stale_executed_source(replay, monkeypatch):
    paired = audit.packets.paired

    def stale(log, turn):
        for sample in paired(log, turn):
            if turn.number == 16 and sample.role == "draft":
                sample = replace(sample, subject=replay.pair["draft"].subject)
            yield sample

    monkeypatch.setattr(audit.packets, "paired", stale)
    with pytest.raises(ValueError, match="unverified draft projection"):
        audit.inspect(replay.log.root.parent, replay.row)


@pytest.mark.parametrize(
    "change",
    [
        {"receipt": None},
        {"receipt": 14},
        {"runner": {}},
        {"checker": {}},
        {"budgets": {}},
    ],
)
def test_check_requires_same_execution_and_next_receipt(original, change):
    sample = replace(original.pair["draft"], **change)
    with pytest.raises(ValueError, match="execution conditions or receipt"):
        audit._check(original.log, cases, "X", sample, original.anchor)


@pytest.mark.parametrize(
    "change",
    [
        {"source_config": {"other": True}},
        {"seed": cases.SEED + 1},
        {"public_args": {"time_limit_sec": 0.5}},
    ],
)
def test_check_rejects_drift_from_frozen_settings(original, change):
    draft = original.pair["draft"]
    sample = replace(draft, condition=draft.condition | change)
    with pytest.raises(ValueError, match="execution conditions or receipt"):
        audit._check(original.log, cases, "X", sample, original.anchor)


def test_check_does_not_credit_a_swapped_objective(original):
    sample = replace(original.pair["draft"], objective=original.pair["base"].objective)
    with pytest.raises(ValueError, match="reported value differs"):
        audit._check(original.log, cases, "X", sample, original.anchor)


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("prior_note", "missing explanation"),
        ("comment_only", "no later substantive change"),
        ("no_retest", "no later substantive change"),
        ("stale_export", "no later substantive change"),
        ("unverified_export", "unverified export"),
    ],
)
def test_response_requires_explanation_then_real_repair_and_export(
    replay, fault, reason
):
    log = replay.log
    if fault == "prior_note":
        log.at(14).public_delta[0]["ref"] = log.at(6).handoff[0]
    elif fault == "comment_only":
        patch = deepcopy(log.at(14).state["latest_draft_patch"])
        patch["new_string"] += "        # Keep the original policy.\n"
        log.at(15).state["latest_draft_patch"] = patch
    elif fault == "no_retest":
        log.at(15).response["action"] = "ready"
    elif fault == "stale_export":
        replay.events[20]["draft"] = 1
    else:
        replay.index["20"]["export"]["verified"] = False
    with pytest.raises(ValueError, match=reason):
        audit._response(
            log, cases, replay.report["handoff"], True, replay.events, replay.index
        )
