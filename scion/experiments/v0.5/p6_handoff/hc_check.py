"""Offline scripted H/C turns through the CLI. Only public observations can run."""

import json
import os
import shutil
import sys
import traceback
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from handoff_plan import (
    LOCAL,
    OFFLINE,
    ORIGINS,
    PRIOR,
    PROBLEMS,
    base,
    files,
    original,
    read,
    save,
)
from p6_focus_live.exercise import argv_for, focus, verify_import, verify_local
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from scion.runtime.pool_manager import read_registry
from tools.p6_material_reuse import file_bytes, require
from typer.testing import CliRunner

HOME = OFFLINE / "hc"
TARGET = {"cv": "policies/baseline_modules/scheduler.py", "wh": "operators/destroy_rebuild.py"}
CHANGE = {
    "cv": (
        '("random", _random_removal),\n            ("worst", _worst_removal),',
        '("worst", _worst_removal),\n            ("random", _random_removal),',
    ),
    "wh": (
        "rng.shuffle(freed_oids)",
        (
            "rng.shuffle(freed_oids)\n"
            "        freed_oids.sort(key=lambda oid: -calc_pallets(self.instance.orders[oid].spu_list))"
        ),
    ),
}
LIMITS = {"wall_seconds": 8, "cpu_seconds": 4, "memory_bytes": 268435456, "output_bytes": 1048576}


def setup(root, key, imported, check):
    old = PRIOR / "fixtures" / key / "current"
    spec = read(OFFLINE / key / "spec.json")
    data = file_bytes(OFFLINE / key, "input.json")
    expected = files(old / "tree")
    fixture = Path(base.FIXTURES[PROBLEMS[key]])
    require(json.loads(expected[fixture]) != json.loads(data), "old order")
    expected[fixture] = data
    tree = root / "tree"
    problem = (old / "problem-v1.yaml").read_bytes().replace(bytes(old / "tree"), bytes(tree))
    cfg = read(PRIOR / "inputs/grouped.json")
    cfg["budget"].update(max_subject_runs=2, max_checker_runs=2)
    params = {
        "limits.json": dict(read(PRIOR / "inputs/limits.json"), max_turns=20),
        "public.json": cfg,
        "question.json": {
            "current_question": f"公开交接演练。{spec['name']}本次订单为 {LOCAL}。",
            "observations": [],
        },
    }
    plan = read(PRIOR / "run-plan.json")["sequential_runs"]
    (row,) = [r for r in plan if r["run_ref"] == ORIGINS[key]]
    argv = argv_for(row, root / "campaign")
    require("--research-materials" not in argv, "starting arguments")
    for flag, value in {
        "--problem": root / "problem-v1.yaml",
        "--source-tree": tree,
        "--research-input": root / "question.json",
        "--public-research": root / "public.json",
        "--code-research-limits": root / "limits.json",
        "--formal-stage-limit": 1,
        "--outer-hardwall-sec": 300,
    }.items():
        argv[argv.index(flag) + 1] = str(value)
    if imported:
        argv += ["--research-materials", str(original(key))]
    params["argv.json"] = argv
    if not check:
        root.mkdir(mode=0o700)
        shutil.copytree(old / "tree", tree)
        (tree / fixture).write_bytes(data)
        (root / "problem-v1.yaml").write_bytes(problem)
        for name, value in params.items():
            save(root / name, value)
    require(
        files(tree) == expected
        and (root / "problem-v1.yaml").read_bytes() == problem
        and all(read(root / k) == v for k, v in params.items()),
        "configuration drift",
    )
    env = {k: v for k, v in row["environment"].items() if k.endswith(("_DATA_ROOT", "_NUM_THREADS"))}
    return argv, dict(env, TMPDIR=str(root)), expected, spec


