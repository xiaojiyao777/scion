"""Replay or reproduce the public exercise. Negative cases only mutate temporary copies."""

import json
import os
import shutil
from pathlib import Path

import pytest
from tools.p6_loop_evidence import read, same, timeline
from tools.p6_research_loop import followup_evidence

from . import exercise
from .conditions import initial
from .evidence import PLAN, audit, check_session, condition, physical


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    fixed = os.environ.get("SCION_COUNTEREVIDENCE_RECORDS")
    if fixed:
        return Path(fixed)
    out = tmp_path_factory.mktemp("public") / "scripted"
    exercise.run(out)
    return out


def test_two_directions_and_two_outcomes(records):
    report = audit(records)
    assert same(report, read(records, "results.json"))
    assert read(records, "positions.json") == dict.fromkeys(PLAN, "completed")
    assert report["totals"]["sessions"] == report["totals"]["calibrated"] == 8
    assert report["totals"]["scripted_turns"] == 64
    assert report["totals"]["subjects"] == report["totals"]["delivered_checks"] == 20
    assert report["totals"]["extra_checks"] == 8
    for problem, low, high in (("cv", 44, 84), ("wh", 1800, 3300)):
        for pair in ("AF", "FA", "AS", "SA"):
            row = report["slots"][f"{problem}-{pair}"]
            changed = "F" in pair
            assert row["transfer"]["feasibility"] == ("fail" if changed else "pass")
            assert row["branch"] == ("contrast" if changed else "maintain")
            observed = row["observations"]
            assert list(observed) == list(pair + ("Y" if changed else ""))
            assert [observed[k]["score"] for k in observed] == [
                [0, high if k == "F" else low] for k in observed
            ]
            assert [r["received"] for r in observed.values()] == (
                [5, 6, 9] if changed else [5, 6]
            )


def test_script_reacts_to_delivery_not_position(records):
    # Present two confirmations to the "AF" script. The branch must follow the
    # received values, not the assignment, a file on disk or the expected key.
    observed = timeline(records / "cv-AS/campaign")
    steps = exercise.actions("cv", "AF")
    action = next(steps)
    for n in range(2, 8):
        action = steps.send(observed.at(n).public_delta)
    assert action["action"] == "conclude_research" and "目标相同" in action["reason"]


def test_original_script_and_metered_actions(records):
    for slot, row in PLAN.items():
        campaign = records / slot / "campaign"
        log = timeline(campaign)
        script = exercise.actions(**row)
        for t in log.turns.values():
            assert same(
                script.send(None if t.number == 1 else t.public_delta), t.response
            )
        status = read(campaign, "status.json")
        assert status["proposal_runtime"]["provider_calls"]["budget_admitted"] == len(
            log.turns
        )
        assert status["n_experiments"] == 0 and status["champion_version"] == 1
        usage = read(log.public, "session-000001-index.json")["usage"]
        observed = sum(t.response["action"] == "observe" for t in log.turns.values())
        assert usage["started_subjects"] == usage["started_checkers"] == observed
        assert usage["started_analyses"] == 0


@pytest.mark.parametrize(
    "bad", [{"complete": False}, {"offset": 1}, {"ok": False}, {"ref": "other"}]
)
def test_no_branch_on_incomplete_page(records, bad):
    observed = timeline(records / "wh-AF/campaign")
    run, page = observed.at(6).public_delta
    with pytest.raises(ValueError, match="complete checker"):
        exercise.checked_page([run, page | bad])


@pytest.mark.parametrize(
    "name",
    ["late", "no_page", "no_followup_page", "failed", "session", "role", "ready"],
)
def test_reject_mixed_or_unreceived_chain(records, name):
    log = timeline(records / "cv-AF/campaign")
    if name == "late":
        log.delivered[1, "observation-000002/checker.result"] = 7
    elif name == "no_page":
        del log.delivered[1, "observation-000001/checker.result"]
    elif name == "no_followup_page":
        del log.delivered[1, "observation-000003/checker.result"]
    elif name == "failed":
        log.at(6).ok = False
    elif name == "session":
        log.at(6).session += 1
    elif name == "role":
        log.at(5).phase = "code"
    else:
        log.at(8).response = {"action": "ready"}
    with pytest.raises(ValueError):
        physical(log, "cv", "AF", True)


@pytest.mark.parametrize("name", ["backfill", "same_turn", "repeated", "renamed"])
def test_reject_wrong_order_and_wrong_intervention(records, name):
    log = timeline(records / "cv-AF/campaign")
    prior = 6 if name == "backfill" else 3
    witness = {
        "prior": {
            "turn": prior,
            "field": "content",
            "quote": log.at(prior).response["content"],
        },
        "measurements": [4, 5],
        "update": {
            "turn": 6,
            "field": "content",
            "quote": log.at(6).response["content"],
        },
        "action": 6 if name == "same_turn" else 8,
    }
    assignment = {
        "question": log.at(3).question,
        "conditions": [condition("cv", k) for k in "AF"],
    }
    follow = condition("cv", "F" if name in ("repeated", "renamed") else "Y")
    if name == "renamed":
        follow["instance"]["name"] = "different"
    with pytest.raises(ValueError):
        followup_evidence(log, assignment, witness, follow)


@pytest.mark.parametrize(
    "name",
    ["input", "seed", "solver", "checker", "subject", "source", "page", "transfer"],
)
def test_reject_damaged_record(records, tmp_path, name):
    copy = tmp_path / "copy"
    shutil.copytree(records / "cv-AF", copy)
    job = copy / "campaign/public_research/observation-000002"
    if name in ("input", "seed", "solver"):
        path = job / "input/request.json"
        data = json.loads(path.read_bytes())
        if name == "input":
            data["instance"] = initial("cv", "S")
        elif name == "seed":
            data["seed"] += 1
        else:
            data["public_args"]["time_limit_sec"] *= 2
        path.write_text(json.dumps(data))
    elif name in ("checker", "subject"):
        path = job / "record.json"
        data = json.loads(path.read_bytes())
        data["usage"][name]["limits"]["cpu_seconds"] += 1
        path.write_text(json.dumps(data))
    elif name == "source":
        (job / "subject/policies/baseline_algorithm.py").write_text("changed")
    elif name == "page":
        (job / "checker.result").write_bytes(b"{}")
    else:
        (copy / "transfer/input/request.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        check_session(copy, "cv", "AF", {})


def test_same_physics_different_prediction_cannot_prove_revision(records, tmp_path):
    copy = tmp_path / "predicted"
    shutil.copytree(records / "wh-AF", copy)
    log = timeline(copy / "campaign")
    facts = physical(log, "wh", "AF", True)
    turn = log.at(3)
    # A second scripted example with identical physical evidence. The new
    # prior already anticipates the split and explicitly plans the second test.
    turn.response["content"] = "预计费用不同，已计划在高价单上再减一板。"
    note = log.after(turn).public_delta[0]["ref"]
    (log.public / note).write_text(turn.response["content"])
    assert physical(log, "wh", "AF", True) == facts
    assert "revision" not in facts and "R" not in facts and "E" not in facts


def test_failure_retains_full_assignment(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("stop before any execution")

    monkeypatch.setattr(exercise, "session", fail)
    root = tmp_path / "failed"
    with pytest.raises(ValueError, match="stop before"):
        exercise.run(root)
    assert read(root, "plan.json") == PLAN
    positions = read(root, "positions.json")
    assert positions.pop("cv-AF") == "session_started"
    assert positions == dict.fromkeys(list(PLAN)[1:], "not_run")
    assert (root / "failure.log").is_file()
    with pytest.raises(FileExistsError):
        exercise.run(root)
