"""D5 contract tests use no historical files, provider or solver."""

from copy import deepcopy
from dataclasses import asdict, replace

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.resource_envelope import ResourceEnvelope
from scion.observation.config import PublicResearchStop
from scion.observation.sandbox import RunLimits
from scion.observation.service import ObservationBudget
from scion.proposal.engine.provider_call import PromptTurnSnapshot

from . import replay as r

FLAGS = ("code_evidence_guidance", "early_code_abandon")


@pytest.fixture
def raw():
    limits = RunLimits(15, 10, 4096, 1024, 512)
    budget = ObservationBudget(
        limits, limits, 1, 1, 1, 1, 20, 20, 4096, 4096, 128, 2048, 30, 50, 10, 32, 2, 64
    )
    return {
        "public_observation_enabled": True,
        "research_materials_enabled": False,
        "budget": asdict(budget),
    }


def validate(raw, intent="investigation", stages=1):
    r.validate_investigation(
        run_intent=intent,
        formal_stage_limit=stages,
        public_research=raw,
        research_input={"current_question": "q", "observations": []},
        code_research_limits=CodeResearchLimits(),
        resource_envelope=ResourceEnvelope(144, 3600),
    )


@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize("bad", [1, 0, None, "true", [], {}])
def test_malformed_option(raw, flag, bad):
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        validate(raw | {flag: bad})


@pytest.mark.parametrize("flag", FLAGS)
@pytest.mark.parametrize(
    ("intent", "stages", "observation"),
    [("formal_target", None, True), ("investigation", 0, True), ("investigation", 1, False)],
)
def test_no_unintended_modes(raw, flag, intent, stages, observation):
    setting = raw | {"public_observation_enabled": observation, "research_materials_enabled": True}
    validate(setting, intent, stages)
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        validate(setting | {flag: True}, intent, stages)


@pytest.mark.parametrize("phase", ["hypothesis", "code"])
@pytest.mark.parametrize("enabled", [True, False])
def test_options_do_not_require_materials(raw, phase, enabled):
    for name, cfg in r.configurations(raw, "q", CodeResearchLimits()).items():
        guide, early = r.MODES[name]
        host = r.PublicResearchController(
            service=None, problem_spec=None, split_manifest=None, source_roots=()
        )
        host.code_evidence_guidance = cfg.code_evidence_guidance
        host.early_code_abandon = cfg.early_code_abandon
        session = r.PublicResearchSession(
            host,
            phase=phase,
            source_root=None,
            initial_source=True,
            approved_hypothesis=None,
            handoff=None,
        )
        public = {
            "phase": phase,
            "observation_enabled": True,
            "research_run": {"run_intent": "investigation", "formal_submission_allowed": enabled},
        }
        visible = enabled and phase == "code"
        tool = {"input_schema": {"oneOf": []}}
        text = session._code_options(tool, public)
        assert text == (
            (r.GUIDANCE if guide else "") + (r.ABANDON if early else "") if visible else ""
        )
        assert tool["input_schema"]["oneOf"] == ([r.ACTION] if visible and early else [])
        session.closed = True
        assert not session.allows_code_abandon(public)


@pytest.mark.parametrize("name", list(r.MODES))
def test_only_declared_differences(name):
    guide, early = r.MODES[name]
    original = {
        "system_blocks": [{"text": "bound H"}],
        "structured_context": {"revision": 1},
        "user_prompt": "existing " + r.HEADER + "{}",
        "tool_name": "code_research_turn",
        "tool_schema": {"oneOf": [{"properties": {"action": {"enum": ["ready"]}}}]},
    }
    expected = deepcopy(original["tool_schema"])
    if early:
        expected["oneOf"].append(r.ACTION)
    text = (r.GUIDANCE if guide else "") + (r.ABANDON if early else "")
    snap = PromptTurnSnapshot(
        render_kind="code",
        system_blocks=tuple(original["system_blocks"]),
        structured_context_json=r.encode(original["structured_context"]),
        user_prompt="existing " + text + r.HEADER + "{}",
        provider_tool={"name": original["tool_name"], "input_schema": expected},
    )
    diff = r.verify(snap, original, guide=guide, early=early)
    assert bool(diff["extra_schema_bytes"]) == early
    assert diff["extra_prompt_bytes"] == len(text.encode())
    for modified in (
        replace(snap, user_prompt=snap.user_prompt + "extra"),
        replace(snap, structured_context_json=r.encode({"revision": True})),
        replace(snap, system_blocks=({"text": "other H"},)),
        replace(snap, provider_tool={"name": "other", "input_schema": expected}),
        replace(snap, provider_tool={"name": "code_research_turn", "input_schema": {"oneOf": []}}),
    ):
        with pytest.raises(ValueError):
            r.verify(modified, original, guide=guide, early=early)