def proposal(key, source_ref):
    idea = "交换两项破坏操作的顺序" if key == "cv" else "重装时优先处理托数大的订单"
    return {
        "action": "finalize_hypothesis",
        "hypothesis": {
            "hypothesis_text": f"脚本演练。{idea}，检验当前单可行性。",
            "change_locus": "solver_design" if key == "cv" else "vehicle_level",
            "action": "modify",
            "target_file": TARGET[key],
            "predicted_direction": "exploratory",
            "target_weakness": "尚未核对更换顺序后的交付解。",
            "expected_effect": "完整求解后通过独立检查。",
        },
        "research_basis": {
            "read_refs": [source_ref],
            "nearest_prior_refs": [],
            "material_delta": idea,
            "alternatives_considered": ["维持原有顺序。"],
            "observable_prediction": "新订单下交付可行解。",
            "falsification_condition": "若独立检查失败则否定预测。",
        },
    }


def revision(key, bad=False):
    old, new = CHANGE[key]
    if bad:
        # Same intended change in both drafts. The first adds one illegal import.
        source = (PRIOR / "fixtures" / key / "current/tree" / TARGET[key]).read_text()
        start = "from __future__ import annotations"
        old = source[source.index(start) : source.index(old)] + old
        new = old.replace(start, start + "\nimport json").replace(*CHANGE[key])
    return {
        "action": "revise",
        "patch": {
            "file_path": TARGET[key],
            "action": "modify",
            "edit_intent": "exact_replace",
            "old_string": old,
            "new_string": new,
            "replace_all": False,
            "test_hint": None,
            "evidence_refs": [],
            "additional_changes": [],
        },
    }


def subject(spec, role):
    return {
        "action": "observe",
        "mode": "subject_run",
        "source_role": role,
        "input_ref": LOCAL,
        "seed": spec["seed"],
        "public_args": spec["public_args"],
        "limits": LIMITS,
    }


def feedback(ctx, action, error=None):
    role = ctx["public_observation"]["phase"]
    r = ctx[role + "_research"]["tool_results"][-1]
    if r.get("result_available_in") == "public_observation":
        r = ctx["public_observation"]["tool_results"][-1]
    require(r["action"] == action and r["ok"] is (error is None), (action, r))
    if error:
        require(r.get("reason_code", r.get("reason")) == error and "data" not in r, (error, r))
    return r


def fetch(public, ref, *, preview=False):
    length = 8192 if preview else 65536
    ctx = yield {"action": "read_research", "ref": ref, "offset": 0, "length": length}
    raw = file_bytes(public, ref)
    end = min(length, len(raw)) if preview else len(raw)
    require(focus.delivered(feedback(ctx, "read_research"), ref, raw) == (0, end), "short read")
    return raw[:end]


def verify_sources(key, directory, tree, role):
    prior = original(key).parent / "observation-000001"
    for name in ("runner", "checker"):
        actual = files(directory / name)
        require(actual and actual == files(prior / name), f"changed {name}")
    inventory = read(prior / "source_files.json")
    expected = {Path(name): tree[Path(name)] for name in inventory}
    actual = files(directory / "subject")
    require(
        read(directory / "source_files.json") == inventory and set(actual) == set(expected),
        "incomplete execution tree",
    )
    if role == "draft":
        path = Path(TARGET[key])
        old, new = CHANGE[key]
        require(expected[path].count(old.encode()) == 1, "ambiguous replacement")
        expected[path] = expected[path].replace(old.encode(), new.encode())
        if key == "wh":
            # Workspace sync reserializes the registry. Compare order and all values.
            pools = [
                list(read_registry(str(p)).items())
                for p in (
                    PRIOR / "fixtures/wh/current/tree/registry.yaml",
                    directory / "subject/registry.yaml",
                )
            ]
            require(pools[0] and pools[0] == pools[1], "registry drift")
            expected[Path("registry.yaml")] = actual[Path("registry.yaml")]
    require(expected == actual, "wrong executable")


