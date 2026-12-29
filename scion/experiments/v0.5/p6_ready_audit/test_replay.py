"""Synthetic failure cases and optional read-only replay of the archived pilot."""

import base64
import json
from pathlib import Path

import pytest
from p6_ready_audit import replay


@pytest.mark.parametrize(
    "turns, tests, seconds, later, can_test, can_revise",
    [
        (3, 1, 8, 2, True, True),
        (2, 1, 8, 2, True, False),
        (3, 1, 8, 1, True, False),
        (3, 1, 8, 0, False, False),
        (1, 1, 8, 2, False, False),
        (5, 0, 8, 2, False, False),
        (5, 1, 0, 2, False, False),
    ],
)
def test_count_space(turns, tests, seconds, later, can_test, can_revise):
    state = {
        "remaining_test_calls": tests,
        "remaining_test_timeout_sec": seconds,
        "remaining_research_turns": turns,
    }
    result = replay.room(state, later)
    assert result["test_then_receive"] == can_test
    assert result["revise_test_receive"] == can_revise
    with pytest.raises(ValueError, match="invalid counts"):
        replay.room(state, -1)


def message(action, turn, results):
    state = {
        "draft_revision": 1,
        "latest_draft_patch": {
            "action": "modify",
            "file_path": "one.py",
            "edit_intent": "full_file",
            "content_after": "new",
        },
        "turn_index": turn,
        "remaining_research_turns": 24 - turn,
        "remaining_test_calls": 2 - len(results),
        "remaining_test_timeout_sec": 9,
        "tool_results": results,
    }
    actions = ("revise", "test_patch", "read_source", "search_source", "ready")
    return {
        "request_kind": replay.TURN,
        "ok": True,
        "attempt_index": 0,
        "response": {"action": action},
        "tool_schema": {
            "oneOf": [
                {
                    "properties": {"action": {"enum": [value]}},
                    "additionalProperties": False,
                }
                for value in actions
            ]
        },
        "structured_context": {
            "code_research": state,
            "approved_hypothesis": {"hypothesis_text": "one"},
            "editable_source_context": {
                "sources": [{"path": "one.py", "content": "old"}]
            },
        },
        "system_blocks": [
            {"text": "## Bounded Code Research State\n" + json.dumps(state)}
        ],
        "user_prompt": "Choose exactly one bounded research action. Use ready to freeze the latest non-rejected candidate.",
    }


@pytest.fixture
def sample():
    submitted = message("test_patch", 0, [])
    submitted["response"]["falsifier_source"] = "def test_probe(): pass"
    received = message(
        "ready",
        1,
        [
            {
                "draft_revision": 1,
                "action": "test_patch",
                "ok": True,
                "outcome": "passed",
                "checks": [{"outcome": "passed"}],
                "falsifier_outcome": "passed",
            }
        ],
    )
    return submitted, received


ROW = {"arm": "A", "budget": {"physical_calls": 8}}


def test_single_new_result(sample, tmp_path):
    before, after = sample
    (group,) = replay.group_turns(sample)
    s = replay.inspect_session(tmp_path, ROW, group)
    assert s["immediate"] and len(s["tests"]) == 1
    assert s["tests"][0]["received"] == 2
    assert s["tests"][0]["public_ledger"] is False
    assert (
        replay.feedback(before, after)
        == after["structured_context"]["code_research"]["tool_results"]
    )


