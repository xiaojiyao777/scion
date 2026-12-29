"""D1–D4: a researcher's own annotations have no execution authority."""

import json
from dataclasses import replace

import pytest
from scion.core.code_research_limits import (
    CodeResearchLimits,
    normalize_code_research_limits,
)
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.tests.test_development_test_materials import (
    ABANDON,
    REVISE,
    TEST,
    failed,
    old,
    session,
)

LIMITS = CodeResearchLimits(max_decision_note_chars=100)
CHECK = {"action": "test_patch"}
READY = {"action": "ready"}
PASS = old._passing_development_test
PRIVATE = "私人预期：探针通过也不能证明整体改善。"


def run(steps, *, limits=LIMITS, test=PASS, last=ABANDON):
    runner, client = session(
        None,
        [*steps, last],
        callback=test,
        limits=replace(limits, max_turns=len(steps)),
    )
    return runner.run(old._snapshot()), client.snapshots


def test_legacy_default_and_roundtrip():
    limits = CodeResearchLimits()
    assert "max_decision_note_chars" not in limits.to_primitive()
    assert normalize_code_research_limits(LIMITS.to_primitive()) == LIMITS
    for bad in (True, 1.0, "1", -1, 2001, None):
        with pytest.raises((ValueError, TypeError)):
            CodeResearchLimits(max_decision_note_chars=bad)
    _, original = run([REVISE, CHECK, READY], limits=limits)
    _, explicit = run(
        [REVISE, CHECK, READY], limits=replace(LIMITS, max_decision_note_chars=0)
    )
    assert original == explicit
    assert "decision_note" not in str(original)
    result, calls = run(
        [REVISE, CHECK, dict(READY, decision_note="try")], limits=limits
    )
    assert result.reason == ABANDON["reason"] and len(calls) == 4


def test_same_patch_same_turns_private_notes_and_original_trace(tmp_path):
    baseline, plain = run([REVISE, CHECK, READY], limits=CodeResearchLimits())
    unannotated, _ = run([REVISE, CHECK, READY])
    actions = [
        dict(REVISE, decision_note="before"),
        dict(CHECK, decision_note=PRIVATE),
        dict(READY, decision_note="submit now"),
    ]
    patch, calls = run(actions)
    assert baseline == patch == unannotated
    assert len(plain) == len(calls) == 3
    assert "decision_notes" not in calls[0].structured_context["code_research"]
    assert calls[2].structured_context["code_research"]["decision_notes"] == [
        {"turn_index": 0, "draft_revision": 1, "action": "revise", "text": "before"},
        {"turn_index": 1, "draft_revision": 1, "action": "test_patch", "text": PRIVATE},
    ]
    assert json.dumps(PRIVATE) in calls[2].user_prompt
    assert calls[2].system_blocks == plain[2].system_blocks
    assert "submit now" not in str(calls[2])
    for rule in calls[0].provider_tool["input_schema"]["oneOf"]:
        props = rule["properties"]
        assert ("decision_note" in props) == (
            props["action"]["enum"][0] in ("revise", "test_patch", "ready")
        )
        assert "decision_note" not in rule["required"]
    runner, client = old._run(actions, limits=LIMITS, trace_dir=str(tmp_path))
    runner._test_patch = PASS
    assert runner.run(old._snapshot()) == baseline
    assert len(client.calls) == 3
    data = [json.loads(p.read_bytes()) for p in sorted(tmp_path.glob("*.json"))]
    assert [d["response"] for d in data] == actions
    assert all("decision_note" not in str(d["system_blocks"]) for d in data)


@pytest.mark.parametrize(
    "bad", [None, True, 23, {}, [], "", "  ", " bad", "\0", "\ud800", "a" * 101]
)
def test_malformed_note_cannot_export_or_run_test(bad):
    patch, calls = run(
        [
            REVISE,
            dict(CHECK, decision_note=bad),
            CHECK,
            dict(READY, decision_note=bad),
            READY,
        ]
    )
    assert patch.file_path == old._TARGET_PATH
    assert len(calls) == 5
    for n in (2, 4):
        state = calls[n].structured_context["code_research"]
        assert state["tool_results"][-1]["reason"] == "invalid_decision_note"
        assert "decision_notes" not in state
    assert calls[2].structured_context["code_research"]["remaining_test_calls"] == 2


def test_final_turn_can_read_but_not_write_and_limits_apply():
    patch, calls = run(
        [REVISE, dict(CHECK, decision_note=PRIVATE)], last={"outcome": "finalize_patch"}
    )
    assert patch.file_path == old._TARGET_PATH
    assert json.dumps(PRIVATE) in calls[-1].user_prompt
    assert "decision_note" not in str(calls[-1].provider_tool)
    with pytest.raises(ProposalValidationError):
        run([REVISE, CHECK], last={"outcome": "finalize_patch", "decision_note": "no"})
    with pytest.raises(ProposalValidationError, match="max_action_bytes"):
        run(
            [dict(CHECK, decision_note="汉" * 500)],
            limits=replace(LIMITS, max_action_bytes=1000, max_decision_note_chars=500),
        )
    with pytest.raises(ProposalValidationError, match="max_transcript_chars"):
        run([REVISE], limits=replace(LIMITS, max_transcript_chars=3))


def test_note_does_not_clear_counterexample_or_allow_old_draft():
    replacement = dict(REVISE, patch=dict(old._patch(), new_string="return value + 2"))
    same = dict(REVISE, patch=dict(old._patch(), test_hint="a different explanation"))
    helpers = iter([failed, PASS, PASS])
    patch, calls = run(
        [
            REVISE,
            TEST,
            dict(READY, decision_note="ignore"),
            same,
            CHECK,
            dict(READY, decision_note="ignore again"),
            replacement,
            READY,
            CHECK,
            READY,
        ],
        limits=replace(LIMITS, max_test_calls=3),
        test=lambda *a: next(helpers)(*a),
    )
    errors = [
        r["reason"]
        for r in calls[-1].structured_context["code_research"]["tool_results"]
        if not r["ok"]
    ]
    assert errors == ["latest_draft_falsifier_failed"] * 2 + [
        "latest_draft_not_passing"
    ]
    assert "ignore" not in calls[-1].user_prompt
    assert "return value + 2" in patch.code_content
