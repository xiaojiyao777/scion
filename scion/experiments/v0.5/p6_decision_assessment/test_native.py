"""Transport-scripted rehearsal only. Solver, checker and proposal records are real."""

import json

import pytest
import yaml
from p6_decision_offline.test_formal_rehearsal import (
    C_NOTE,
    P5,
    QUESTION,
    CliRunner,
    Rehearsal,
    _scripted_transport,
    app,
    cv,
    formal_fixtures,
    prepare,
    wh,
    write_note,
)

from p6_decision_assessment.calibration import PLAN, example
from p6_decision_assessment.native import extract, timeline


class ChoiceScript(Rehearsal):
    def __init__(self, problem, arm, paired):
        self.paired = paired
        super().__init__(problem, arm)

    def _code(self):
        yield
        for name in self.script.extra_paths:
            yield {"action": "read_source", "path": name}
        yield {"action": "revise", "patch": self.script.patch}
        ctx = yield write_note(C_NOTE if self.paired else PLAN)
        self.c_note_ref = ctx["public_observation"]["tool_results"][-1]["ref"]
        ctx = yield {
            "action": "test_patch",
            **({"decision_note": PLAN} if self.paired else {}),
        }
        assert ctx["code_research"]["tool_results"][-1]["outcome"] == "passed"
        if self.paired:
            req = self.script.observe(ctx, "draft" if self.script.warehouse else "base")
            req.update(mode="compare_sources", first_role=req.pop("source_role"))
            ctx = yield req
            result = ctx["public_observation"]["tool_results"][-1]
            assert result["ok"], result
            receipts = [run["readback"] for run in result["runs"]]
        else:
            receipts = []
            for role in ("base", "draft"):
                ctx = yield {**self.script.observe(ctx, role), "read_checker": True}
                receipts.append(ctx["public_observation"]["tool_results"][-1])
        a, b = [json.loads(r["text"])["recomputed_objective"] for r in receipts]
        assert a == b
        rationale = f"本例两侧目标都为 {a}，未发现意外变化，按原计划保留。"
        yield {
            "action": "ready",
            **({"decision_note": rationale} if self.paired else {}),
        }
        pytest.fail("Expected the tested version to be exported immediately.")


@pytest.mark.parametrize("paired", [False, True], ids=["legacy", "paired"])
@pytest.mark.parametrize("problem,key", [(cv, "cvrp"), (wh, "warehouse")])
def test_originals(tmp_path, monkeypatch, problem, key, paired):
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
    arm = "B"
    row = next(
        r
        for r in ledger["runs"]
        if r["arm"] == arm and r["stratum"] == key + "/diagnostic"
    )
    budget = row["budget"]
    config = tmp_path / (arm + ".json")
    limits = tmp_path / "limits.json"
    options = json.loads((P5 / "config/code-research-limits.json").read_text())
    if paired:
        options["max_decision_note_chars"] = 400
        settings[row["run_ref"]]["paired_observations"] = True
    limits.write_text(json.dumps(options))
    config.write_text(json.dumps(settings[row["run_ref"]]))
    turns = ChoiceScript(problem, arm, paired)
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
        str(limits),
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
    report = example(out)
    assert (
        report["formal_status"]["verification_passed"]
        and report["formal_status"]["screened"]
    )
    assert "formal_status" not in report["example_votes"]
    assert report["result"]["slots"]["results"] == {"demo": "supported"}
    assert report["result"]["pairs"]["assigned"] == 0
    log = timeline(out)
    c = [t for t in log.turns.values() if t.phase == "code"]
    if paired:
        runs = c[-1].public_delta[0]["runs"]
        for record, field, value in (
            (runs[1], "match_ref", "wrong"),
            (runs[0]["readback"], "text", "corrupt"),
            (runs[1]["readback"], "complete", False),
            (runs[0]["readback"], "data", "!"),
            (c[-1].public_delta[0], "reason_code", "PAIR_INCOMPLETE"),
            (c[-2].response, "seed", 0),
            (c[-3].response, "decision_note", "afterward"),
        ):
            with monkeypatch.context() as m:
                m.setitem(record, field, value)
                with pytest.raises(ValueError):
                    extract(log, "demo")
    c[-1].state["draft_revision"] = 2
    with pytest.raises(ValueError):
        extract(log, "demo")
