"""Provider-free P6-02/03 checks through the CLI and real problem adapters."""

import json
from base64 import b64decode
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from scion.cli.main import app
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.config import PublicResearchConfig, PublicResearchStop
from scion.observation.controller import compose_public_research
from scion.observation.material_prompt import GUIDE
from scion.observation.session import ACTIONS
from scion.problem.loader import load_problem_adapter
from scion.problem.public_observation import resolve_public_observation_provider
from scion.proposal.engine import CreativeLayer
from scion.proposal.llm.errors import LLMAuthError
from scion.tests import test_cvrp_direct_outer_smoke as cv
from scion.tests import test_warehouse_direct_outer_smoke as wh
from scion.tests.test_public_research_outer import ResearchScript
from scion.tests.test_public_research_sessions import config
from scion.tests.unit.proposal.test_hypothesis_research_session import _basis
from typer.testing import CliRunner

QUESTION = "Which part of the current solver explains the observed behavior?"
H_NOTE = "Scripted observation from the first hypothesis session."
C_NOTE = "Scripted record of the first code session."
ROUNDS = 4


def read_research(ref):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": 1024}


def write_note(body):
    return {"action": "write_research", "kind": "note", "content": body}


@pytest.mark.parametrize("problem", [cv, wh], ids=["cvrp", "warehouse"])
@pytest.mark.parametrize("arm,stage", [("B", "validation"), ("C", "frozen")])
def test_p6_public_context_rejects_heldout_fixture_alias_before_any_dispatch(tmp_path, problem, arm, stage):
    spec = problem._problem_v1()
    adapter = load_problem_adapter(spec)
    workspace = Path(spec.root_dir)
    public_provider = resolve_public_observation_provider(adapter, enabled=True)
    fixture, *_ = public_provider.describe().fixture_paths
    assert (workspace / fixture).is_file()
    settings = config(research_materials_enabled=arm == "C")
    with pytest.raises(PublicResearchStop, match="PUBLIC_CLOSURE_INVALID"):
        compose_public_research(
            configuration=settings, adapter=adapter, problem_spec=adapter.spec,
            split_manifest=SimpleNamespace(**{stage: [fixture]}),
            source_root=workspace, initial_source_root=workspace, output_root=tmp_path / arm,
            code_research_limits=CodeResearchLimits(),
        )


def formal_fixtures(directory, problem):
    source = cv.CONTROLLED_DIR if problem is cv else wh.FIXTURE_DIR
    protocol = yaml.safe_load((source / "protocol.yaml").read_text())
    protocol["screening"].update(
        n_cases_modify=1,
        expand_to_modify=2,
        n_cases_create=1,
        expand_to_create=2,
    )
    # Give the behavior-preserving fixture one screening round, then a fresh H.
    protocol["gates"]["screening"].update(
        min_net_case_score=1.0, max_case_loss_rate=0.0
    )
    protocol["runtime"]["tie_min_runtime_pairs"] = 2
    protocol["validation"].update(n_cases=1, expand_to=1)
    protocol["frozen"]["n_cases"] = 1
    if problem is cv:
        # Use only the repository's synthetic formal fixtures.
        split = {
            stage: [f"controlled/data/synthetic_{stage}_micro_5.vrp"]
            for stage in ("screening", "validation", "frozen")
        }
        split["screening"].append("controlled/data/synthetic_screening_split_6.vrp")
        split["canary"] = protocol["canary"]["cases"]
    else:
        split = yaml.safe_load((source / "split_manifest.yaml").read_text())
        split["screening"].append("data/instance_small_5.json")
    for name, data in (("protocol", protocol), ("split_manifest", split)):
        (directory / f"{name}.yaml").write_text(yaml.safe_dump(data))
    (directory / "seed_ledger.yaml").write_bytes(
        (source / "seed_ledger.yaml").read_bytes()
    )
    return directory


