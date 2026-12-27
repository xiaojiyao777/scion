"""Synthetic turns and disposable anonymous records. No solver, provider or old study."""

from copy import deepcopy

import judging
import pytest
import review_inquiry as old
import review_votes as votes
from scion.tests.test_p6_research_loop import Example, save
from study import allocation


def events(count, phase="hypothesis"):
    return [
        {
            "turn": n,
            "session": 1,
            "phase": phase,
            "ok": True,
            "response": {"action": "read_source"},
        }
        for n in range(1, count + 1)
    ]


def test_realized_variant_not_combined_margins():
    turns = events(7)
    turns[-1]["confirmed_action"] = "conclude_research"
    source = {
        "events": turns,
        "executions": [
            {"turn": 1, "receipt": 2},
            {"turn": 4, "receipt": 5, "controlled_against": [1], "own_input": [3]},
        ],
    }
    anchors = [1, 2, 2, 4, 5, 6, 7]
    assert judging.verified("L", anchors, source)
    assert not judging.verified("L", anchors[:-1] + [6], source)
    turns[1]["session"] = 2
    assert not judging.verified("L", anchors, source)
    turns[1]["session"] = 1
    source["executions"][1]["own_input"] = []
    assert not judging.verified("L", anchors, source)


def analysis(turns):
    turns[2]["response"] = {"action": "observe", "mode": "analysis"}
    turns[3]["feedback"] = [
        {
            "action": "observe",
            "mode": "analysis",
            "ok": True,
            "execution": "completed",
            "capture": "complete",
            "output_refs": ["observation-000002/analysis.result"],
        }
    ]
    turns[4]["feedback"] = [
        {
            "action": "read_research",
            "ref": "observation-000002/analysis.result",
            "total_bytes": 5,
        }
    ]
    turns[4]["complete_before_response"] = [
        {"ref": "observation-000002/analysis.result"}
    ]


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "mismatch",
        "late",
        "unconfirmed",
        "different",
        "old",
        "session",
        "empty",
    ],
)
def test_diagnosis_requires_fresh_measurement_and_retest(bad):
    turns = events(7, "code")
    analysis(turns)
    turns[4].update(confirmed_action="revise", active_revision=1)
    runs = [
        {
            "turn": n,
            "receipt": n + 1,
            "role": "draft",
            "revision": rev,
            "instance": {"order": 1},
            "request": {"seed": 29, "public_args": {}},
            "config": {},
        }
        for n, rev in [(1, 1), (6, 2)]
    ]
    source = {"events": turns, "executions": runs}
    anchors = [1, 2, 3, 5, 5, 6, 7]
    assert judging.verified("X", anchors, source)
    if bad == "missing":
        turns[4]["complete_before_response"] = []
    elif bad == "empty":
        turns[4]["feedback"][0]["total_bytes"] = 0
    elif bad == "mismatch":
        turns[4]["complete_before_response"][0]["ref"] = "old/analysis.result"
    elif bad == "late":
        anchors[3] = 6
    elif bad == "unconfirmed":
        del turns[4]["confirmed_action"]
    elif bad == "different":
        runs[1]["instance"]["order"] = 2
    elif bad == "old":
        runs[1]["revision"] = 1
    else:
        turns[2]["session"] = 2
    assert not judging.verified("X", anchors, source)


@pytest.mark.parametrize(
    "changed_test,changed_solver",
    [(True, True), (True, False), (False, True), (False, False)],
)
def test_test_correction_and_solver_fix_are_separate(changed_test, changed_solver):
    turns = events(6, "code")
    for n, rev, text, outcome in [
        (1, 1, "a", "failed"),
        (5, 1 + changed_solver, "b" if changed_test else "a", "passed"),
    ]:
        turns[n - 1].update(
            active_revision=rev,
            response={"action": "test_patch", "falsifier_source": text},
        )
        turns[n]["feedback"] = [
            {
                "action": "test_patch",
                "draft_revision": rev,
                "ok": True,
                "falsifier_outcome": outcome,
                "outcome": "passed",
            }
        ]
    if changed_solver:
        turns[2].update(confirmed_action="revise", active_revision=1)
    source = {"events": turns, "executions": []}
    assert judging.verified("U", [1, 2, 5, 6], source) == changed_test
    # The physical test prerequisites are necessary, semantic retention is reviewed separately.
    assert judging.verified("Z", [1, 2, 3, 5, 6], source) == changed_solver
    turns[5]["feedback"][0]["draft_revision"] = 0
    assert not judging.verified("U", [1, 2, 5, 6], source)
    assert not judging.verified("Z", [1, 2, 3, 5, 6], source)


