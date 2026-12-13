"""Scripted production of predecessors and paired delivery check. No live generation."""

import base64
import json
import os
import sys
import traceback
from unittest.mock import patch

import cvrp
import warehouse
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from study import ROOT, SOURCE, cases, files, fixture, make_row, old, read, save
from typer.testing import CliRunner

LIMITS = {"wall_seconds": 12, "cpu_seconds": 8, "memory_bytes": 536870912, "output_bytes": 1048576}


def no_provider(*args, **kwargs):
    raise AssertionError("unexpected provider dispatch")


def scripted(c, stage, imported, output):
    row = make_row(c, 0, imported, stage)
    argv = row["argv"][4:]
    argv[argv.index("--campaign-dir") + 1] = str(output)
    current = stage == "current"
    loc = fixture(c, stage)
    public = output / "public_research"
    first = {}
    received = []
    errors = []
    turns = 0

    def actions(snapshot):
        ctx = snapshot.structured_context
        pub = ctx["public_observation"]
        run = pub["research_run"]
        assert run["current_question"] == read(loc / "question.json")["current_question"]
        assert run["run_intent"] == "investigation" and not run["formal_submission_allowed"]
        assert (
            run["formal_stage_limit"] == 0
            and pub["materials_enabled"]
            and pub["observation_enabled"]
        )
        assert run["provider_calls"]["cap"] == 96
        assert (
            "investigating the continuing algorithm question" in snapshot.system_blocks[0]["text"]
        )
        assert c["reference"] not in snapshot.user_prompt
        assert {
            a["properties"]["action"]["enum"][0]
            for a in snapshot.provider_tool["input_schema"]["oneOf"]
        } >= {"read_research", "observe", "conclude_research", "write_research"}
        index = ctx["research_material_index"]
        first.update(
            context=ctx,
            system=snapshot.system_blocks,
            tool=snapshot.provider_tool,
            user=snapshot.user_prompt,
        )
        save(output.parent / (output.name + "-first.json"), first)
        incoming = [r for r in index if r.get("origin_scope", "").startswith("import-")]
        assert bool(incoming) == imported
        (local,) = [r for r in index if r["phase"] == "public" and not r.get("origin_scope")]
        assert read(public / local["ref"]) == c[stage]
        if imported:
            original = {r["ref"]: r for r in read(old(c) / "index.json")["entries"]}
            assert len(original) == len(incoming)
            for r in incoming:
                src = r["reference_origins"][-1]["ref"]
                assert original[src]["kind"] == r["kind"] and not r["missing_dependencies"]
                assert (
                    r["availability"] == "available"
                    and r["source_availability"] == "projection_only"
                )
                assert (public / r["ref"]).read_bytes() == (old(c) / src).read_bytes()
            # Read complete old ranges via real H actions, including a source and the measured output.
            targets = []
            for kind in ["input", "note", "script", "source", "output", "output"]:
                matches = [r for r in incoming if r["kind"] == kind and r["bytes"]]
                if kind == "note":
                    matches = [r for r in matches if (public / r["ref"]).read_text() == c["note"]]
                if kind == "output":
                    suffix = "subject.result" if len(targets) == 4 else "checker.result"
                    matches = [r for r in matches if r["origin_ref"].endswith(suffix)]
                targets.append(min(matches, key=lambda r: r["bytes"]))
            for r in targets:
                body = (public / r["ref"]).read_bytes()
                if r["kind"] == "input":
                    assert json.loads(body) == c["prior"] != c["current"]
                offset = 0
                while offset < len(body):
                    got = yield {
                        "action": "read_research",
                        "ref": r["ref"],
                        "offset": offset,
                        "length": 65536,
                    }
                    end = got["next_offset"]
                    assert got["ok"] and got["ref"] == r["ref"] and got["offset"] == offset < end
                    assert base64.b64decode(got["data"], validate=True) == body[offset:end]
                    offset = end
                received.append([r["origin_ref"], offset])
        elif current:
            assert c["note"] not in json.dumps(ctx, ensure_ascii=False)
            # This prior-only ref is absent in the empty arm, even with M enabled.
            (old_note,) = [
                r
                for r in read(old(c) / "index.json")["entries"]
                if r["kind"] == "note" and (old(c) / r["ref"]).read_text() == c["note"]
            ]
            foreign = (
                "continuity/files/set-000001/"
                + f"{read(old(c) / 'index.json')['entries'].index(old_note):06d}.bin"
            )
            assert not any(r["ref"] == foreign for r in index)
            rejected = yield {"action": "read_research", "ref": foreign, "offset": 0, "length": 128}
            assert not rejected["ok"] and "REF_NOT_VISIBLE" in str(rejected), rejected
        result = yield {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": local["ref"],
            "seed": 17,
            "public_args": c["args"],
            "limits": LIMITS,
        }
        assert (result["execution"], result["capture"], result["data"]) == (
            "completed",
            "complete",
            "valid",
        ), result
        (checker,) = [f for f in result["output_refs"] if f.endswith("checker.result")]
        ch = read(public / checker)
        assert ch["consistency"] == ch["feasibility"] == "pass", ch
        if not current:
            script = yield {"action": "write_research", "kind": "script", "content": c["script"]}
            result = yield {
                "action": "observe",
                "mode": "analysis",
                "script_ref": script["ref"],
                "input_refs": [],
                "limits": LIMITS,
            }
            assert result["execution"] == "completed" and result["capture"] == "complete", result
            assert read(public / "observation-000002/analysis.result")
            note = yield {"action": "write_research", "kind": "note", "content": c["note"]}
            yield {
                "action": "conclude_research",
                "reason": "已记录当前实例的实测结果与条件。",
                "note_refs": [note["ref"]],
            }
        yield {"action": "conclude_research", "reason": "离线验证完成。"}

    iterator = None

    def step(_, snapshot):
        nonlocal iterator, turns
        try:
            turns += 1
            if not iterator:
                iterator = actions(snapshot)
                return next(iterator)
            feedback = snapshot.structured_context["public_observation"]["tool_results"][-1]
            return iterator.send(feedback)
        except Exception:
            errors.append(traceback.format_exc())
            raise

    with (
        patch.dict(os.environ, row["environment"]),
        patch.object(CreativeLayer, "call_hypothesis_research_turn", step),
        patch("scion.proposal.engine.provider_call.ProviderCaller.call", no_provider),
    ):
        result = CliRunner().invoke(app, argv + ["--mock-llm"])
    if errors:
        raise ValueError(errors[0])
    assert result.exit_code == 0, (result.output[-2000:], repr(result.exception))
    status = read(output / "status.json")
    assert status["run_result"]["stop_reason"] == "research_concluded", status["run_result"]
    assert status["run_result"]["evaluated_rounds"] == 0
    assert status["proposal_runtime"]["provider_calls"]["budget_admitted"] == 0
    assert not list((output / "llm_traces").glob("*.json"))
    assert files(output / "champions/champion_v1") == files(loc / "tree")
    return {
        "stage": stage,
        "imported": imported,
        "turns": turns,
        "delivered": received,
        "initial_champion_unchanged": True,
        "provider_calls": 0,
        "formal_stages": 0,
        "checker": read(public / "observation-000001/checker.result")["recomputed_objective"],
    }


