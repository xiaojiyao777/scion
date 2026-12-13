"""Four paired public investigations. Scripted H, real native solves and checks."""

import argparse
import os
import shutil
import traceback
from pathlib import Path
from unittest.mock import patch

from focus import (
    HOME,
    LOCAL,
    PRIOR,
    VARIANT,
    contrasts,
    delivered,
    file_bytes,
    files,
    fixture,
    instance,
    measured,
    normalized,
    original,
    question,
    read,
    require,
    targets,
    verify_library,
    verify_question,
    verify_workspaces,
)
from pursuit import base, save
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from typer.testing import CliRunner

CASES = ("cv-variant", "cv-original", "wh-variant", "wh-original")
ARMS = ("implicit", "named")
LIMITS = {
    "wall_seconds": 10,
    "cpu_seconds": 7,
    "memory_bytes": 536870912,
    "output_bytes": 1048576,
}


def setup(root, pair, check):
    key, role = pair.split("-")
    (group,) = [
        r
        for r in read(PRIOR / "run-plan.json")["sequential_runs"]
        if r["pair"] == key and r["role"] == "group"
    ]
    loc = root / pair
    old = fixture(key)
    tree = loc / "tree"
    path = Path(base.FIXTURES[group["problem"]])
    expected = files(old / "tree")
    if role == "original":
        expected[path] = file_bytes(original(key).parent, LOCAL)
    spec = (old / "problem-v1.yaml").read_bytes().replace(bytes(old / "tree"), bytes(tree))
    cfg = read(PRIOR / "inputs/grouped.json")
    cfg["budget"].update(
        max_subject_runs=3,
        max_checker_runs=3,
        total_wall_seconds=180,
        total_cpu_seconds=120,
    )
    limits = dict(read(PRIOR / "inputs/limits.json"), max_turns=16)
    if not check:
        shutil.copytree(old / "tree", tree)
        if role == "original":
            (tree / path).unlink()
            (tree / path).write_bytes(expected[path])
        (loc / "problem-v1.yaml").write_bytes(spec)
        save(loc / "public.json", cfg)
        save(loc / "limits.json", limits)
    require(
        files(tree) == expected
        and (loc / "problem-v1.yaml").read_bytes() == spec
        and read(loc / "public.json") == cfg
        and read(loc / "limits.json") == limits,
        "changed fixture",
    )
    return group, instance(expected[path]), expected


def request(ref):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}


def script(key, refs, public, tree, record):
    """Deliberately test the two paths. Neither is autonomous evidence."""
    args = {"time_limit_sec": 0.25} if key == "cv" else {"time_limit_sec": 2, "max_iterations": 2}

    def solve(ref, settings):
        req = {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": ref,
            "seed": 17,
            "public_args": settings,
            "limits": LIMITS,
        }
        result = yield req
        (check,) = [r for r in result["output_refs"] if r.endswith("/checker.result")]
        item = yield request(check)
        objective = measured(public, req, result, item, tree)
        record["measurements"].append(
            {"input": ref, "args": settings, "check": check, "objective": objective}
        )
        return objective, result["ref"]

    def remember(text, links, previous=None):
        action = {
            "action": "write_research",
            "kind": "note",
            "content": text,
            "evidence_refs": links,
        }
        if previous:
            action["supersedes_ref"] = previous
        saved = yield action
        require(
            saved["dependencies"] == links
            and saved.get("supersedes_ref") == previous
            and "content" not in saved,
            "note feedback",
        )
        ref = saved["ref"]
        body = file_bytes(public, ref)
        item = yield request(ref)
        require(
            body == text.encode() and delivered(item, ref, body) == (0, len(body)),
            "lost note",
        )
        return ref

    baseline, old = yield from solve(refs[LOCAL], args)
    note = yield from remember(f"离线演练预测。同条件下本次订单也将得到 {baseline}。", [old])
    value, new = yield from solve(LOCAL, args)
    changed = value != baseline
    record["different_objective"] = changed
    text = "撤回同值预测。" if changed else "本次结果印证同值预测。"
    revised = yield from remember(
        f"离线演练。{text}本次输入 {LOCAL} 的值为 {value}。", [old, new], note
    )
    if changed:
        if key == "cv":
            yield from solve(refs[VARIANT], args)
        else:
            yield from solve(LOCAL, dict(args, max_iterations=200))
    yield {
        "action": "conclude_research",
        "reason": "离线接口演练结束。",
        "note_refs": [revised],
    }


