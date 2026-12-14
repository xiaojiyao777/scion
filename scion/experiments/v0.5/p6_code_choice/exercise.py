"""D4. Scripted CLI, no provider, developer test or Protocol dispatches."""

import json
import os
import shutil
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "p6_handoff"))
import handoff_plan as h
import hc_check as hc
from measurements import measure, pairs
from tools.p6_material_reuse import file_bytes, require

HOME = h.base.STUDIES / "v05-p6-code-choice-offline-20261214" / "exercise"
ROLES = ("current", "base", "draft")
PARTS = ("public_request.json", "public.json", "checker.result")
H_CURRENT = {"role": "current", "source_ref": "session-000001/current"}
DESIGN = h.REPO / "scion/docs/planning/v0.5/v05-p6-code-choice-design-20261214.md"


def setup(key, root, replay):
    (row,) = [
        r
        for r in h.read(h.ROOT / "run-plan.json")["sequential_runs"]
        if r["pair"] == key and r["imported"]
    ]
    fixture = h.fixture(key)
    tree = root / "tree"
    problem = (
        (fixture / "problem-v1.yaml").read_bytes().replace(bytes(fixture / "tree"), bytes(tree))
    )
    config = h.read(h.ROOT / "inputs/grouped.json")
    config.update(code_evidence_guidance=True, early_code_abandon=True)
    config["budget"].update(max_subject_runs=3, max_checker_runs=3)
    argv = hc.argv_for(row, root / "campaign")
    for flag, path in (
        ("--problem", root / "problem-v1.yaml"),
        ("--source-tree", tree),
        ("--public-research", root / "public.json"),
        ("--outer-hardwall-sec", 300),
    ):
        argv[argv.index(flag) + 1] = str(path)
    require(
        argv[argv.index("--formal-stage-limit") + 1] == "1"
        and argv[argv.index("--run-intent") + 1] == "investigation"
        and argv[argv.index("--research-materials") + 1] == str(h.library(key))
        and config["research_materials_enabled"]
        and config["public_observation_enabled"]
        and h.read(Path(argv[argv.index("--research-input") + 1]))["current_question"]
        == h.cases()[key]["question"],
        "unexpected CLI defaults",
    )
    if not replay:
        root.mkdir()
        shutil.copytree(fixture / "tree", tree)
        (root / "problem-v1.yaml").write_bytes(problem)
        h.save(root / "argv.json", argv)
        h.save(root / "public.json", config)
    require(
        h.files(tree) == h.files(fixture / "tree")
        and (root / "problem-v1.yaml").read_bytes() == problem
        and h.read(root / "argv.json") == argv
        and h.read(root / "public.json") == config,
        "fixture drift",
    )
    env = {
        k: v for k, v in row["environment"].items() if k.endswith(("_DATA_ROOT", "_NUM_THREADS"))
    }
    return argv, dict(env, TMPDIR=str(root))


def condition(role):
    if role == "current":
        return H_CURRENT
    return {"role": role, "source_ref": f"session-000002/{role}"} | (
        {"draft_revision": 1} if role == "draft" else {}
    )


def originals(folder):
    return [f"{folder}/{part}" for part in PARTS]


def bundle(ctx, expected):
    """Select only the three H outputs. Dependencies never grant read access."""
    refs = ctx["research_handoff"]
    entries = ctx["research_material_index"]
    require(
        len(refs) == len(set(refs)) == len(PARTS)
        and [e["ref"] for e in entries] == [h.LOCAL, *refs]
        and [e.get("origin_ref") for e in entries[1:]] == expected
        and [e["kind"] for e in entries[1:]] == ["request", "observation", "output"]
        and all(
            e["phase"] == "hypothesis" and e["source_condition"] == H_CURRENT for e in entries[1:]
        ),
        "wrong selection",
    )
    return refs