def measure(key, public, request, tree):
    role = request["source_role"]
    r = feedback((yield request), "observe")
    d = public / ("observation-000001" if role == "base" else "observation-000002")
    condition = {"source_ref": f"session-000002/{role}", "role": role}
    record = read(d / "record.json")
    require(
        r["ref"] == f"{d.name}/public.json"
        and r["request_ref"] == f"{d.name}/public_request.json"
        and read(d / "public_request.json") == request
        and read(d / "public.json") == {k: v for k, v in r.items() if k not in {"ok", "action"}}
        and record["source_condition"] == condition
        and all(record["requested_limits"][k] == v for k, v in request["limits"].items()),
        "observation binding",
    )
    if role == "draft":
        condition["draft_revision"] = 2
    require(r["source_condition"] == condition, "wrong draft")
    if role == "draft":
        baseline = read(public / "observation-000001/record.json")
        require(
            baseline["requested_limits"] == record["requested_limits"]
            and all(
                baseline["usage"][s]["limits"] == record["usage"][s]["limits"]
                for s in ("subject", "checker")
            ),
            "different process limits",
        )
    for item in (record, r):
        require(
            (item["execution"], item["capture"], item["data"]) == ("completed", "complete", "valid"),
            "invalid observation",
        )
    for stage in ("subject", "checker"):
        usage = record["usage"][stage]
        require(
            usage["started"]
            and usage["returncode"] == 0
            and usage["reason_code"] == "COMPLETED"
            and r["usage"][f"started_{stage}s"] == 1,
            "incomplete execution",
        )
    instance = json.loads(tree[Path(base.FIXTURES[PROBLEMS[key]])])
    args = read(d / "input/request.json")
    require(
        args["instance"] == read(d / "input/instance.json") == instance
        and args["seed"] == request["seed"]
        and args["public_args"] == request["public_args"]
        and args["source_config"] == ({} if key == "cv" else {"operator_selection": "registry"}),
        "different solver inputs",
    )
    verify_sources(key, d, tree, role)
    subject_ref, checker_ref = (f"{d.name}/{stage}.result" for stage in ("subject", "checker"))
    require({subject_ref, checker_ref} <= set(r["output_refs"]), "missing outputs")
    raw = file_bytes(public, subject_ref)
    response = json.loads(raw)
    preview = yield from fetch(public, subject_ref, preview=True)
    solution, _ = json.JSONDecoder().raw_decode(preview.decode().split('"solution":', 1)[1].lstrip())
    require(
        response["outcome"] == "returned"
        and response["solution"] == solution
        and read(d / "checker_input/request.json") == {"instance": instance, "solution": solution},
        "checker did not check the delivered solution",
    )
    check = json.loads((yield from fetch(public, checker_ref)))
    require(check["consistency"] == check["feasibility"] == "pass", "checker failure")
    return {
        "role": role,
        "checker": checker_ref,
        "objective": check["recomputed_objective"],
        "solution_read_bytes": len(preview),
        "result_bytes": len(raw),
        "subject_seconds": record["usage"]["subject"]["wall_seconds"],
        "observation_seconds": record["usage"]["total_wall_seconds"],
    }


def note(text, **kw):
    return dict(action="write_research", kind="note", content=text, **kw)


def handoff(ctx, selected, public):
    (copy,) = ctx["research_handoff"]
    (fixture, entry) = ctx["research_material_index"]
    require(
        fixture["ref"] == LOCAL
        and entry["ref"] == copy
        and entry["origin_ref"] == selected
        and entry["kind"] == "note"
        and "dependencies" not in entry
        and "supersedes_ref" not in entry
        and read(public / "handoff-000001/index.json") == [entry]
        and file_bytes(public, copy) == file_bytes(public, selected)
        and not (public / copy).samefile(public / selected),
        "bad handoff",
    )
    return copy


