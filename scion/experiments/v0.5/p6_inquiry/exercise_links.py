"""Scripted CLI exercise on two closed public libraries. Never dispatch a model."""

import argparse
import base64
import json
import os
import traceback
from pathlib import Path
from unittest.mock import patch

from replay_index import GUIDE, ROOT, verify_prompt
from scion.cli.main import app
from scion.observation.material_prompt import HEADER, render_public_data
from scion.proposal.engine import CreativeLayer
from tools.p6_material_reuse import file_bytes, load, require
from typer.testing import CliRunner

PRIOR = ROOT / "v05-p6-continuation-sol62-20261213"
CASES = {
    "cv": ("01", "materials/000013.note", [2, 15], "同一时限下满载例的未解差距能否缩小？"),
    "wh": ("04", "materials/000003.note", [6], "同一分组下，哪一步实际改变了拆分数？"),
}


def save(path, value):
    with path.open("x") as fp:
        json.dump(value, fp, ensure_ascii=False)


def read(entry, public):
    ref = entry["ref"]
    result = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}
    require(result["ok"] and result["complete"] and result["ref"] == ref, "incomplete read")
    blob = base64.b64decode(result["data"], validate=True)
    require(
        result["encoding"] == "base64"
        and result["offset"] == 0
        and result["total_bytes"] == result["next_offset"] == len(blob) == entry["bytes"],
        "read bounds",
    )
    require(blob == file_bytes(public, entry["origin_ref"]), "original differs")
    return blob


def find(entries, origin):
    (entry,) = [e for e in entries if e.get("origin_ref") == origin]
    return entry


def actions(case, phase, home, entries):
    slot, old_note, examples, content = CASES[case]
    original = PRIOR / "runs" / f"slot-{slot}" / "public_research"
    measurements = [f"observation-{n:06d}/public.json" for n in examples]
    (local,) = [e for e in entries if e["phase"] == "public" and not e.get("origin_scope")]
    if phase == "first":
        old = find(entries, old_note)
        yield from read(old, original)
        links = [old["ref"], *(find(entries, m)["ref"] for m in measurements), local["ref"]]
        note = yield {
            "action": "write_research",
            "kind": "note",
            "content": content,
            "evidence_refs": links,
            "supersedes_ref": old["ref"],
        }
        require(note["ok"] and note["dependencies"] == links, "note not linked")
        yield {
            "action": "conclude_research",
            "reason": "离线交接演练。",
            "note_refs": [note["ref"]],
        }
        return

    # Only traverse remapped dependencies. Identical local names occur in several scopes.
    previous = home / "first/public_research"
    conclusion = load(home / "first/status.json")["run_result"]["conclusion_ref"]
    end = find(
        [e for e in entries if e.get("origin_scope") == "import-000001/session-000001"], conclusion
    )
    by_ref = {e["ref"]: e for e in entries}
    (note,) = [by_ref[r] for r in end["dependencies"]]
    closed = json.loads((yield from read(end, previous)))
    require(closed["note_refs"] == [note["origin_ref"]], "conclusion links")
    require((yield from read(note, previous)).decode() == content, "revised text")
    old, *observations, earlier_input = [by_ref[r] for r in note["dependencies"]]
    require(old["origin_ref"] == old_note and old["ref"] == note["supersedes_ref"], "revision")
    yield from read(old, original)
    current = yield from read(earlier_input, previous)
    require(current == file_bytes(home / "fresh/public_research", local["ref"]), "new fixture")
    for i, (obs, name) in enumerate(zip(observations, measurements, strict=True)):
        require(obs["origin_ref"] == name and not obs["missing_dependencies"], "measurement")
        feedback = json.loads((yield from read(obs, original)))
        require(feedback["data"] == "valid" and feedback["execution"] == "completed", "outcome")
        deps = [by_ref[r] for r in obs["dependencies"]]
        parent = Path(name).parent
        request = find(deps, str(parent / "public_request.json"))
        args = json.loads((yield from read(request, original)))
        fixture = find(deps, args["input_ref"])
        require(fixture["kind"] == "input" and args["seed"] == 17, "input or seed")
        blob = yield from read(fixture, original)
        if i == 0:
            require(fixture["origin_ref"] == earlier_input["origin_ref"] == local["ref"], "name")
            require(
                fixture["origin_scope"] != earlier_input["origin_scope"] and blob != current,
                "scope",
            )
        checker = find(deps, str(parent / "checker.result"))
        result = json.loads((yield from read(checker, original)))
        require(result["feasibility"] == result["consistency"] == "pass", "checker")
        (src,) = [
            e for e in deps if e["kind"] == "source" and e["origin_ref"].endswith("/config.py")
        ]
        require(src["source_condition"] == obs["source_condition"], "source scope")
        yield from read(src, original)
    yield {"action": "conclude_research", "reason": "原始材料和作用域已核对。"}