class ArmTurns:
    def __init__(self, problem, arm):
        self.arm = arm
        self.linked = arm == "C-opt-in"
        self.materials = arm == "C" or self.linked
        self.public = arm == "B" or self.materials
        self.script = ResearchScript(
            problem._hypothesis_response(), problem._patch_response(), problem is wh
        )
        self.observations = {}
        self.actions = {}
        self.history = None
        self.h_note_ref = None
        self.c_note_ref = None
        self.h_turns = self._hypothesis()
        self.c_turns = self._code()
        next(self.h_turns)
        next(self.c_turns)

    def _check_context(self, snapshot, phase):
        context = snapshot.structured_context
        actions = {
            schema["properties"]["action"]["enum"][0]
            for schema in snapshot.provider_tool["input_schema"]["oneOf"]
        }
        self.actions[phase] = actions - ACTIONS
        assert (actions & ACTIONS) == (ACTIONS if self.public else set())
        assert "conclude_research" not in actions
        if phase == "hypothesis":
            assert context["research_question"]["current_question"] == QUESTION
        if self.public:
            capability = context["public_observation"]
            assert capability["observation_enabled"] is True
            assert capability["materials_enabled"] == self.materials
            if self.linked and phase == "hypothesis" and capability["research_run"]["formal_stages_used"]:
                assert GUIDE in snapshot.user_prompt
            if phase == "code":
                assert GUIDE not in snapshot.user_prompt
            run = capability["research_run"]
            assert run["run_intent"] == "formal_target"
            assert run["formal_stage_limit"] is None
            assert run["formal_submission_allowed"] is True
            assert run["current_question"] == QUESTION
        else:
            assert {
                "public_observation",
                "research_material_index",
                "research_handoff",
            }.isdisjoint(context)
        return context

    def hypothesis(self, snapshot):
        return self.h_turns.send(self._check_context(snapshot, "hypothesis"))

    def code(self, snapshot):
        return self.c_turns.send(self._check_context(snapshot, "code"))

    def _hypothesis(self):
        context = yield
        if self.public:
            assert (
                context["public_observation"]["research_run"]["formal_stages_used"] == 0
            )
            context = yield self.script.observe(context, "current")
            context = yield from self._read_observation(context, "current")
            note = write_note(H_NOTE)
            if self.linked:
                (measurement,) = [
                    row for row in context["research_material_index"] if row["kind"] == "observation"
                ]
                note["evidence_refs"] = [measurement["ref"]]
            context = yield note
            self.h_note_ref = context["public_observation"]["tool_results"][-1]["ref"]
        ref = next(
            entry["ref"]
            for entry in context["hypothesis_research"]["source_index"]
            if entry["path"] == self.script.hypothesis["target_file"]
        )
        yield {"action": "read_source", "ref": ref}
        payload = {
            "action": "finalize_hypothesis",
            "hypothesis": self.script.hypothesis,
            "research_basis": _basis(ref),
        }
        if self.public:
            payload["handoff_refs"] = [self.h_note_ref]
        context = yield payload

        # The next H sees actual screening history in all arms.
        history = context["hypothesis_research"]["history_index"]
        assert history
        context = yield {"action": "read_history", "ref": history[-1]["ref"]}
        readback = context["hypothesis_research"]["visible_history"]
        assert len(readback) == 1
        self.history = readback[0]
        assert self.history["record"]["experiment_evidence"]["stage"] == "screening"

        if self.public:
            assert (
                context["public_observation"]["research_run"]["formal_stages_used"] == 1
            )
            old = {
                entry["origin_ref"]: entry["ref"]
                for entry in context["research_material_index"]
                if entry["kind"] == "note" and "origin_ref" in entry
            }
            if self.materials:
                if self.linked:
                    entries = {row["ref"]: row for row in context["research_material_index"]}
                    (observed,) = entries[old[self.h_note_ref]]["dependencies"]
                    assert entries[observed]["origin_ref"] == measurement["ref"]
                    context = yield read_research(observed)
                    feedback = context["public_observation"]["tool_results"][-1]
                    assert feedback["complete"] and json.loads(b64decode(feedback["data"]))["data"] == "valid"
                for ref, expected in (
                    (self.h_note_ref, H_NOTE),
                    (self.c_note_ref, C_NOTE),
                ):
                    context = yield read_research(old[ref])
                    result = context["public_observation"]["tool_results"][-1]
                    assert b64decode(result["data"]).decode() == expected
            else:
                assert not old
                context = yield read_research(self.c_note_ref)
                assert (
                    context["public_observation"]["tool_results"][-1]["reason_code"]
                    == "REF_NOT_VISIBLE"
                )
        raise LLMAuthError("Scripted stop after checking the next H")

    def _code(self):
        context = yield
        approved = context["approved_hypothesis"]
        assert approved["hypothesis_text"] == self.script.hypothesis["hypothesis_text"]
        assert approved["target_file"] == self.script.hypothesis["target_file"]
        # The ordinary C path starts from approved H. Public research also
        # projects the exact current question directly in both B and C.
        if self.public:
            assert len(context["research_handoff"]) == 1
            if self.linked:
                (selected,) = [
                    row for row in context["research_material_index"]
                    if row["ref"] in context["research_handoff"]
                ]
                assert "dependencies" not in selected
            context = yield read_research(context["research_handoff"][0])
            assert (
                b64decode(
                    context["public_observation"]["tool_results"][-1]["data"]
                ).decode()
                == H_NOTE
            )
            context = yield write_note(C_NOTE)
            self.c_note_ref = context["public_observation"]["tool_results"][-1]["ref"]
            context = yield self.script.observe(context, "base")
            context = yield from self._read_observation(context, "base")
        for path in self.script.extra_paths:
            yield {"action": "read_source", "path": path}
        context = yield {"action": "revise", "patch": self.script.patch}
        assert context["code_research"]["tool_results"][-1]["ok"] is True
        context = yield {
            "action": "test_patch",
            "falsifier_source": "def test_witness():\n    assert False\n",
        }
        result = context["code_research"]["tool_results"][-1]
        assert (
            result.get("outcome") == "passed"
            and result.get("falsifier_outcome") == "failed"
        ), result
        if self.public:
            context = yield self.script.observe(context, "draft")
            context = yield from self._read_observation(context, "draft")
        context = yield {"action": "ready"}
        assert (
            context["code_research"]["tool_results"][-1]["reason"]
            == "latest_draft_falsifier_failed"
        )

        # A different exact source value has its own test and ready state.
        amended = deepcopy(self.script.patch)
        amended["new_string"] += "\n"
        yield {"action": "revise", "patch": amended}
        context = yield {"action": "test_patch"}
        assert context["code_research"]["tool_results"][-1]["outcome"] == "passed"
        yield {"action": "ready"}
        pytest.fail("a passing tested draft must export immediately from ready")

    def _read_observation(self, context, role):
        result = context["public_observation"]["tool_results"][-1]
        assert result["ok"] is True and result["data"] == "valid", result
        assert result["source_condition"]["role"] == role
        assert (
            result["usage"]["started_subjects"]
            == result["usage"]["started_checkers"]
            == 1
        )
        checker_ref = next(
            (ref for ref in result["output_refs"] if ref.endswith("/checker.result")),
            None,
        )
        assert checker_ref is not None, result
        context = yield read_research(checker_ref)
        readback = context["public_observation"]["tool_results"][-1]
        assert readback["ok"] is True and readback["complete"] is True, readback
        check = json.loads(b64decode(readback["data"]))
        assert check["consistency"] == "pass"
        assert check["feasibility"] == "pass"
        self.observations[role] = check["recomputed_objective"]
        return context


