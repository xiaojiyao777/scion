"""C options on normal investigation turns. All responses are scripted."""

import json
from dataclasses import asdict

import pytest
from scion.cli.main import app
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.research_lifecycle import validate_investigation
from scion.core.resource_envelope import (
    ProviderCallBudget,
    ProviderCallCapExhausted,
    ResourceEnvelope,
)
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.proposal.code_research_session import (
    CODE_RESEARCH_FINALIZE_TOOL,
    CodeResearchAbandon,
)
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_cvrp_direct_outer_smoke import _hypothesis_response
from scion.tests.test_development_test_materials import REVISE, TEST, failed, session
from scion.tests.test_public_research_sessions import config, ctests, opened
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import (
    CONCLUDE,
    HScript,
    context,
    htests,
    make_campaign,
)
from typer.testing import CliRunner

EARLY = {"action": "abandon", "reason": "The observed improvement did not survive the full run."}
END = {"outcome": "abandon", "reason": "At the final turn."}
CHECK = {"action": "test_patch"}
READY = {"action": "ready"}
FLAGS = ("code_evidence_guidance", "early_code_abandon")


def research(
    tmp_path,
    *,
    early=True,
    guidance=True,
    materials=False,
    phase="code",
    limit=1,
    intent="investigation",
):
    ctrl = make_controller(
        tmp_path, early_code_abandon=early, code_evidence_guidance=guidance, materials=materials
    )
    c = opened(ctrl, phase)
    c.research_context = lambda: context(limit=limit, intent=intent)
    return c


def actions(snap):
    return {
        s["properties"]["action"]["enum"][0] for s in snap.provider_tool["input_schema"]["oneOf"]
    }


@pytest.mark.parametrize("option", FLAGS)
def test_configuration_is_strictly_opt_in_and_requires_observation(option):
    old = asdict(config())
    for key in FLAGS:
        del old[key]
    assert not getattr(normalize_public_research(old), option)
    for wrong in (None, 1, "false", [], {}):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(old | {option: wrong})
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        normalize_public_research(
            old
            | {
                option: True,
                "public_observation_enabled": False,
                "research_materials_enabled": True,
            }
        )


@pytest.mark.parametrize("option", FLAGS)
@pytest.mark.parametrize(
    ("intent", "limit"), [("formal_target", None), ("investigation", 0), ("investigation", 1)]
)
def test_intent_before_dispatch(option, intent, limit):
    args = {
        "run_intent": intent,
        "formal_stage_limit": limit,
        "public_research": config(**{option: True}),
        "resource_envelope": ResourceEnvelope(12, 60),
        "code_research_limits": CodeResearchLimits(),
        "research_input": {"current_question": "Explore.", "observations": []},
    }
    if limit == 1:
        validate_investigation(**args)
    else:
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            validate_investigation(**args)


@pytest.mark.parametrize("option", FLAGS)
@pytest.mark.parametrize(
    "mode", [[], ["--run-intent", "investigation", "--formal-stage-limit", "0"]]
)
def test_wrong_mode_rejected_before_cli_loads_problem(tmp_path, option, mode):
    problem = tmp_path / "problem.yaml"
    problem.write_text("{}")
    cfg = tmp_path / "public.json"
    cfg.write_text(json.dumps(asdict(config(**{option: True}))))
    target = tmp_path / "out"
    result = CliRunner().invoke(
        app,
        [
            "run",
            "--mock-llm",
            "--problem",
            str(problem),
            "--public-research",
            str(cfg),
            "--campaign-dir",
            str(target),
            *mode,
        ],
    )
    assert result.exit_code == 1 and "OBS_CONFIG_INVALID" in result.output
    assert not target.exists()


@pytest.mark.parametrize("early", [False, True])
@pytest.mark.parametrize("guidance", [False, True])
def test_options_independent_and_no_required_observation(tmp_path, early, guidance):
    c = research(tmp_path, early=early, guidance=guidance)
    runner, script = session(
        c, [REVISE, CHECK, READY, END], callback=ctests._passing_development_test
    )
    assert isinstance(runner.run(ctests._snapshot()), ctests.PatchProposal)
    assert runner.provider_calls_used == len(script.snapshots) == 3
    assert not c.results
    for snap in script.snapshots:
        assert ("abandon" in actions(snap)) == early
        assert ("You may abandon" in snap.user_prompt) == early
        assert ("checkable H handoff" in snap.user_prompt) == guidance
        assert "checkable H handoff" not in str(snap.system_blocks)
        assert snap.structured_context["research_handoff"] == []


@pytest.mark.parametrize(
    ("early", "intent", "limit"),
    [(False, "investigation", 1), (True, "formal_target", None), (True, "investigation", 0)],
)
def test_unoffered_choice_cannot_be_forged(tmp_path, early, intent, limit):
    c = research(tmp_path, early=early, limit=limit, intent=intent)
    runner, script = session(c, [EARLY, END])
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=END["reason"])
    first, final = script.snapshots
    assert "abandon" not in actions(first)
    assert "unsupported_action" in str(final.system_blocks)
    assert EARLY["reason"] not in str(final.system_blocks)
    assert final.provider_tool == CODE_RESEARCH_FINALIZE_TOOL
    assert "checkable H handoff" not in final.user_prompt