def script(ctx, key, imported, public, tree, spec, result):
    entries = ctx["research_material_index"]
    result["imported_rows"] = verify_import(public, entries, original(key) if imported else None)
    verify_local(public, entries, tree, result["imported_rows"])
    require(ctx["public_observation"]["research_run"]["formal_submission_allowed"], "H disabled")
    path = TARGET[key]
    (source,) = [e["ref"] for e in ctx["hypothesis_research"]["source_index"] if e["path"] == path]
    feedback((yield {"action": "read_source", "ref": source}), "read_source")
    require((yield from fetch(public, LOCAL)) == file_bytes(OFFLINE / key, "input.json"), "wrong order")
    prior = None
    if imported:
        prior = next(
            e["ref"] for e in entries if e["kind"] == "note" and e["origin_scope"].startswith("import-")
        )
        yield from fetch(public, prior)
    result["old_note"] = prior
    hidden = feedback((yield note("未选笔记。")), "write_research")["ref"]
    links = [hidden, LOCAL] + ([prior] if prior else [])
    instruction = f"本次输入 {LOCAL}。用种子 {spec['seed']}、参数 {spec['public_args']} 比较两份解。"
    saved = feedback((yield note(instruction, evidence_refs=links)), "write_research")
    require(saved["dependencies"] == links, "unlinked note")
    h = proposal(key, source)
    invalid = dict(h, handoff_refs=[prior or LOCAL])
    feedback((yield invalid), "finalize_hypothesis", "REF_NOT_VISIBLE")
    ctx = yield dict(h, handoff_refs=[saved["ref"]])
    require(
        ctx["approved_hypothesis"] == h["hypothesis"] and ctx["code_research"]["turn_index"] == 0,
        "C binding",
    )
    copy = handoff(ctx, saved["ref"], public)
    require((yield from fetch(public, copy)) == instruction.encode(), "selected body not delivered")
    result["handoff"] = {"selected": saved["ref"], "delivered": copy, "hidden": hidden}
    # Probes deliberately guess inaccessible names. No body or history is injected into C.
    for forbidden in (hidden, prior or saved["ref"]):
        denied = yield {"action": "read_research", "ref": forbidden, "offset": 0, "length": 65536}
        feedback(denied, "read_research", "REF_NOT_VISIBLE")
    yield from fetch(public, LOCAL)
    ctx = yield {"action": "read_source", "path": path}
    feedback(ctx, "read_source")
    (target,) = [e for e in ctx["editable_source_context"]["sources"] if e["path"] == path]
    require(target["content"].encode() == tree[Path(path)], "C base source")

    baseline, draft = (subject(spec, role) for role in ("base", "draft"))
    over = yield dict(baseline, limits=dict(LIMITS, wall_seconds=16))
    error = feedback(over, "observe", "LIMIT_NOT_AVAILABLE")
    require(
        error["execution"] == "not_started"
        and error["limit_violations"]["wall_seconds"]["maximum"] == 15
        and over["public_observation"]["usage"]["started_subjects"] == 0,
        "limit refusal",
    )
    result["base"] = yield from measure(key, public, baseline, tree)
    require(feedback((yield revision(key, bad=True)), "revise")["draft_revision"] == 1, "draft 1")
    refused = yield draft
    feedback(refused, "observe", "DRAFT_PREFLIGHT_REJECTED")
    require(refused["public_observation"]["usage"]["started_subjects"] == 1, "bad draft ran")
    test = feedback((yield {"action": "test_patch"}), "test_patch")
    failure = test["checks"][-1]
    require(
        test["outcome"] == "preflight_rejected"
        and failure["name"] == "C8_import_whitelist"
        and failure["file_path"] == path
        and test["draft_revision"] == 1,
        test,
    )
    actual = json.loads((yield from fetch(public, test["result_ref"])))
    attempted = read(public / test["request_ref"])
    (change,) = attempted["draft_files"]
    rejected = file_bytes(public, change["ref"])
    require(
        actual["feedback"]["checks"] == test["checks"]
        and actual["request_ref"] == test["request_ref"]
        and actual["capture_scope"] == "request_only"
        and attempted["draft_revision"] == 1
        and change["file_path"] == path
        and rejected.splitlines()[failure["source_line"] - 1] == b"import json",
        "development readback",
    )
    result["preflight"] = failure
    require(feedback((yield revision(key)), "revise")["draft_revision"] == 2, "draft 2")
    result["draft"] = yield from measure(key, public, draft, tree)
    require(
        rejected.replace(b"import json\n", b"", 1)
        == file_bytes(public, "observation-000002/subject/" + path),
        "revision changed more than the import",
    )
    feedback((yield {"action": "ready"}), "ready", "latest_draft_not_passing")
    summary = (
        f"两份交付均通过公开检查。base {result['base']['objective']}，"
        f"draft {result['draft']['objective']}。修正版尚未通过开发测试。"
    )
    written = feedback((yield note(summary)), "write_research")["ref"]
    require((yield from fetch(public, written)) == summary.encode(), "C note")
    ctx = yield {"outcome": "abandon", "reason": "本次只检查公开执行，修正版无开发测试通过记录。"}
    (published,) = [
        e["ref"]
        for e in ctx["research_material_index"]
        if e.get("origin_ref") == written and e.get("origin_scope") == "session-000002"
    ]
    require((yield from fetch(public, published)) == summary.encode(), "missing C publication")
    closed = feedback((yield note(summary, evidence_refs=[published])), "write_research")["ref"]
    result["closed_note"] = closed
    yield {
        "action": "conclude_research",
        "reason": "交接演练结束，单次结果不足以证明改进。",
        "note_refs": [closed],
    }


