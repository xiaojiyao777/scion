"""Scripted transport, native proposal traces, isolated formal screening. No provider."""

import json
from base64 import b64decode
from copy import deepcopy

import pytest
import yaml
from p6_decision_offline.matrix import P5, prepare
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from scion.proposal.llm.client import LLMClient
from scion.proposal.llm.errors import LLMAuthError
from scion.tests.test_p6_research_arms import (
    C_NOTE,
    H_NOTE,
    QUESTION,
    ArmTurns,
    cv,
    formal_fixtures,
    read_research,
    wh,
    write_note,
)
from tools.p6_cross_role import sessions
from tools.p6_judgment_evidence import _deliver, timeline
from tools.p6_loop_evidence import measure
from typer.testing import CliRunner


class Rehearsal(ArmTurns):
    stopping = False
    pending = None

    def hypothesis(self, snapshot):
        if self.stopping:
            raise LLMAuthError("End of scripted rehearsal")
        if self.pending:
            feedback = self._check_context(snapshot, "hypothesis")[
                "public_observation"
            ]["tool_results"][-1]
            assert feedback["ok"]
            if feedback["action"] == "read_research":
                assert feedback["complete"]
                return {
                    "action": "write_research",
                    "kind": "input",
                    "content": b64decode(feedback["data"]).decode(),
                }
            assert feedback["kind"] == "input"
            request, self.pending = self.pending, None
            return dict(request, input_ref=feedback["ref"])
        try:
            request = super().hypothesis(snapshot)
        except LLMAuthError as exc:
            # Submit the final snapshot to the scripted transport so its last
            # read counts as delivered. Stop on the following request.
            assert str(exc) == "Scripted stop after checking the next H"
            self.stopping = True
            return {
                "action": "read_history",
                "ref": snapshot.structured_context["hypothesis_research"][
                    "history_index"
                ][-1]["ref"],
            }
        if request["action"] == "observe" and self.script.warehouse:
            # Exercise H's own input and a renamed C copy, as well as shared fixtures.
            self.pending = request
            return dict(read_research(request["input_ref"]), length=65536)
        if request["action"] == "write_research":
            request["read_note"] = True
        if self.public and request["action"] == "finalize_hypothesis":
            request["handoff_observations"] = [
                r["ref"]
                for r in snapshot.structured_context["research_material_index"]
                if r["kind"] == "observation"
            ]
        return request

    def _code(self):
        if not self.public:
            yield from super()._code()
            return
        ctx = yield
        rows = {
            r["kind"]: r["ref"]
            for r in ctx["research_material_index"]
            if r["ref"] in ctx["research_handoff"]
        }
        assert set(rows) == {"observation", "request", "output", "note"} | (
            {"input"} if self.script.warehouse else set()
        )
        ctx = yield read_research(rows["note"])
        assert (
            b64decode(ctx["public_observation"]["tool_results"][-1]["data"]).decode()
            == H_NOTE
        )
        ctx = yield {
            "action": "read_research",
            "handoff_observation": rows["observation"],
        }
        pages = ctx["public_observation"]["tool_results"][-1]["pages"]
        assert [p["ref"] for p in pages] == [
            rows[k] for k in ("observation", "request", "output")
        ]
        assert all(p["text"].encode() == b64decode(p["data"]) for p in pages)
        ctx = yield {**write_note(C_NOTE), "read_note": True}
        received = ctx["public_observation"]["tool_results"][-1]
        assert received["text"] == C_NOTE
        self.c_note_ref = received["ref"]
        for role in ("base", "draft"):
            if role == "draft":
                for name in self.script.extra_paths:
                    yield {"action": "read_source", "path": name}
                yield {"action": "revise", "patch": self.script.patch}
                ctx = yield {
                    "action": "test_patch",
                    "falsifier_source": "def test_witness():\n    assert False\n",
                }
                assert (
                    ctx["code_research"]["tool_results"][-1]["falsifier_outcome"]
                    == "failed"
                )
            ctx = yield {
                "action": "observe",
                "mode": "subject_run",
                "source_role": role,
                "match_ref": rows["observation"],
                "read_checker": True,
            }
            receipt = ctx["public_observation"]["tool_results"][-1]
            assert receipt["via"] == "read_checker"
            self.observations[role] = json.loads(receipt["text"])[
                "recomputed_objective"
            ]
        ctx = yield {"action": "ready"}
        assert (
            ctx["code_research"]["tool_results"][-1]["reason"]
            == "latest_draft_falsifier_failed"
        )
        patch = deepcopy(self.script.patch)
        patch["new_string"] += "\n"
        yield {"action": "revise", "patch": patch}
        ctx = yield {"action": "test_patch"}
        assert ctx["code_research"]["tool_results"][-1]["outcome"] == "passed"
        yield {"action": "ready"}
        pytest.fail("ready should have exported immediately")


