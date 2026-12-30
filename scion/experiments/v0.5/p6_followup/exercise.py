"""Provider-free H/C replay through the CLI. Never load any program from a run."""

import argparse
import json
import os
import traceback
from base64 import b64decode
from pathlib import Path

import pytest
import yaml
from p6_boundary import run as base
from p6_boundary import script
from tools.p6_loop_evidence import read, require, same


def table():
    return [
        {"slot": problem + "-" + tag, "problem": problem, "assignment": tag}
        for problem in base.PROBLEMS
        for tag in ("open", "S", "X")
    ]


def config(cases, assignment):
    settings = dict(base.configuration(), compare_inputs=True)
    if assignment != "open":
        settings["followup_input"] = json.dumps(
            cases.instances()[assignment], ensure_ascii=False, allow_nan=False
        )
    return settings


def _code(cases):
    ctx = yield
    (ref,) = ctx["research_handoff"]
    ctx = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}
    page = script._feedback(ctx)
    require(page["complete"] and page["ref"] == ref, "missing handoff")
    note = b64decode(page["data"], validate=True).decode()
    yield from script._install(cases, adoption=f"我采纳来自{ref}的待验判断。{note}")
    ctx = yield script._write(
        "input", json.dumps(cases.instances()["A"], ensure_ascii=False)
    )
    main = script._feedback(ctx)["ref"]
    new = ctx["public_observation"].get("followup_input_ref")
    if new is None:
        # Predetermined open-arm control. Not autonomous discovery.
        new = yield from script._input(cases.instances()["S"])
    ctx = yield {"action": "compare_inputs", "refs": [main, new]}
    require(script._feedback(ctx)["changes"], "no change to study")
    require(
        cases.evaluate(*(yield from script._compare(cases, main, "base")))
        == "supports",
        "no anchor",
    )
    base_score, draft = yield from script._compare(cases, new, "base")
    outcome = cases.evaluate(base_score, draft)
    if outcome == "supports":
        yield {"action": "ready", "decision_note": "后续订单结果与预测一致，保留本稿。"}
        return
    require(outcome == "contradicts", "uncertain")
    ctx = yield script._write("note", cases.REVISION)
    script._feedback(ctx)
    yield from script._install(cases)
    original, revised = yield from script._compare(cases, new, "base")
    require(
        original == base_score and cases.repaired(draft, revised, original), "no repair"
    )
    require(
        cases.evaluate(*(yield from script._compare(cases, main, "base")))
        == "supports",
        "lost anchor",
    )
    yield {"action": "ready"}


def authors(cases):
    def respond(gen):
        next(gen)
        return lambda snap: gen.send(snap.structured_context)

    return respond(script._hypothesis(cases)), respond(_code(cases))


def run_one(folder, row):
    cases = base.cases_for(row["problem"])
    cases.validate()
    problem = base.PROBLEMS[row["problem"]]
    folder.mkdir()
    (folder / "spec.yaml").write_text(
        yaml.safe_dump(problem._problem_v1().model_dump(mode="json", exclude_none=True))
    )
    base.formal_fixtures(folder, problem)
    base.store(
        folder / "input.json", {"current_question": script.QUESTION, "observations": []}
    )
    base.store(folder / "public.json", config(cases, row["assignment"]))
    base.store(folder / "limits.json", base.limits())
    args = base.arguments(folder)
    base.store(folder / "arguments.json", args)
    with pytest.MonkeyPatch.context() as mp:
        if problem is base.cv:
            mp.setenv("SCION_PROBLEM_DATA_ROOT", str(base.cv.CVRP_DIR))
        h, c = authors(cases)
        transport = base._scripted_transport(mp)
        transport("call_hypothesis_research_turn", h)
        transport("call_code_research_turn", c)
        result = base.CliRunner().invoke(base.app, args)
    (folder / "cli.log").write_text(result.output)
    if result.exit_code:
        raise result.exception or RuntimeError("CLI failure")
    terminal = read(folder / "campaign", "campaign_summary.json")["run_result"]
    require(
        terminal["stop_reason"] == "formal_stage_limit_reached"
        and terminal["evaluated_rounds"] == 1,
        "micro-screen missing",
    )
    require(
        (folder / "campaign/followup_input.json").exists()
        == (row["assignment"] != "open"),
        "wrong input allocation",
    )


def run(root):
    require(
        __debug__ and root.is_absolute() and root.resolve() == root,
        "new absolute directory required",
    )
    root.mkdir(mode=0o700)
    base.store(root / "plan.json", table())
    (root / "exercise.py").write_bytes(Path(__file__).read_bytes())
    rows = [dict(row, status="not_run") for row in table()]
    try:
        for row in rows:
            row["status"] = "failed"
            run_one(root / row["slot"], row)
            row["status"] = "completed"
            print(row["slot"], "completed", flush=True)
        require(same(table(), read(root, "plan.json")), "plan drift")
    except BaseException:
        (root / "failure.log").write_text(traceback.format_exc())
        raise
    finally:
        base.store(root / "terminal.json", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    os.umask(0o077)
    run(parser.parse_args().root)