@pytest.mark.parametrize(
    "fault",
    (
        "cross",
        "stale",
        "render",
        "missing",
        "failure",
        "inconclusive",
        "wrong_feedback",
        "duplicate",
        "tool",
        "finalize",
    ),
)
def test_no_inferred_pass(sample, tmp_path, fault):
    before, after = sample
    state = after["structured_context"]["code_research"]
    if fault == "cross":
        state["turn_index"] = 0
    elif fault == "stale":
        state["draft_revision"] = 2
    elif fault == "render":
        after["system_blocks"][0]["text"] = "## Bounded Code Research State\n{}"
        with pytest.raises(ValueError, match="rendered state"):
            list(replay.group_turns(sample))
        return
    elif fault == "missing":
        state["tool_results"] = []
    elif fault == "failure":
        state["tool_results"][0]["falsifier_outcome"] = "failed"
    elif fault == "inconclusive":
        state["tool_results"][0]["falsifier_outcome"] = "inconclusive"
    elif fault == "wrong_feedback":
        state["tool_results"][0]["draft_revision"] = 0
    elif fault == "duplicate":
        state["tool_results"] *= 2
    elif fault == "tool":
        after["tool_schema"]["oneOf"].pop()
    elif fault == "finalize":
        after["request_kind"] = replay.FINAL
    with pytest.raises(ValueError):
        replay.inspect_session(tmp_path, ROW, [(1, before), (2, after)])


def test_same_executable_veto(tmp_path, sample):
    before, after = sample
    passed = after["structured_context"]["code_research"]["tool_results"][0]
    failed = dict(passed, falsifier_outcome="failed")
    again = message("test_patch", 1, [failed])
    again["response"] = before["response"]
    end = message("ready", 2, [failed, passed])
    with pytest.raises(ValueError, match="no latest passing draft"):
        replay.inspect_session(tmp_path, ROW, [(1, before), (2, again), (3, end)])


@pytest.mark.parametrize("fault", ("none", "mismatch", "stage", "hypothesis", "file"))
def test_first_screen_alignment(tmp_path, sample, fault):
    source = {"stage": "screening", "gate_outcome": "expand"}
    (tmp_path / "s.json").write_text(json.dumps(source))
    step = {
        "verification_passed": True,
        "round": 2,
        "hypothesis": {"text": "one"},
        "protocol_result": dict(source, raw_metrics_ref="s.json"),
        "decision": "expand_screening",
    }
    history = {
        "decision": {"value": "expand_screening"},
        "patch": {"changes": [{"file_path": "one.py", "source": "new"}]},
    }
    if fault == "mismatch":
        step["protocol_result"]["gate_outcome"] = "pass"
    elif fault == "stage":
        step["protocol_result"]["stage"] = "validation"
    elif fault == "hypothesis":
        step["hypothesis"]["text"] = "wrong"
    elif fault == "file":
        history["patch"]["changes"][0]["source"] = "another"
    session = {}
    if fault == "none":
        replay.link_screen(tmp_path, session, sample[1], step, history)
        assert session["screen"] == "expand"
    else:
        with pytest.raises(ValueError, match="screening link conflict"):
            replay.link_screen(tmp_path, session, sample[1], step, history)


def test_real_pilot():
    root = Path(
        "/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228"
    )
    if not root.is_dir():
        pytest.skip("The pilot was not replayed; private archives are unavailable")
    report = replay.audit(root)
    summary = report["summary"]
    assert len(report["slots"]) == 24
    assert summary["calls"] == 828
    assert summary["sessions"] == 53 and summary["tested_sessions"] == 49
    assert summary["tests"] == 54 and summary["both_passed"] == 48
    assert summary["accepted"] == 48 and summary["rejected_ready"] == 1
    assert summary["immediate"] == 47
    assert summary["immediate_public"] == {"sessions": {"none": 47}, "matches": {}}
    assert summary["all_C_public"] == {
        "sessions": {"none": 48, "base": 3, "draft": 1, "base+draft": 1},
        "matches": {"same_C": 2, "from_H": 1},
    }
    assert summary["immediate_solve_syntax"] == 38
    assert summary["accepted_by_arm"] == {
        "A": {"immediate": 16},
        "B": {"immediate": 17, "delayed": 1},
        "C": {"immediate": 14},
    }
    assert all(
        item == {"ready": 41, "observe": 1}
        for item in summary["room_after_pass"].values()
    )
    assert summary["immediate_first_screen"] == {"pass": 8, "expand": 24, "fail": 15}
    assert summary["immediate_last"]["promote"] == 9 and summary["promotions"] == 10
    by_slot = {s["slot"]: s["sessions"] for s in report["slots"]}
    for slot in (5, 6):
        test = by_slot[slot][-1]["tests"][-1]
        assert test["received"] == 48 and test["calls_after_this"] == 0
        assert not test["test_then_receive"]
    assert by_slot[10][0]["ready"] == 19 and not by_slot[10][0]["immediate"]
    assert by_slot[20][1]["rejected"] == [
        {"request": 62, "reason": "latest_draft_not_passing"}
    ]
    assert by_slot[20][1]["abandon"] == 71
    assert by_slot[6][0]["observations"][0]["checker_received"] == 22
    assert by_slot[12][0]["observations"][0]["checker_received"] == 18
    assert by_slot[10][0]["observations"][0]["matched"] == "from_H"
    assert [o["request"] for o in by_slot[20][1]["observations"] if o["matched"]] == [
        61,
        69,
    ]