def _scripted_transport(monkeypatch):
    monkeypatch.setenv("SCION_MODEL", "offline-script")
    monkeypatch.setenv("SCION_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("SCION_API_KEY", "offline")
    replies = []

    def respond(self, *args, **kwargs):
        assert len(replies) == 1
        return replies.pop()

    monkeypatch.setattr(LLMClient, "_tool_call_once", respond)

    def wrap(name, script):
        original = getattr(CreativeLayer, name)

        def call(self, snapshot):
            replies.append(script(snapshot))
            return original(self, snapshot)

        monkeypatch.setattr(CreativeLayer, name, call)

    return wrap


def _audit(output):
    log = timeline(output)
    measures = [
        measure(log, t.number)
        for t in log.turns.values()
        if t.response.get("mode") == "subject_run"
    ]
    assert [m.role for m in measures] == ["current", "base", "draft"]
    assert all(
        m.receipt
        and m.budgets == measures[0].budgets
        and m.condition == measures[0].condition
        for m in measures
    )
    notes = [t for t in log.turns.values() if t.response.get("read_note")]
    assert [t.phase for t in notes] == ["hypothesis", "code"]
    for t in notes:
        assert log.receipt(t, log.after(t).public_delta[0]["ref"]) == t.number + 1
    (group,) = [t for t in log.turns.values() if "handoff_observation" in t.response]
    pages = log.after(group).public_delta[0]["pages"]
    assert len(pages) == 3 and all(
        log.receipt(group, p["ref"]) == group.number + 1 for p in pages
    )
    assert group.number + 1 < measures[1].turn.number
    (session,) = list(sessions(log))
    assert session["gaps"] == [] and session["last_revision"] == 2
    (pair,) = session["pairs"]
    assert pair["revision"] == 1 and all(
        pair[k]
        for k in (
            "same_input",
            "same_settings",
            "same_limits",
            "same_environment",
            "read_before_run",
            "both_by_boundary",
        )
    )
    # False positives must leave the whole group uncredited, including its first page.
    for fault in ("input", "exhausted", "wrong_charge", "last_page"):
        before, after = deepcopy((group, log.after(group)))
        log.delivered.clear()
        if fault == "input":
            for t in (before, after):
                t.index[measures[1].request["input_ref"]].update(
                    origin_scope="history", availability="unavailable"
                )
        elif fault == "exhausted":
            before.remaining_actions = after.remaining_actions = 0
        elif fault == "wrong_charge":
            after.remaining_actions = before.remaining_actions - 2
        else:
            after.public_delta[0]["pages"][-1]["data"] = "!"
        with pytest.raises(ValueError):
            _deliver(log, {}, after, before)
        assert log.delivered == {}


@pytest.mark.parametrize("problem,key", [(cv, "cvrp"), (wh, "warehouse")])
def test_real_screening(tmp_path, monkeypatch, problem, key):
    spec = tmp_path / "spec.yaml"
    spec.write_text(
        yaml.safe_dump(problem._problem_v1().model_dump(mode="json", exclude_none=True))
    )
    inputs = formal_fixtures(tmp_path, problem)
    if problem is cv:
        monkeypatch.setenv("SCION_PROBLEM_DATA_ROOT", str(cv.CVRP_DIR))
    question = tmp_path / "question.json"
    question.write_text(json.dumps({"current_question": QUESTION, "observations": []}))
    _, ledger, settings = prepare()
    results = {}
    for arm in "BCA":
        row = next(
            r
            for r in ledger["runs"]
            if r["arm"] == arm and r["stratum"] == key + "/diagnostic"
        )
        budget = row["budget"]
        config = tmp_path / (arm + ".json")
        config.write_text(json.dumps(settings[row["run_ref"]]))
        turns = Rehearsal(problem, arm)
        out = tmp_path / arm
        args = [
            "run",
            "--isolate-formal",
            "--problem",
            str(spec),
            "--campaign-dir",
            str(out),
            "--run-intent",
            row["run_intent"],
            "--rounds",
            str(budget["formal_evaluated_rounds"]),
            "--time-limit-sec",
            str(budget["per_solve_seconds"]),
            "--protocol",
            str(inputs / "protocol.yaml"),
            "--split",
            str(inputs / "split_manifest.yaml"),
            "--seeds",
            str(inputs / "seed_ledger.yaml"),
            "--research-input",
            str(question),
            "--code-research-limits",
            str(P5 / "config/code-research-limits.json"),
            "--provider-call-cap",
            str(budget["physical_calls"]),
            "--outer-hardwall-sec",
            str(budget["outer_wall_seconds"]),
            "--public-research",
            str(config),
        ]
        with monkeypatch.context() as m:
            wrap = _scripted_transport(m)
            wrap("call_hypothesis_research_turn", turns.hypothesis)
            wrap("call_code_research_turn", turns.code)
            result = CliRunner().invoke(app, args)
        assert result.exit_code == 20 and turns.stopping, (
            arm,
            result.output,
            result.exception,
        )
        status = json.loads((out / "status.json").read_bytes())
        terminal = status["run_result"]
        assert terminal["requested_rounds"] == 4
        assert terminal["evaluated_rounds"] == 1
        assert terminal["protocol_stage_counts"] == {
            "screening": 1,
            "validation": 0,
            "frozen": 0,
        }
        assert (
            terminal["last_execution_outcome"]["reason_code"]
            == "PROVIDER_CALL_BLOCKED_INFRA"
        )
        assert turns.history is not None
        steps = json.loads((out / "campaign_summary.json").read_bytes())["steps"]
        (step,) = [s for s in steps if s.get("protocol_result")]
        assert step["contract_passed"] and step["verification_passed"]
        assert (
            step["decision"] == "continue_explore"
            and step["protocol_result"]["valid_pairs"] == 1
        )
        assert (out / "public_research").is_dir() == turns.public
        if turns.public:
            _audit(out)
        results[arm] = turns
    assert results["A"].actions == results["B"].actions == results["C"].actions
    assert results["B"].observations == results["C"].observations