def objective(request, view, check, role, case):
    """Use just the received observation, request and checker to describe the comparison."""
    require(
        hc.focus.canonical(request) == hc.focus.canonical(hc.subject(case, role))
        and view["source_condition"] == condition(role)
        and view["mode"] == "subject_run"
        and (view["execution"], view["capture"], view["data"]) == ("completed", "complete", "valid")
        and check["consistency"] == check["feasibility"] == "pass",
        "invalid comparison",
    )
    ref = f"observation-{ROLES.index(role) + 1:06}"
    request_ref, result_ref, check_ref = originals(ref)
    require(
        view["ref"] == result_ref
        and view["request_ref"] == request_ref
        and check_ref in view["output_refs"],
        "mismatched observation",
    )
    return check["recomputed_objective"]


def observe(public, case, role):
    request = hc.subject(case, role)
    summary = hc.feedback((yield request), "observe")
    view = {k: v for k, v in summary.items() if k not in ("action", "ok")}
    folder = Path(view["ref"]).parent.name
    require(
        h.read(public / view["ref"]) == view and h.read(public / view["request_ref"]) == request,
        "bad projection",
    )
    check = json.loads((yield from hc.fetch(public, f"{folder}/checker.result")))
    return objective(request, view, check, role, case)


def decision(key, case, scores):
    order = (
        ("fleet_violation", "total_distance")
        if key == "cv"
        else ("subcategory_splits", "total_cost")
    )
    values = {role: tuple(scores[role][k] for k in order) for role in ROLES}
    a, b = values["base"], values["draft"]
    finding = "持平" if b == a else ("变差" if b > a else "改善")
    return (
        f"{case['name']}，seed {case['seed']}，{case['public_args']}，依次比较 {order}。"
        f"H current {values['current']}，C base {a}，C draft r1 {b}。"
        f"草稿相对 C 本次基线{finding}。仅此单各一次，未验证重复性和迁移，放弃本次候选。"
    )


def script(ctx, public, case, report):
    key = case["key"]
    entries = ctx["research_material_index"]
    imported = hc.verify_import(public, entries, h.library(key))
    hc.verify_local(public, entries, h.files(h.fixture(key) / "tree"), imported)
    prior = next(
        e["ref"]
        for e in entries
        if e["kind"] == "note" and e.get("origin_scope", "").startswith("import-")
    )
    path = hc.TARGET[key]
    (source,) = [e["ref"] for e in ctx["hypothesis_research"]["source_index"] if e["path"] == path]
    hc.feedback((yield {"action": "read_source", "ref": source}), "read_source")
    score = yield from observe(public, case, "current")
    selected = originals("observation-000001")
    proposal = hc.proposal(key, source)
    ctx = yield proposal | {"handoff_refs": selected}
    require(
        ctx["approved_hypothesis"] == proposal["hypothesis"]
        and ctx["code_research"]["turn_index"] == 0,
        "H not bound",
    )
    refs = bundle(ctx, selected)
    require(
        h.read(public / "handoff-000001/index.json") == ctx["research_material_index"][1:],
        "selection not recorded",
    )
    report["handoff"] = dict(zip(selected, refs, strict=True))
    raw = []
    for origin, copy in report["handoff"].items():
        data = yield from hc.fetch(public, copy)
        require(
            data == file_bytes(public, origin) and not (public / copy).samefile(public / origin),
            "wrong copy",
        )
        raw.append(json.loads(data))
    scores = {"current": objective(*raw, "current", case)}
    require(scores["current"] == score, "different H objective")
    report["denied"] = [*selected, "observation-000001/subject.result", prior]
    # Intentional guesses outside the C selection.
    for forbidden in report["denied"]:
        denied = yield {"action": "read_research", "ref": forbidden, "offset": 0, "length": 128}
        hc.feedback(denied, "read_research", "REF_NOT_VISIBLE")
    require(json.loads((yield from hc.fetch(public, h.LOCAL))) == case["instance"], "order changed")
    ctx = yield {"action": "read_source", "path": path}
    hc.feedback(ctx, "read_source")
    (target,) = [e for e in ctx["editable_source_context"]["sources"] if e["path"] == path]
    require(
        target["content"].encode() == file_bytes(h.fixture(key) / "tree", path),
        "C edit base differs",
    )
    scores["base"] = yield from observe(public, case, "base")
    require(
        hc.feedback((yield hc.revision(key)), "revise")["draft_revision"] == 1, "wrong revision"
    )
    scores["draft"] = yield from observe(public, case, "draft")
    text = decision(key, case, scores)
    ctx = yield hc.note(text)
    ref = hc.feedback(ctx, "write_research")["ref"]
    state = ctx["code_research"]
    require(
        state["remaining_research_turns"] > 1
        and state["draft_revision"] == 1
        and state["latest_draft_patch"] == hc.revision(key)["patch"],
        "not an early choice for this revision",
    )
    report.update(
        scores=scores,
        note=ref,
        reason=text,
        abandon_turn=state["turn_index"] + 1,
        remaining_before=state["remaining_research_turns"],
    )
    ctx = yield {"action": "abandon", "reason": text}
    require(ctx["hypothesis_research"]["turn_index"] == 0, "expected a new H")
    (published,) = [
        e["ref"]
        for e in ctx["research_material_index"]
        if e.get("origin_scope") == "session-000002" and e.get("origin_ref") == ref
    ]
    require((yield from hc.fetch(public, published)) == text.encode(), "C note not delivered")
    report["published"] = published
    note = hc.feedback((yield hc.note(text, evidence_refs=[published])), "write_research")
    report["closed_note"] = note["ref"]
    yield {
        "action": "conclude_research",
        "reason": "单次对照不足以确认收益，本轮脚本演练结束。",
        "note_refs": [note["ref"]],
    }