@pytest.mark.parametrize("problem", [cv, wh], ids=["cvrp", "warehouse"])
def test_research_arms_share_formal_path_and_isolate_closed_material(
    tmp_path, monkeypatch, problem
):
    spec = problem._problem_v1()
    spec_path = tmp_path / "problem-v1.yaml"
    spec_path.write_text(
        yaml.safe_dump(spec.model_dump(mode="json", exclude_none=True))
    )
    inputs = formal_fixtures(tmp_path, problem)
    if problem is cv:
        monkeypatch.setenv("SCION_PROBLEM_DATA_ROOT", str(cv.CVRP_DIR))
    question = tmp_path / "question.json"
    question.write_text(json.dumps({"current_question": QUESTION, "observations": []}))
    limits = tmp_path / "limits.json"
    limits.write_text(
        json.dumps(
            asdict(
                CodeResearchLimits(max_turns=18, max_test_calls=2, max_test_files=128)
            )
        )
    )

    all_arms = {}
    for arm in ("B", "C", "A", "A-default", "C-opt-in"):
        turns = ArmTurns(problem, arm)
        output = tmp_path / arm
        args = [
            "run",
            "--mock-llm",
            "--problem",
            str(spec_path),
            "--campaign-dir",
            str(output),
            "--run-intent",
            "formal_target",
            "--rounds",
            str(ROUNDS),
            "--time-limit-sec",
            "1",
            "--protocol",
            str(inputs / "protocol.yaml"),
            "--split",
            str(inputs / "split_manifest.yaml"),
            "--seeds",
            str(inputs / "seed_ledger.yaml"),
            "--research-input",
            str(question),
            "--code-research-limits",
            str(limits),
            "--provider-call-cap",
            "64",
            "--outer-hardwall-sec",
            "180",
        ]
        if arm != "A-default":
            public = (
                config(
                    research_materials_enabled=turns.materials,
                    link_research_notes=turns.linked,
                    group_source_rows=turns.linked,
                    budget=replace(
                        config().budget,
                        max_source_bytes=64 * 1024**2,
                        max_files_per_action=4000,
                        max_storage_bytes=512 * 1024**2,
                    ),
                )
                if turns.public
                else PublicResearchConfig()
            )
            settings = tmp_path / f"{arm}.json"
            public_json = asdict(public)
            if public_json["budget"] is None:
                del public_json["budget"]
            settings.write_text(json.dumps(public_json))
            args += ["--public-research", str(settings)]
        monkeypatch.setattr(
            CreativeLayer,
            "call_hypothesis_research_turn",
            lambda self, snapshot, turns=turns: turns.hypothesis(snapshot),
        )
        monkeypatch.setattr(
            CreativeLayer,
            "call_code_research_turn",
            lambda self, snapshot, turns=turns: turns.code(snapshot),
        )
        monkeypatch.setattr(
            CreativeLayer,
            "call_code_research_finalize",
            lambda *_: pytest.fail("ready must not require another provider call"),
        )
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 20, (arm, result.output, result.exception)
        status = json.loads((output / "status.json").read_bytes())
        terminal = status["run_result"]
        assert terminal["requested_rounds"] == ROUNDS
        assert terminal["evaluated_rounds"] == 1, (arm, terminal)
        assert terminal["protocol_stage_counts"] == {
            "screening": 1,
            "validation": 0,
            "frozen": 0,
        }
        assert status["active_slots"]["max"] == 3
        assert (
            terminal["last_execution_outcome"]["reason_code"]
            == "PROVIDER_CALL_BLOCKED_INFRA"
        )
        assert (output / "public_research").is_dir() == turns.public
        assert status["proposal_runtime"]["provider_calls"]["budget_admitted"] == 0
        assert turns.history is not None
        summary = json.loads((output / "campaign_summary.json").read_bytes())
        evaluated = [step for step in summary["steps"] if step.get("protocol_result")]
        assert len(evaluated) == 1
        assert evaluated[0]["contract_passed"] and evaluated[0]["verification_passed"]
        assert evaluated[0]["decision"] == "continue_explore"
        assert evaluated[0]["protocol_result"]["valid_pairs"] == 1
        all_arms[arm] = turns

    assert all(arm.actions == all_arms["A"].actions for arm in all_arms.values())
    assert all_arms["B"].observations == all_arms["C"].observations == all_arms["C-opt-in"].observations