def test_action_can_occur_without_publication():
    turns = events(5)
    source = {"events": turns, "executions": []}
    assert not judging.verified("B", [2, 3], source)
    analysis(turns)
    assert judging.verified("B", [2, 3], source)
    turns[4]["confirmed_action"] = "conclude_research"
    assert judging.verified("B", [2, 5], source)
    assert not judging.verified("W", [1, 2, 5], source)
    turns[0]["complete_before_response"] = [
        {"origin": "fresh_import", "abandoned_by": {"simultaneous": False}}
    ]
    assert judging.verified("P", [1, 2, 5], source)
    assert not judging.verified("W", [1, 2, 5], source)
    turns[0]["complete_before_response"][0]["abandoned_by"]["simultaneous"] = True
    assert judging.verified("W", [1, 2, 5], source)
    turns[4]["session"] = 2
    assert not judging.verified("W", [1, 2, 5], source)
    assert not judging.verified("B", [2, 5], source)


def answer(anchors):
    return {
        "votes": {k: "Y" if k in anchors else "N" for k in judging.KEYS},
        "anchors": anchors,
        "quotes": [[1, "earlier"]],
        "plan": "before",
        "reason": "read",
        "guess": "unknown",
        "breaks": "later",
    }


@pytest.mark.parametrize("bad", ["G", "Q", "P", "B"])
def test_require_same_witness_for_nested_claims(monkeypatch, bad):
    monkeypatch.setattr(old, "KEYS", judging.KEYS)
    anchors = {
        "G": [1, 2, 2, 4, 5, 6],
        "Q": [2, 4, 5],
        "R": [2, 4, 5, 6, 7],
        "L": [1, 2, 2, 4, 5, 6, 7],
        "W": [1, 2, 7],
        "B": [2, 7],
        "P": [1, 2, 7],
    }
    view = {"events": events(7), "not_run": False}
    view["events"][0]["response"]["content"] = "earlier"
    judging.ballot(answer(anchors), view)
    anchors[bad][0] += 1
    with pytest.raises(ValueError):
        judging.ballot(answer(anchors), view)


def test_unresolved_conflict_does_not_become_a_joint_revision(monkeypatch):
    monkeypatch.setattr(votes, "KEYS", judging.KEYS)
    item = answer(
        {
            "G": [1, 2, 2, 4, 5, 6],
            "Q": [2, 4, 5],
            "R": [2, 4, 5, 6, 7],
            "L": [1, 2, 2, 4, 5, 6, 7],
        }
    )
    turns = events(7)
    turns[-1]["confirmed_action"] = "conclude_research"
    source = {
        "events": turns,
        "executions": [
            {"turn": 1, "receipt": 2},
            {"turn": 4, "receipt": 5, "controlled_against": [1], "own_input": [3]},
        ],
    }
    alignment = {
        k: {"decision": "same", "reason": "shared evidence"} for k in item["anchors"]
    }
    assert judging.joint(item, item, alignment, source)["L"] == "Y"
    alignment["Q"]["decision"] = "unresolved"
    result = judging.joint(item, item, alignment, source)
    assert result["G"] == "Y" and result["Q"] == result["R"] == result["L"] == "?"


