"""Bounded scripted qualification of both new orders. No model or formal evaluation."""

import json
import os
import sys
from pathlib import Path

from choice_study import HERE, study
from tools.p6_material_reuse import require


def options(kind, text, schema, guide):
    from p6_code_choice.replay import ABANDON, ACTION, GUIDANCE

    regular = kind == "code_research_turn"
    require(text.count(GUIDANCE) == int(regular and guide), "evidence prompt")
    require(text.count(ABANDON) == int(regular), "early choice text")
    choices = [
        s
        for s in schema["oneOf"]
        if s.get("properties", {}).get("action", {}).get("enum") == ["abandon"]
    ]
    require(choices == ([ACTION] if regular else []), "early choice schema")


def actions(ctx, public, case, scores):
    from p6_code_choice import exercise as d4

    hc = d4.hc
    key = case["key"]
    (source,) = [
        e["ref"] for e in ctx["hypothesis_research"]["source_index"] if e["path"] == hc.TARGET[key]
    ]
    hc.feedback((yield {"action": "read_source", "ref": source}), "read_source")
    scores["current"] = yield from d4.observe(public, case, "current")
    selected = d4.originals("observation-000001")
    ctx = yield hc.proposal(key, source) | {"handoff_refs": selected}
    refs = d4.bundle(ctx, selected)
    bodies = []
    for name, ref in zip(selected, refs, strict=True):
        body = yield from hc.fetch(public, ref)
        require(body == (public / name).read_bytes(), "handoff bytes")
        bodies.append(json.loads(body))
    require(d4.objective(*bodies, "current", case) == scores["current"], "baseline")
    scores["base"] = yield from d4.observe(public, case, "base")
    ctx = yield {"action": "abandon", "reason": "测前检查只对照起点，不提交候选。"}
    require(ctx["hypothesis_research"]["turn_index"] == 0, "expected fresh H")
    yield {"action": "conclude_research", "reason": "测前交接完成。"}


def exercise(h, row, replay):
    from p6_code_choice import exercise as d4

    root = h.OFFLINE / "hc" / row["run_ref"]
    campaign = root / "campaign"
    public = campaign / "public_research"
    case = h.cases()[row["pair"]]
    argv = d4.hc.argv_for(row, campaign)
    report, responses = {}, []
    turns = None

    def step(data):
        nonlocal turns
        if not replay:
            h.save(root / f"steps/{len(responses) + 1:02}.json", data)
        ctx = data["context"]
        tool = data["tool"]
        options(tool["name"], data["prompt"], tool["input_schema"], row["guidance"])
        require(
            ctx["public_observation"]["research_run"]["current_question"] == row["question"],
            "question",
        )
        if turns is None:
            turns = actions(ctx, public, case, report)
            answer = next(turns)
        else:
            answer = turns.send(ctx)
        responses.append(answer)
        return answer

    if not replay:
        root.mkdir()
        h.save(root / "argv.json", argv)
        env = {
            k: v
            for k, v in row["environment"].items()
            if k.endswith(("_DATA_ROOT", "_NUM_THREADS"))
        }
        try:
            d4.hc.dispatch(argv, dict(env, TMPDIR=str(root)), root, step)
        finally:
            h.save(root / "responses.json", responses)
        return
    require(h.read(root / "argv.json") == argv, "argv drift")
    for path in sorted((root / "steps").glob("*.json")):
        step(h.read(path))
    require(responses == h.read(root / "responses.json"), "script drift")
    state = h.read(campaign / "status.json")
    summary = h.read(campaign / "campaign_summary.json")
    first, second = summary["steps"]
    usage = h.read(public / "session-000003-index.json")["usage"]
    require(
        first["contract_passed"]
        and first["execution_outcome"]["reason_code"] == "CODE_RESEARCH_ABANDONED"
        and second["execution_outcome"]["reason_code"] == "RESEARCH_CONCLUDED"
        and state["run_result"] == summary["run_result"]
        and state["run_result"]["evaluated_rounds"]
        == state["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and usage["started_subjects"] == usage["started_checkers"] == 2
        and usage["started_analyses"] == 0
        and not (public / "material_failure.json").exists()
        and not list((campaign / "llm_traces").glob("*.json"))
        and not list((campaign / "metrics").glob("*.json")),
        "wrong terminal",
    )
    for role, directory in zip(
        ("current", "base"), sorted(public.glob("observation-*")), strict=True
    ):
        item = d4.measure(public, directory, case)
        require(
            item["condition"] == d4.condition(role)
            and item["current"]
            and item["main_settings"]
            and item["same_config"]
            and item["independent_check"]
            and item["objective"] == report[role]
            and not item["changed"],
            "runtime conditions",
        )
    return dict(report, usage=usage, turns=len(responses))


def verify(h):
    rows = {r["run_ref"]: exercise(h, r, True) for r in h.plan()["sequential_runs"]}
    return {
        "status": "passed",
        "subjects": 8,
        "checkers": 8,
        "provider_calls": 0,
        "formal_stages": 0,
        "rows": rows,
    }


def exposure(h, after):
    import preview

    data = preview.exposure(after)
    if not after:
        from p6_focus_live import exposure_check as check

        panel = check.history.sealed_reader().evaluator()
        reader = panel.normalize_module()
        prior = h.base.STUDIES / "v05-p6-handoff-sol62-20261214"
        paths = list(prior.glob("runs/slot-*/public_research/materials/*.input"))
        assert (
            len(paths) == 4
            and h.read(prior / "operator/execution/batch-terminal.json")["started"] == 4
        )
        keys = panel.keys_for_paths(paths, reader)
        for k, case in h.cases().items():
            path = h.fixture(k) / "tree" / h.base.FIXTURES[case["problem"]]
            current = panel.keys_for_paths([path], reader)
            require(keys and current and keys.isdisjoint(current), "handoff overlap")
        data["handoff_inputs"] = len(paths)
    h.save(h.PRIVATE / ("postrun-exposure.json" if after else "preflight-exposure.json"), data)
    print(data["groups"], len(data["unrecognized"]))
    require(not any(data["matches"].values()) and not data["unrecognized"], "exposure")


def main(h, command):
    import preview

    assert Path(sys.modules["scion.cli.main"].__file__).is_relative_to(h.SOURCE)
    os.chdir(h.SOURCE)
    if command == "first":
        for row in h.plan()["sequential_runs"]:
            preview.exercise.run(row, preview.HOME / row["run_ref"])
        h.save(preview.HOME / "passed.json", preview.verify())
    elif command in ("before", "after"):
        exposure(h, command == "after")
    elif command == "hc":
        home = h.OFFLINE / "hc"
        home.mkdir()
        (home / "qualify.py").write_bytes((HERE / "qualify.py").read_bytes())
        for row in h.plan()["sequential_runs"]:
            exercise(h, row, False)
            exercise(h, row, True)
            print(row["run_ref"], "passed", flush=True)
        h.save(home / "passed.json", verify(h))
    elif command == "check":
        require(h.read(h.OFFLINE / "hc/passed.json") == verify(h), "HC drift")
        require(h.read(preview.HOME / "passed.json") == preview.verify(), "initial view drift")
    else:
        raise SystemExit("first | before | hc | check | after")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("pass exactly one command with assertions enabled")
    os.umask(0o077)
    with study() as selected:
        main(selected, sys.argv[1])