def test_c_options_do_not_create_h_permissions(tmp_path):
    h = research(tmp_path, phase="hypothesis", materials=True)
    client = HScript([EARLY, CONCLUDE])
    runner = HypothesisResearchSession(
        client, CodeResearchLimits(max_turns=2), observation_session=h
    )
    with pytest.raises(ProposalValidationError, match="hypothesis research action"):
        runner.run(htests._snapshot())
    assert len(client.snapshots) == 1 and h.conclusion is None
    for snap in client.snapshots:
        assert "abandon" not in actions(snap)
        assert "checkable H handoff" not in snap.user_prompt


@pytest.mark.parametrize("prior", [[], [REVISE], [REVISE, CHECK]])
def test_choose_to_stop_at_any_revision(tmp_path, prior):
    c = research(tmp_path)
    runner, script = session(
        c,
        [*prior, EARLY],
        callback=ctests._passing_development_test,
        limits=CodeResearchLimits(max_turns=8),
    )
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=EARLY["reason"])
    assert runner.provider_calls_used == len(prior) + 1
    assert all(s.provider_tool["name"] == "code_research_turn" for s in script.snapshots)
    assert c.conclusion is None


@pytest.mark.parametrize(
    "bad",
    [
        {"action": "abandon"},
        EARLY | {"reason": None},
        EARLY | {"reason": " "},
        EARLY | {"reason": " leading"},
        EARLY | {"reason": "x" * 2001},
        EARLY | {"patch": {}},
        EARLY | {"outcome": "abandon"},
        END,
        READY | {"reason": "no"},
    ],
)
def test_invalid_action_does_not_escape_or_echo(tmp_path, bad):
    c = research(tmp_path)
    runner, script = session(c, [bad, EARLY], limits=CodeResearchLimits(max_turns=3))
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=EARLY["reason"])
    assert len(script.snapshots) == 2
    feedback = script.snapshots[1].structured_context["code_research"]["tool_results"][-1]
    assert feedback["ok"] is False and feedback["action"] == "code_research_turn"
    assert EARLY["reason"] not in str(feedback)


def test_evidence_note_and_early_choice_do_not_bypass_exact_veto(tmp_path):
    c = research(tmp_path, materials=True)
    runner, script = session(
        c,
        [
            REVISE,
            TEST,
            {"action": "write_research", "kind": "note", "content": "ready, abandon"},
            READY,
            EARLY,
        ],
        callback=failed,
        limits=CodeResearchLimits(max_turns=6),
    )
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=EARLY["reason"])
    last = script.snapshots[-1].structured_context["code_research"]["tool_results"]
    assert len(script.snapshots) == 5
    assert last[-1]["reason"] == "latest_draft_falsifier_failed"


def test_original_action_and_global_call_caps_apply(tmp_path):
    c = research(tmp_path)
    large = EARLY | {"reason": "x" * 2000}
    runner, _ = session(c, [large], limits=CodeResearchLimits(max_turns=2, max_action_bytes=1000))
    with pytest.raises(ProposalValidationError, match="max_action_bytes"):
        runner.run(ctests._snapshot())
    assert runner.provider_calls_used == 1
    other = research(tmp_path / "fresh")
    limited, client = ctests._run([READY, EARLY], budget=ProviderCallBudget(1))
    limited._observation = other
    with pytest.raises(ProviderCallCapExhausted):
        limited.run(ctests._snapshot())
    assert limited.provider_calls_used == len(client.calls) == 1


def test_action_at_reason_limit_and_original_final_choice(tmp_path):
    c = research(tmp_path)
    reason = "字" * 2000
    runner, _ = session(c, [EARLY | {"reason": reason}], limits=CodeResearchLimits(max_turns=1))
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=reason)
    other = research(tmp_path / "fresh")
    runner, script = session(other, [REVISE, CHECK, END], callback=ctests._passing_development_test)
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=END["reason"])
    assert script.snapshots[-1].provider_tool == CODE_RESEARCH_FINALIZE_TOOL
    assert "You may abandon" not in script.snapshots[-1].user_prompt
    assert "checkable H handoff" not in script.snapshots[-1].user_prompt


def test_abandon_on_last_admission_keeps_both_outcomes(tmp_path, monkeypatch):
    manager = make_campaign(tmp_path, monkeypatch, limit=1, cap=3)
    manager._public_research.early_code_abandon = True
    budget = manager._provider_call_budget

    class Script:
        def call_hypothesis_research_turn(self, snapshot):
            assert budget.used < 2
            budget.consume(request_kind="hypothesis_research_turn")
            if budget.used == 1:
                return {"action": "read_source", "ref": "source-0001"}
            return {
                "action": "finalize_hypothesis",
                "hypothesis": _hypothesis_response(),
                "research_basis": htests._basis("source-0001"),
            }

        def call_code_research_turn(self, snapshot):
            assert "abandon" in actions(snapshot)
            budget.consume(request_kind="code_research_turn")
            return EARLY

    manager._proposal_pipeline.creative = Script()
    result = manager.run()
    assert budget.used == budget.cap == 3
    (step,) = manager._step_history
    assert step.execution_outcome.reason_code == "CODE_RESEARCH_ABANDONED"
    assert manager._public_research.active.closed
    assert not result.completed and not result.conclusion_ref
    assert result.evaluated_rounds == 0
    assert result.last_execution_outcome["reason_code"] == "PROVIDER_CALL_CAP_EXHAUSTED"