def assignment(root, ran):
    rows = {}
    scores = {}
    for n, (group, role, visible) in enumerate(allocation(), 1):
        slot = f"slot-{n:02}"
        question = "new order"
        key = f"{17 - n:03}"
        parent = root / slot
        campaign = parent / "run"
        r = {
            "campaign_dir": str(campaign),
            "initial_tree_ref": str(parent),
            "sequence": n,
            "problem": "cvrp" if group.startswith("cv") else "warehouse_delivery",
            "run_ref": slot,
            "pair": group,
            "role": role,
            "arm": group.split("-")[1] if role == "prior" else "plain",
            "visible": visible,
            "imported": role == "current",
            "previous_library": str(parent / "library"),
            "question": question,
        }
        if n in ran:
            e = Example(parent, r["problem"])
            e.question = question
            e.session("hypothesis")
            e.note("An earlier case suggests a limit.")
            e.measure("current")
            e.note("measured")
            save(parent, "data/research/01.json", e.condition["instance"])
            d = {
                "disposition": "evaluated",
                "evidence_status": "usable",
                "trace_refs": sorted(
                    str(p) for p in (campaign / "llm_traces").glob("*.json")
                ),
                "costs": {"physical_calls": 3},
            }
            scores[key] = answer({"B": [1, 2]} if visible else {})
        else:
            d = {
                "disposition": "not_run",
                "terminal_reason": "no_eligible_publication" if n > 8 else "stop",
            }
            scores[key] = None
        rows[key] = (r, d)
    return rows, scores


@pytest.mark.parametrize("ran", [set(), {1, 11}, {1, 11, 12}])
def test_seals_keep_skips_and_preserve_study_and_parent_rules(
    tmp_path, monkeypatch, ran
):
    root = tmp_path / "study"
    root.mkdir()
    review_root = tmp_path / "private"
    assigned, scores = assignment(root, ran)
    end = {
        "status": "incomplete",
        "stop_reason": "test",
        "execution_stop": "test",
        "conditional_schedule_complete": False,
        "no_eligible_publication": [],
    }
    monkeypatch.setattr(judging, "allocate", lambda p: (end, assigned))
    original = old.rules()

    def run(mode):
        return judging.process(mode, root, review_root)

    run("initial")
    assert old.rules() == original and old.KEYS == votes.KEYS
    assert "XUZBW" in (review_root / "east/rules.md").read_text()
    assert not (review_root / "west/source").exists()
    for side in old.SIDES:
        save(review_root, side + "/first.json", scores)
    with pytest.raises(ValueError, match="missing or linked file"):
        run("source")
    run("seal-initial")
    run("source")
    final = deepcopy(scores)
    for item in final.values():
        if item:
            item["change"] = "verified"
    for side in old.SIDES:
        save(review_root, side + "/final.json", final)
    run("seal-final")
    save(
        review_root,
        "records/alignment.json",
        {
            k: {
                key: {"decision": "same", "reason": "same test"}
                for key in item["anchors"]
            }
            if item
            else None
            for k, item in scores.items()
        },
    )
    result = run("report")
    assert len(result["rows"]) == 16
    assert result["all"]["B"]["eligible"] == 8
    assert result["all"]["L"]["not_run"] == 16 - len(ran)
    assert result["guide_minus_plain"]["cv"]["L"]["pairs"][0]["active"] == "slot-03"
    pair = result["visible_minus_hidden"]["wh-guide"]
    assert pair["visible"] == "slot-12" and pair["hidden"] == "slot-11"
    if 12 in ran:
        assert pair["B"]["support_difference"] == 1
    else:
        assert pair["B"] is None
    assert old.rules() == original
    save(review_root, "west/final.json", {})
    with pytest.raises(ValueError):
        run("report")


def test_printed_analysis_counts_and_empty_output_does_not():
    turns = events(5)
    analysis(turns)
    printed = "observation-000002/analysis.stdout"
    turns[3]["feedback"][0]["output_refs"].append(printed)
    turns[4]["feedback"][0]["ref"] = printed
    turns[4]["complete_before_response"][0]["ref"] = printed
    source = {"events": turns, "executions": []}
    assert judging.verified("B", [2, 3], source)
    turns[4]["feedback"][0]["total_bytes"] = 0
    assert not judging.verified("B", [2, 3], source)