def inspect_context(data):
    ctx = data["context"]
    if "hypothesis_research" in ctx:
        focus.verify_prompt(data["prompt"], ctx, group_source_rows=True)
    else:
        displayed = json.loads(data["prompt"].rpartition(focus.HEADER)[2])
        require(
            displayed
            == {
                k: ctx[k] for k in ("research_material_index", "research_handoff", "public_observation")
            },
            "C prompt differs",
        )
        require(
            "prior_research_history" not in ctx
            and len(ctx["research_handoff"]) == 1
            and all(
                "origin_scope" not in e
                and (e["phase"] == "code" or e["ref"] in [LOCAL, *ctx["research_handoff"]])
                for e in ctx["research_material_index"]
            ),
            "C has general history",
        )
    return ctx


def dispatch(argv, env, root, step):
    errors = []

    def turn(_, snapshot):
        data = {
            "context": snapshot.structured_context,
            "prompt": snapshot.user_prompt,
            "tool": snapshot.provider_tool,
            "system": snapshot.system_blocks,
        }
        try:
            return step(data)
        except Exception:
            errors.append(traceback.format_exc())
            raise

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, env))
        for method in (
            "call_hypothesis_research_turn",
            "call_code_research_turn",
            "call_code_research_finalize",
        ):
            stack.enter_context(patch.object(CreativeLayer, method, turn))
        forbidden = [
            stack.enter_context(patch(target, side_effect=AssertionError(target)))
            for target in (
                "scion.proposal.engine.provider_call.ProviderCaller.call",
                "scion.verification.gate.VerificationGate.run",
                "scion.protocol.experiment.ExperimentProtocol.run_experiment",
                "scion.verification.development.BubblewrapDevelopmentSandbox.run_pytest",
            )
        ]
        out = CliRunner().invoke(app, argv)
        for guard in forbidden:
            guard.assert_not_called()
    (root / "cli.log").write_text(out.output)
    require(not errors, errors[:1])
    require(out.exit_code == 0, (out.output[-900:], repr(out.exception)))