def pair(c):
    p = ROOT / "prior" / c["id"]
    if not p.exists():
        save(p.parent / (p.name + "-scripted.json"), scripted(c, "prior", False, p))
    report = [read(p.parent / (p.name + "-scripted.json"))]
    prior = read(p / "public_research/observation-000001/subject.result")
    module = cvrp if c["problem"] == "cvrp" else warehouse
    folder = ROOT / "private/offline" / c["id"]
    for imported in [False, True]:
        out = folder / ("with" if imported else "empty")
        if not out.exists():
            save(folder / (out.name + "-scripted.json"), scripted(c, "current", imported, out))
        report.append(read(folder / (out.name + "-scripted.json")))
        check = module.check(
            c, prior, read(out / "public_research/observation-000001/subject.result")
        )
        assert check
    a, b = [read(folder / (name + "-first.json")) for name in ("with", "empty")]
    for s in (a, b):
        # Only the material projection, import charges and resulting set offsets differ.
        ctx = s["context"]
        assert json.dumps(ctx["research_material_index"], separators=(",", ":")) in s["user"]
        s["user"] = s["user"].split("scientific authority:\n")[0]
        local = [
            r
            for r in ctx["research_material_index"]
            if not r.get("origin_scope", "").startswith("import-")
        ]
        # Compare the rest of the catalog after removing the offset introduced by the import.
        for r in local:
            r["ref"] = r["ref"].replace("set-000002/", "set-000001/")
        ctx["research_material_index"] = local
        pub = ctx["public_observation"]
        for k in ["wall_seconds", "cpu_seconds", "stored_bytes"]:
            pub["usage"].pop(k)
        pub["research_run"].pop("outer_wall_remaining_sec")
    assert a == b, [(k, len(str(a[k])), len(str(b[k]))) for k in a if a[k] != b[k]]
    save(
        folder / "passed.json",
        {"pair": c["id"], "runs": report, "reference": check, "first_render_matched": True},
    )


if __name__ == "__main__":
    assert __debug__ and str(SOURCE / "scion") in sys.path
    os.chdir(SOURCE)
    for k, case in cases().items():
        if k not in sys.argv[1:]:
            continue
        print("checking", k, flush=True)
        pair(case)
