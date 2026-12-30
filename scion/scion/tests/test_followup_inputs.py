"""P6 opt-in input comparison and a preselected public input at first eligibility."""

import json

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.research_lifecycle import validate_investigation
from scion.core.resource_envelope import ResourceEnvelope
from scion.observation.config import PublicResearchConfig, PublicResearchStop
from scion.observation.input_comparison import changes
from scion.proposal.context_snapshot import validate_public_research_projection
from scion.tests.test_code_choice import actions
from scion.tests.test_code_decision_notes import CHECK, PASS, READY
from scion.tests.test_development_test_materials import (
    ABANDON,
    REVISE,
    TEST,
    failed,
    old,
    session,
)
from scion.tests.test_observation_execution import budget, simple_cvrp
from scion.tests.test_public_research_sessions import config, opened
from scion.tests.test_research_continuity import make_controller, read
from scion.tests.test_research_investigation import context
from scion.tests.test_result_delivery import turn

BODY = json.dumps(dict(simple_cvrp(), name="pending-input-test"), ensure_ascii=False)
FOLLOW = {"followup_input": BODY}
COMPARE = {"compare_inputs": True}


def code(ctrl):
    c = opened(ctrl, "code")
    c.research_context = lambda: context(limit=1)
    return c


def write(c, obj, kind="input"):
    return c.execute(
        {"action": "write_research", "kind": kind, "content": json.dumps(obj)}
    )["ref"]


def compare(c, *refs):
    return c.execute({"action": "compare_inputs", "refs": list(refs)})


def test_defaults_and_types():
    assert not (
        {"compare_inputs", "followup_input"} & config().recorded_options().keys()
    )
    for wrong in (
        {"compare_inputs": 1},
        {"followup_input": {}},
        {"followup_input": ""},
    ):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            config(**wrong)
    for option in (FOLLOW, COMPARE):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            PublicResearchConfig(False, True, budget(), **option)


@pytest.mark.parametrize(
    ("intent", "limit"), [("formal_target", None), ("investigation", 0)]
)
def test_no_followup_in_other_modes(intent, limit):
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        validate_investigation(
            run_intent=intent,
            formal_stage_limit=limit,
            public_research=config(**FOLLOW),
            research_input={"current_question": "public", "observations": []},
            code_research_limits=CodeResearchLimits(),
            resource_envelope=ResourceEnvelope(12, 60),
        )


@pytest.mark.parametrize(
    "body", ["{}", '{"a":1,"a":2}', "[]", "not JSON", "\ud800", BODY + " " * 65536]
)
def test_invalid_public_order_before_any_turn(tmp_path, body):
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        make_controller(tmp_path, followup_input=body)


def test_json_pointer_values_and_order():
    assert list(
        changes(
            {"a~/": [None, 1, True], "old": 3}, {"a~/": [None, True, 1, 4], "new": None}
        )
    ) == [
        {"path": "/a~0~1/1", "before": 1, "after": True},
        {"path": "/a~0~1/2", "before": True, "after": 1},
        {"path": "/a~0~1/3", "after": 4},
        {"path": "/new", "after": None},
        {"path": "/old", "before": 3},
    ]
    assert not list(changes({"a": 1, "b": 2}, {"b": 2, "a": 1}))


def test_compare_authorizes_both_before_reading(tmp_path):
    ctrl = make_controller(tmp_path, **COMPARE)
    h = opened(ctrl)
    a, b = write(h, {"x": 1}), write(h, {"x": 2})
    note = write(h, "private", kind="note")
    n = h.service.session_actions
    assert compare(h, a, b)["changes"] == [{"path": "/x", "before": 1, "after": 2}]
    assert h.service.session_actions == n + 1
    assert compare(h, a, note)["reason_code"] == "REF_NOT_VISIBLE"
    assert compare(h, a, "../not-visible")["reason_code"] == "REF_NOT_VISIBLE"
    assert compare(h, a)["reason_code"] == "REQUEST_INVALID"
    c = code(ctrl)
    assert compare(c, a, b)["reason_code"] == "REF_NOT_VISIBLE"
    x, y = write(c, {"x": 1}), write(c, {"x": 3})
    assert compare(c, x, y)["changes"][0]["after"] == 3
    assert compare(c, x, x)["changes"] == []
    assert "compare_inputs" in actions(c.augment(turn("code")))
    assert "compare_inputs" not in actions(c.augment(turn("code"), actions=False))


