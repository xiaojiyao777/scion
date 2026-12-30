"""U1. Independent options and unchanged public permissions and storage defaults."""

import json
from dataclasses import asdict
from itertools import product

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.research_lifecycle import validate_investigation
from scion.core.resource_envelope import ResourceEnvelope
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.observation.session import COUNTEREVIDENCE_GUIDE
from scion.tests.test_public_research_sessions import config, opened
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import context
from scion.tests.test_result_delivery import rendered, turn

FLAGS = ("matched_observations", "public_abandon_note", "counterevidence_guidance")


def options():
    return asdict(config(research_materials_enabled=True))


@pytest.mark.parametrize("flag", FLAGS)
def test_u1_explicit_boolean_and_required_permission(flag):
    original = options()
    for bad in (None, 1, "false", {}, []):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(original | {flag: bad})
    needs = "research_materials_enabled" if flag == "public_abandon_note" else "public_observation_enabled"
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        normalize_public_research(original | {flag: True, needs: False})
    other = "public_observation_enabled" if flag == "public_abandon_note" else "research_materials_enabled"
    parsed = normalize_public_research(original | {flag: True, other: False})
    assert not getattr(parsed, other)
    assert not parsed.early_code_abandon and not parsed.checker_readback


@pytest.mark.parametrize("flags", product((True, False), repeat=3))
@pytest.mark.parametrize(
    "intent,limit", [("formal_target", None), ("investigation", 0), ("investigation", 1)]
)
def test_u1_modes_before_dispatch(flags, intent, limit):
    _match, publish, guide = flags
    cfg = normalize_public_research(options() | dict(zip(FLAGS, flags, strict=True)))
    assert (cfg.matched_observations, cfg.public_abandon_note, cfg.counterevidence_guidance) == flags
    args = {
        "run_intent": intent,
        "formal_stage_limit": limit,
        "public_research": cfg,
        "research_input": {"current_question": "Explore the solver.", "observations": []},
        "resource_envelope": ResourceEnvelope(30, 300),
        "code_research_limits": CodeResearchLimits(),
    }
    if (publish and limit != 1) or (guide and intent != "investigation"):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            validate_investigation(**args)
    else:
        validate_investigation(**args)


def test_u1_disk_compatibility_and_explicit_opt_in(tmp_path):
    extensions = (*FLAGS, "note_readback", "handoff_readback", "paired_observations",
                  "compare_inputs", "followup_input")
    legacy = {k: v for k, v in options().items() if k not in extensions}
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        normalize_public_research(legacy | {"match_observations": True})
    assert not any(getattr(normalize_public_research(legacy), f) for f in FLAGS)
    for enabled in (False, True):
        ctrl = make_controller(tmp_path / str(enabled), **dict.fromkeys(FLAGS, enabled))
        path = ctrl.service.materials.root / "configuration.json"
        expected = legacy | dict.fromkeys(FLAGS, True) if enabled else legacy
        assert path.read_bytes() == json.dumps(expected, separators=(",", ":")).encode()
        assert all(getattr(ctrl, f) is enabled for f in FLAGS)
        assert normalize_public_research(json.loads(path.read_bytes())) == config(
            research_materials_enabled=True, **dict.fromkeys(FLAGS, enabled)
        )


@pytest.mark.parametrize("phase,limit", [("code", 1), ("hypothesis", 1), ("hypothesis", 0)])
@pytest.mark.parametrize("materials", [False, True])
def test_u1_guidance_changes_only_eligible_user_text(tmp_path, phase, limit, materials):
    ctrl = make_controller(tmp_path, materials=materials)
    session = opened(ctrl, phase)
    session.research_context = lambda: context(limit=limit)
    original = turn(phase)
    before = session.augment(original)
    ctrl.counterevidence_guidance = True
    after = session.augment(original)
    assert COUNTEREVIDENCE_GUIDE not in before.user_prompt
    assert after.user_prompt.count(COUNTEREVIDENCE_GUIDE) == 1
    assert ("including code-phase notes" in after.user_prompt) == (materials and phase == "hypothesis")
    assert before.provider_tool == after.provider_tool
    assert before.system_blocks == after.system_blocks
    assert rendered(before) == rendered(after) == []
    assert (
        before.structured_context["research_material_index"]
        == after.structured_context["research_material_index"]
    )
    assert after.structured_context["public_observation"]["research_run"] == context(limit=limit)
    assert COUNTEREVIDENCE_GUIDE not in session.augment(original, actions=False).user_prompt
    session.research_context = lambda: context(intent="formal_target")
    assert COUNTEREVIDENCE_GUIDE not in session.augment(original).user_prompt
    assert not session.own_refs and ctrl.service.session_actions == 0