def test_a_has_no_public_view(sample):
    msg = sample[1]
    msg["structured_context"]["public_observation"] = {}
    with pytest.raises(ValueError, match="unexpected observation"):
        replay.on_receipt(ROW, 2, msg)


def test_drifted_public_ledger(sample):
    row = dict(ROW, arm="B", question="topic")
    msg = sample[1]
    for action in ("observe", "write_research", "read_research", "search_research"):
        msg["tool_schema"]["oneOf"].append(
            {"properties": {"action": {"enum": [action]}}}
        )
    msg["structured_context"]["public_observation"] = {
        "research_run": {
            "provider_calls": {"cap": 8, "budget_admitted": 1, "remaining": 6},
            "current_question": "topic",
        },
        "remaining_actions": 10,
        "observation_enabled": True,
        "materials_enabled": False,
    }
    with pytest.raises(ValueError, match="public context or ledger drift"):
        replay.on_receipt(row, 2, msg)
    msg["structured_context"]["public_observation"]["research_run"]["provider_calls"][
        "remaining"
    ] = 7
    result = replay.on_receipt(row, 2, msg)
    assert result["public_ledger"] and result["calls_after_this"] == 6


def test_checker_receipt_requires_delivered_bytes(tmp_path):
    raw = b'{"feasibility":"pass"}'
    (tmp_path / "checker.result").write_bytes(raw)
    obs = {"ref": "public.json", "output_refs": ["checker.result"]}
    page = {
        "ref": "checker.result",
        "action": "read_research",
        "ok": True,
        "complete": True,
        "offset": 0,
        "data": base64.b64encode(raw).decode(),
    }
    group = [
        (2, {"structured_context": {}}),
        (3, {"structured_context": {"public_observation": {"tool_results": [page]}}}),
    ]
    with pytest.raises(ValueError, match="missing checker receipt"):
        replay.checker_receipt(group[:1], 0, tmp_path, obs)
    assert replay.checker_receipt(group, 0, tmp_path, obs) == 3
    page["complete"] = False
    with pytest.raises(ValueError, match="incomplete checker receipt"):
        replay.checker_receipt(group, 0, tmp_path, obs)


@pytest.mark.parametrize("drift", ["limits", "public_args", "seed", "instance"])
def test_mismatched_public_comparison(tmp_path, drift):
    a, b = tmp_path / "a", tmp_path / "b"
    req = {
        "seed": 12,
        "public_args": {"seconds": 1},
        "limits": {"wall": 12},
        "input_ref": "i",
    }
    for folder in (a, b):
        (folder / "input").mkdir(parents=True)
        (folder / "input/request.json").write_bytes(b"{}")
        (folder / "public_request.json").write_text(json.dumps(req))
    replay.check_conditions(a, b)
    if drift == "instance":
        (b / "input/request.json").write_bytes(b'{"instance":1}')
    else:
        req[drift] = 13
        (b / "public_request.json").write_text(json.dumps(req))
    with pytest.raises(ValueError, match="unmatched input"):
        replay.check_conditions(a, b)


def test_call_syntax_is_not_execution():
    assert replay.solve_syntax("if False: solver.solve(x)")
    assert not replay.solve_syntax("# solve(x)\ncall_alias(x)")