def test_oversize_does_not_truncate_or_leak(tmp_path):
    h = opened(make_controller(tmp_path, limits=budget(max_read_bytes=88), **COMPARE))
    a, b = write(h, {"x": 1}), write(h, {"x": "secret" * 100})
    assert compare(h, a, b) == {
        "action": "compare_inputs",
        "ok": False,
        "reason_code": "LIMIT_NOT_AVAILABLE",
    }
    assert compare(h, b, "missing")["reason_code"] == "REF_NOT_VISIBLE"
    assert compare(h, a, a)["reason_code"] == "LIMIT_NOT_AVAILABLE"


def test_first_eligible_turn_has_input_and_can_submit_immediately(tmp_path):
    ctrl = make_controller(tmp_path, **FOLLOW)
    h = opened(ctrl)
    assert all(
        b"pending-input-test" not in (h.service.materials.root / ref).read_bytes()
        for ref in h.visible
    )
    assert (
        "pending-input-test"
        not in (h.service.materials.root / "configuration.json").read_text()
    )
    c = code(ctrl)
    runner, script = session(c, [REVISE, CHECK, READY, ABANDON], callback=PASS)
    assert runner.run(old._snapshot()).code_content
    assert len(script.snapshots) == 3
    for snap in script.snapshots:
        assert "pending-input-test" not in json.dumps(snap.system_blocks)
        assert "compare_inputs" not in actions(snap)
    for snap in script.snapshots[:2]:
        assert (
            "followup_input" not in snap.user_prompt
            and "pending-input-test" not in snap.user_prompt
        )
    snap = script.snapshots[-1]
    assert "pending-input-test" in snap.user_prompt
    public = snap.structured_context["public_observation"]
    ref = public["followup_input_ref"]
    assert public["followup_input"] == BODY
    assert c.service.session_actions == 0
    assert read(c, ref) == BODY.encode()
    assert ref in opened(ctrl).visible
    assert code(ctrl).pending_input is None


@pytest.mark.parametrize("mode", ["last", "veto", "abandoned"])
def test_no_extra_turn_no_makeup(tmp_path, mode):
    ctrl = make_controller(tmp_path, **FOLLOW)
    c = code(ctrl)
    steps = {
        "last": [REVISE, CHECK],
        "veto": [REVISE, TEST, READY],
        "abandoned": [REVISE],
    }[mode]
    runner, script = session(
        c, [*steps, ABANDON], callback=failed if mode == "veto" else PASS
    )
    runner.run(old._snapshot())
    assert len(script.snapshots) == len(steps) + 1
    assert not any("followup_input" in s.user_prompt for s in script.snapshots)
    assert c.followup is None
    assert code(ctrl).pending_input is None


def test_replacement_preserves_input_and_no_duplicate(tmp_path):
    c = code(make_controller(tmp_path, **FOLLOW))
    runner, script = session(
        c,
        [REVISE, CHECK, REVISE, CHECK, READY, ABANDON],
        callback=PASS,
        limits=CodeResearchLimits(max_turns=5, max_test_calls=2),
    )
    runner.run(old._snapshot())
    refs = [
        s.structured_context["public_observation"]["followup_input_ref"]
        for s in script.snapshots[2:]
    ]
    assert len(refs) == 3 and len(set(refs)) == 1
    assert c.visible.count(refs[0]) == 1


@pytest.mark.parametrize("failure", ["storage", "index", "stopped"])
def test_release_errors_stop_before_dispatch(tmp_path, monkeypatch, failure):
    c = code(make_controller(tmp_path, **FOLLOW))
    if failure == "storage":
        monkeypatch.setattr(c.service.materials, "max_storage_bytes", 1)
    elif failure == "index":

        def broken():
            raise OSError()

        monkeypatch.setattr(c, "persist_index", broken)
    else:
        c.service.stopped = True
    with pytest.raises(
        PublicResearchStop,
        match=("PERSISTENCE_ERROR" if failure == "index" else "GLOBAL_RESEARCH_LIMIT"),
    ):
        c.augment(turn("code"), can_submit=True)
    assert c.followup is None


@pytest.mark.parametrize("key", ["followup_input", "followup_input_ref"])
def test_incomplete_projection(tmp_path, key):
    c = code(make_controller(tmp_path, **FOLLOW))
    ctx = c.augment(turn("code"), can_submit=True).structured_context
    del ctx["public_observation"][key]
    with pytest.raises(ValueError, match="invalid followup input"):
        validate_public_research_projection(ctx, phase="code")