def audit_turn(turn, iterator, case, phase, home):
    context = turn["context"]
    entries = verify_prompt(turn["prompt"], context, group_source_rows=True)
    require(GUIDE in turn["prompt"] and "evidence_refs" in json.dumps(turn["tool"]), "opt-ins")
    pub = context["public_observation"]
    run = pub["research_run"]
    require(run["run_intent"] == "investigation" and run["formal_stage_limit"] == 0, "formal")
    require(pub["materials_enabled"] and not pub["observation_enabled"], "M only")
    require(not run["formal_submission_allowed"] and run["provider_calls"]["cap"] == 96, "limits")
    if iterator is None:
        iterator = actions(case, phase, home, entries)
        return iterator, next(iterator)
    return iterator, iterator.send(pub["tool_results"][-1])


def exercise(row, home, phase, check):
    output = home / phase
    case = row["pair"]
    snapshots = home / (phase + "-snapshots")
    iterator = None
    errors = []
    turns = 0

    def step(_, snapshot):
        nonlocal iterator, turns
        try:
            turn = {
                "context": snapshot.structured_context,
                "prompt": snapshot.user_prompt,
                "tool": snapshot.provider_tool,
            }
            iterator, action = audit_turn(turn, iterator, case, phase, home)
            turns += 1
            save(snapshots / f"{turns:03d}.json", {**turn, "action": action})
            return action
        except Exception:
            errors.append(traceback.format_exc())
            raise

    def no_provider(*args, **kwargs):
        errors.append("provider dispatch forbidden")
        raise AssertionError(errors[-1])

    if not check:
        snapshots.mkdir()
        argv = row["argv"][4:]
        argv[argv.index("--campaign-dir") + 1] = str(output)
        argv[argv.index("--public-research") + 1] = str(home.parent / "public.json")
        if phase == "fresh":
            argv[argv.index("--research-materials") + 1] = str(
                home / "first/public_research/continuity"
            )
        keys = ("SCION_PROBLEM_DATA_ROOT", "SCION_WAREHOUSE_DATA_ROOT")
        env = {key: row["environment"][key] for key in keys}
        with (
            patch.dict(os.environ, env),
            patch.object(CreativeLayer, "call_hypothesis_research_turn", step),
            patch("scion.proposal.engine.provider_call.ProviderCaller.call", no_provider),
        ):
            result = CliRunner().invoke(app, argv + ["--mock-llm"])
        if errors:
            raise ValueError(errors[0])
        require(result.exit_code == 0, (result.output[-1200:], repr(result.exception)))

    status = load(output / "status.json")
    require(status["run_result"]["stop_reason"] == "research_concluded", "stop reason")
    require(
        status["run_result"]["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0,
        "nonzero",
    )
    require(not list((output / "llm_traces").glob("*.json")), "unexpected trace")
    public = output / "public_research"
    require(
        load(public / "configuration.json") == load(home.parent / "public.json"), "configuration"
    )
    question = load(PRIOR / f"fixtures/{case}/current/question.json")["current_question"]
    iterator, history = None, []
    reads = grouped = plain = 0
    for i, path in enumerate(sorted(snapshots.glob("*.json")), 1):
        require(path.name == f"{i:03d}.json", "gap")
        turn = load(path)
        iterator, action = audit_turn(turn, iterator, case, phase, home)
        require(action == turn["action"], "action mismatch")
        ctx = turn["context"]
        pub = ctx["public_observation"]
        require(pub["research_run"]["current_question"] == question, "question changed")
        results = pub["tool_results"]
        require(len(results) == i - 1 and results[: len(history)] == history, "feedback")
        history = results
        extra = {k: ctx[k] for k in ("public_observation", "research_material_index")}
        prefix, marker, _ = turn["prompt"].rpartition(GUIDE + HEADER)
        require(bool(marker), "grouped data expected")
        grouped += len(turn["prompt"].encode())
        plain += len((prefix + render_public_data(extra, group_source_rows=False)).encode())
        reads += int(action["action"] == "read_research")
    require(iterator is not None and action["action"] == "conclude_research", "incomplete")
    saved = load(public / status["run_result"]["conclusion_ref"])
    require(
        saved["reason"] == action["reason"] and saved["note_refs"] == action.get("note_refs", []),
        "final record",
    )
    return {
        "turns": i,
        "reads": reads,
        "stop": status["run_result"]["stop_reason"],
        "grouped": grouped,
        "plain": plain,
    }


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.path.resolve()
    plan = load(PRIOR / "run-plan.json")["sequential_runs"]
    config = load(PRIOR / "inputs/public.json")
    config.update(
        link_research_notes=True, group_source_rows=True, public_observation_enabled=False
    )
    if not args.check:
        root.mkdir()
        save(root / "public.json", config)
    require(load(root / "public.json") == config, "configuration")
    for key in CASES:
        (row,) = [r for r in plan if r["imported"] and r["pair"] == key]
        if not args.check:
            (root / key).mkdir()
        for stage in ("first", "fresh"):
            print(key, stage, exercise(row, root / key, stage, args.check), flush=True)
