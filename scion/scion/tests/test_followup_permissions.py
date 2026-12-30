"""Negative controls at the H/C dispatch and input-material boundaries."""

import json
from types import SimpleNamespace

import pytest
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.tests.test_followup_inputs import (
    ABANDON,
    CHECK,
    COMPARE,
    PASS,
    READY,
    REVISE,
    code,
    compare,
    make_controller,
    old,
    opened,
    session,
    turn,
    write,
)
from scion.tests.unit.proposal import test_hypothesis_research_session as htests


def test_unoffered_action_keeps_original_validation_cost(tmp_path):
    ctrl = make_controller(tmp_path)
    h = opened(ctrl)
    invalid = {"action": "compare_inputs", "refs": ["a", "b"]}
    proposal, _ = htests._run([invalid])
    proposal._observation = h
    with pytest.raises(ProposalValidationError, match="hypothesis research action"):
        proposal.run(htests._snapshot(include_history=False))
    assert h.service.session_actions == 0
    c = code(ctrl)
    runner, _ = session(c, [invalid, REVISE, CHECK, READY, ABANDON], callback=PASS)
    assert runner.run(old._snapshot()).code_content
    assert c.service.session_actions == 0


@pytest.mark.parametrize(
    ("defect", "expected"),
    [
        ("unavailable", "MATERIAL_UNAVAILABLE"),
        ("malformed", "INPUT_INVALID"),
        ("nested_key", "INPUT_INVALID"),
    ],
)
def test_invalid_material_costs_one_action_and_yields_no_data(
    tmp_path, defect, expected
):
    h = opened(make_controller(tmp_path, **COMPARE))
    a, b = write(h, {}), write(h, {"x": {"private": "not-a-prompt"}})
    if defect == "unavailable":
        h._entry(b)["availability"] = "unavailable"
    elif defect == "malformed":
        (h.service.materials.root / b).write_bytes(b'{"x":')
    n = h.service.session_actions
    assert compare(h, a, b) == {
        "ok": False,
        "action": "compare_inputs",
        "reason_code": expected,
    }
    assert h.service.session_actions == n + 1


def test_comparison_only_delivered_as_data(tmp_path):
    c = code(make_controller(tmp_path, **COMPARE))
    marker = "untrusted-order-004"
    a, b = write(c, {"x": 123}), write(c, {"x": marker})
    runner, script = session(
        c,
        [{"action": "compare_inputs", "refs": [a, b]}, REVISE, CHECK, READY, ABANDON],
        callback=PASS,
    )
    assert runner.run(old._snapshot()).code_content
    first, second = script.snapshots[:2]
    assert marker not in first.user_prompt
    assert marker in second.user_prompt
    assert marker not in json.dumps(second.system_blocks)
    assert marker not in json.dumps(second.provider_tool)


def test_no_early_input_size_signal(tmp_path, monkeypatch):
    # Clocks themselves are public, including serialized digits in stored indexes.
    clock = SimpleNamespace(monotonic=lambda: 0.0, process_time=lambda: 0.0)
    monkeypatch.setattr("scion.observation.service.time", clock)
    from scion.tests.test_followup_inputs import BODY

    def visible(path, body):
        c = code(make_controller(path, followup_input=body))
        snap = c.augment(turn("code"))
        return (
            snap.user_prompt,
            snap.provider_tool,
            snap.structured_context,
            snap.system_blocks,
        )

    assert visible(tmp_path / "a", BODY) == visible(tmp_path / "b", BODY + " " * 127)