def terminal(campaign, tree, result):
    public = campaign / "public_research"
    status = read(campaign / "status.json")
    run = status["run_result"]
    proposal = status["proposal_runtime"]
    attempts = proposal["attempts"]
    first, final = read(campaign / "campaign_summary.json")["steps"]
    require(
        run["stop_reason"] == "research_concluded"
        and run["execution_outcome_counts"]["research_rejected"] == 1
        and status["n_experiments"]
        == run["evaluated_rounds"]
        == proposal["provider_calls"]["budget_admitted"]
        == 0
        and [a["hypotheses_exported"] for a in attempts] == [1, 0]
        and not any(a["patches_completed"] or a["code_candidates_ready"] for a in attempts)
        and not list((campaign / "llm_traces").glob("*.json"))
        and first["contract_passed"] is True
        and first["failure_stage"] == "proposal_code"
        and first["execution_outcome"]["reason_code"] == "CODE_RESEARCH_ABANDONED"
        and final["execution_outcome"]["reason_code"] == "RESEARCH_CONCLUDED"
        and first["decision"] is final["decision"] is None,
        "unexpected campaign disposition",
    )
    conclusion = json.loads(file_bytes(public, run["conclusion_ref"]))
    require(
        conclusion["note_refs"] == [result["closed_note"]]
        and any(
            e["origin_scope"] == "session-000003"
            and e["origin_ref"] == run["conclusion_ref"]
            and file_bytes(public / "continuity", e["ref"]) == file_bytes(public, run["conclusion_ref"])
            for e in read(public / "continuity/index.json")["entries"]
        ),
        "unpublished conclusion",
    )
    usage = read(public / "session-000003-index.json")["usage"]
    require(
        usage["started_subjects"]
        == usage["started_checkers"]
        == len(list(public.glob("observation-*")))
        == 2
        and usage["started_analyses"] == 0
        and not (public / "material_failure.json").exists()
        and files(campaign / "champions/champion_v1") == files(campaign.parent / "tree") == tree,
        "accounting, publication or source drift",
    )
    result.update(usage=usage, stop=run["stop_reason"])


def exercise(root, key, imported, check=False):
    argv, env, tree, spec = setup(root, key, imported, check)
    campaign = root / "campaign"
    result = {"spec": spec}
    actions = []
    iterator = None

    def step(data):
        nonlocal iterator
        loc = root / "steps" / f"{len(actions) + 1:02}.json"
        if not check:
            save(loc, data)
        ctx = inspect_context(data)
        if "code_research" in ctx and "handoff" in result:
            require(ctx["research_handoff"] == [result["handoff"]["delivered"]], "selection changed")
        if iterator is None:
            iterator = script(ctx, key, imported, campaign / "public_research", tree, spec, result)
            action = next(iterator)
        else:
            action = iterator.send(ctx)
        if "outcome" in action:
            require(data["tool"]["name"] == "finalize_code_research", "wrong C terminal")
        actions.append(action)
        return action

    if check:
        for i, path in enumerate(sorted((root / "steps").glob("*.json")), 1):
            require(path.name == f"{i:02}.json", "missing turn")
            step(read(path))
        require(actions == read(root / "actions.json"), "changed action")
    else:
        try:
            dispatch(argv, env, root, step)
        finally:
            save(root / "actions.json", actions)
    require(actions[-1].get("action") == "conclude_research", "no voluntary conclusion")
    terminal(campaign, tree, result)
    result.update(turns=len(actions))
    return result


def batch(mode):
    rows = {}
    for key in ORIGINS:
        for arm in ("library", "blank"):
            name = f"{key}-{arm}"
            root = HOME / name
            if mode == "run":
                exercise(root, key, arm == "library")
            rows[name] = exercise(root, key, arm == "library", check=True)
            print(name, rows[name]["stop"], flush=True)
    report = {
        "status": "passed",
        "subjects": sum(r["usage"]["started_subjects"] for r in rows.values()),
        "checkers": sum(r["usage"]["started_checkers"] for r in rows.values()),
        "provider_calls": 0,
        "formal_stages": 0,
        "rows": rows,
    }
    if mode == "check":
        require(read(HOME / "passed.json") == report, "changed report")
    else:
        save(HOME / "passed.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] in (["run"], ["check"], ["report"]), "run | check | report")
    batch(sys.argv[1])