def exercise(loc, group, expected, tree, arm, check):
    root = loc / arm
    campaign = root / "campaign"
    public = campaign / "public_research"
    key = group["pair"]
    text = question(key, arm == "named")
    research = {"current_question": text, "observations": []}
    record = {"measurements": [], "actions": []}
    iterator = first = None
    seen = []

    def step(snapshot):
        nonlocal iterator, first, seen
        ctx = snapshot["context"]
        entries = verify_question(ctx, snapshot["prompt"], snapshot["system"], text, True)
        calls = len(record["actions"])
        require(calls == ctx["hypothesis_research"]["turn_index"] < 16, "unexpected turn")
        results = ctx["public_observation"]["tool_results"]
        require(len(results) == calls and results[: len(seen)] == seen, "wrong feedback")
        seen = results
        inputs = targets(entries, public, expected)
        if not calls:
            first = normalized(snapshot, text)
            record["imported"] = verify_library(key, entries, public)
            record["inputs"] = inputs
            iterator = script(key, contrasts(inputs, loc.name), public, tree, record)
            action = next(iterator)
        else:
            require(
                inputs == record["inputs"] and results[-1]["ok"],
                "failed action or changed input",
            )
            action = iterator.send(results[-1])
        record["actions"].append(action)
        return action

    if check:
        for i, path in enumerate(sorted((root / "steps").glob("*.json")), 1):
            require(path.name == f"{i:02}.json", "missing step")
            step(read(path))
    else:
        save(root / "question.json", research)
        argv = group["argv"][4:].copy()
        for arg, value in {
            "--problem": loc / "problem-v1.yaml",
            "--source-tree": loc / "tree",
            "--code-research-limits": loc / "limits.json",
            "--public-research": loc / "public.json",
            "--research-input": root / "question.json",
            "--campaign-dir": campaign,
            "--outer-hardwall-sec": 300,
        }.items():
            argv[argv.index(arg) + 1] = str(value)
        argv.append("--mock-llm")
        save(root / "argv.json", argv)
        errors = []

        def turn(_, s):
            data = {
                "context": s.structured_context,
                "system": s.system_blocks,
                "prompt": s.user_prompt,
                "tool": s.provider_tool,
            }
            save(root / "steps" / f"{len(record['actions']) + 1:02}.json", data)
            try:
                return step(data)
            except Exception:
                errors.append(traceback.format_exc())
                raise

        env = {
            k: v
            for k, v in group["environment"].items()
            if k.endswith(("_DATA_ROOT", "_NUM_THREADS"))
        }
        env["TMPDIR"] = str(root)
        with (
            patch.dict(os.environ, env),
            patch.object(CreativeLayer, "call_hypothesis_research_turn", turn),
            patch(
                "scion.proposal.engine.provider_call.ProviderCaller.call",
                side_effect=AssertionError("no generation"),
            ) as provider,
        ):
            outcome = CliRunner().invoke(app, argv)
            provider.assert_not_called()
        (root / "cli.log").write_text(outcome.output)
        require(not errors, errors[:1])
        require(outcome.exit_code == 0, (outcome.output[-600:], repr(outcome.exception)))
    status = read(campaign / "status.json")
    require(
        read(campaign / "research_input.json") == research == read(root / "question.json")
        and status["run_result"]["stop_reason"] == "research_concluded"
        and status["run_result"]["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and not list((campaign / "llm_traces").glob("*.json"))
        and files(campaign / "champions/champion_v1") == tree,
        "invalid terminal",
    )
    require(not (public / "material_failure.json").exists(), "publication failed")
    verify_workspaces(public, key, tree, record["measurements"])
    closed = read(public / "continuity/index.json")["entries"]
    notes = [e for e in closed if e["kind"] == "note" and e["origin_scope"].startswith("session-")]
    require(
        len(notes) == 3
        and notes[1]["supersedes_ref"] == notes[0]["ref"]
        and notes[2]["dependencies"] == [notes[1]["ref"]],
        "lost revision",
    )
    require(
        record["actions"][-1]["action"] == "conclude_research"
        and len(list(public.glob("observation-*/record.json"))) == len(record["measurements"]),
        "missing action",
    )
    return first, record


def batch(root, check):
    rows = {f"{p}/{a}": {"status": "not_run"} for p in CASES for a in ARMS}
    if not check:
        root.mkdir(mode=0o700)
        save(root / "allocation.json", rows)
    current = None
    try:
        for pair in CASES:
            group, expected, tree = setup(root, pair, check)
            first = []
            for arm in ARMS:
                current = f"{pair}/{arm}"
                initial, result = exercise(root / pair, group, expected, tree, arm, check)
                first.append(initial)
                rows[current] = dict(result, status="closed")
                print(
                    current,
                    len(result["actions"]),
                    [m["objective"] for m in result["measurements"]],
                    flush=True,
                )
            require(
                first[0] == first[1],
                "pair differs beyond declared question and actual resources",
            )
    except BaseException:
        if not check:
            save(
                root / "failure.json",
                {"rows": rows, "at": current, "error": traceback.format_exc()},
            )
        raise
    if check:
        require(read(root / "results.json") == rows, "replay changed")
    else:
        save(root / "results.json", rows)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("mode", choices=["run", "check"])
    cli.add_argument("directory", type=Path)
    opts = cli.parse_args()
    require(opts.directory.resolve().parent == HOME, "new study directory only")
    batch(opts.directory.resolve(), opts.mode == "check")