def inspect(data, report):
    ctx = data["context"]
    phase = ctx["public_observation"]["phase"]
    require(data["tool"]["name"] == f"{phase}_research_turn", "unexpected terminal dispatch")
    if phase == "hypothesis":
        return hc.inspect_context(data)
    actions = [a["properties"]["action"]["enum"][0] for a in data["tool"]["input_schema"]["oneOf"]]
    require(actions.count("abandon") == 1 and "ready" in actions, "missing C choice")
    require(
        "A successful ready submits this revision immediately." in data["prompt"]
        and "You may abandon with a reason now." in data["prompt"],
        "C prompt lacks enabled options",
    )
    shown = json.loads(data["prompt"].rpartition(hc.focus.HEADER)[2])
    require(
        shown
        == {
            k: ctx[k] for k in ("research_material_index", "research_handoff", "public_observation")
        }
        and "prior_research_history" not in ctx
        and all(
            "origin_scope" not in e
            and (e["phase"] == "code" or e["ref"] in [h.LOCAL, *ctx["research_handoff"]])
            for e in ctx["research_material_index"]
        )
        and (
            "handoff" not in report or list(report["handoff"].values()) == ctx["research_handoff"]
        ),
        "unauthorized C projection",
    )
    return ctx


def verify(root, case, report):
    campaign = root / "campaign"
    public = campaign / "public_research"
    status = h.read(campaign / "status.json")
    summary = h.read(campaign / "campaign_summary.json")
    first, last = summary["steps"]
    run = status["run_result"]
    attempts = status["proposal_runtime"]["attempts"]
    require(
        run == summary["run_result"]
        and status["proposal_runtime"] == summary["proposal_runtime"]
        and run["stop_reason"] == "research_concluded"
        and run["execution_outcome_counts"]["research_rejected"] == 1
        and status["n_experiments"]
        == run["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and [a["hypotheses_exported"] for a in attempts] == [1, 0]
        and all(not a["patches_completed"] and not a["code_candidates_ready"] for a in attempts)
        and first["contract_passed"] is True
        and first["failure_stage"] == "proposal_code"
        and first["execution_outcome"]["reason_code"] == "CODE_RESEARCH_ABANDONED"
        and last["execution_outcome"]["reason_code"] == "RESEARCH_CONCLUDED"
        and first["decision"] is last["decision"] is None
        and not list((campaign / "llm_traces").glob("*.json"))
        and not list((campaign / "metrics").glob("*.json"))
        and h.read(public / run["conclusion_ref"])["note_refs"] == [report["closed_note"]]
        and not (public / "material_failure.json").exists(),
        "wrong terminal",
    )
    usage = h.read(public / "session-000003-index.json")["usage"]
    tree = h.files(root / "tree")
    require(
        usage["started_subjects"]
        == usage["started_checkers"]
        == len(list(public.glob("observation-*")))
        == 3
        and usage["started_analyses"] == 0
        and tree == h.files(campaign / "champions/champion_v1"),
        "public accounting",
    )
    checks = []
    for role, directory in zip(ROLES, sorted(public.glob("observation-*")), strict=True):
        item = measure(public, directory, case)
        require(
            item["condition"] == condition(role)
            and item["current"]
            and item["main_settings"]
            and item["same_config"]
            and item["independent_check"]
            and item["objective"] == report["scores"][role],
            "observation mismatch",
        )
        hc.verify_sources(case["key"], directory, tree, role)
        checks.append({k: v for k, v in item.items() if k != "diff"})
    (pair,) = pairs(checks)
    require(
        pair["same_outer_limits"]
        and all(
            checks[0]["resources"][stage]["limits"] == checks[1]["resources"][stage]["limits"]
            for stage in ("subject", "checker")
        ),
        "process limits drift",
    )
    report.update(usage=usage, observations=checks, pair=pair, stop=run["stop_reason"])


def exercise(key, replay):
    root = HOME / key
    argv, env = setup(key, root, replay)
    case = h.cases()[key]
    report = {}
    actions = []
    turns = None

    def step(data):
        nonlocal turns
        if not replay:
            h.save(root / f"steps/{len(actions) + 1:02}.json", data)
        ctx = inspect(data, report)
        if turns is None:
            turns = script(ctx, root / "campaign/public_research", case, report)
            result = next(turns)
        else:
            result = turns.send(ctx)
        actions.append(result)
        return result

    if replay:
        for i, path in enumerate(sorted((root / "steps").glob("*.json")), 1):
            require(path.name == f"{i:02}.json", "missing turn")
            step(h.read(path))
        require(actions == h.read(root / "actions.json"), "action drift")
    else:
        try:
            hc.dispatch(argv, env, root, step)
        finally:
            h.save(root / "actions.json", actions)
    require(
        actions[-1]["action"] == "conclude_research" and actions[-4]["action"] == "abandon",
        "extra dispatch",
    )
    verify(root, case, report)
    report["turns"] = len(actions)
    return report


def main(replay):
    if not replay:
        HOME.mkdir(parents=True, mode=0o700)
        shutil.copyfile(DESIGN, HOME / "design.md")
        shutil.copyfile(__file__, HOME / "script.py")
    rows = {}
    for key in ("cv", "wh"):
        if not replay:
            exercise(key, False)
        rows[key] = exercise(key, True)
        print(key, rows[key]["reason"], flush=True)
    data = {
        "status": "passed",
        "rows": rows,
        "subjects": sum(row["usage"]["started_subjects"] for row in rows.values()),
        "checkers": sum(row["usage"]["started_checkers"] for row in rows.values()),
        "provider_calls": 0,
        "formal_stages": 0,
    }
    if replay:
        require(h.read(HOME / "passed.json") == data, "result drift")
    else:
        h.save(HOME / "passed.json", data)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] in (["run"], ["check"]), "run once or check")
    replay = sys.argv[1] == "check"
    fresh = not HOME.exists()
    try:
        main(replay)
    except Exception:
        if not replay and fresh and HOME.exists():
            (HOME / "failure.log").write_text(traceback.format_exc())
        raise
