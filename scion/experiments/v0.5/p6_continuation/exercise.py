"""Preflight a scripted series via the real public CLI without model dispatch."""

import base64
import json
import os
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

from continuation import PRIVATE, SOURCE, files, fixture, make_row, read, save
from offline import LIMITS, no_provider
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from typer.testing import CliRunner


def normalize(first):
    ctx = first["context"]
    assert json.dumps(ctx["research_material_index"], separators=(",", ":")) in first["user"]
    instruction, sep, payload = first["user"].partition("scientific authority:\n")
    assert sep and payload
    first["user"] = instruction
    local = [
        r
        for r in ctx["research_material_index"]
        if not r.get("origin_scope", "").startswith("import-")
    ]
    for r in local:
        r["ref"] = r["ref"].replace("set-000002/", "set-000001/")
    ctx["research_material_index"] = local
    pub = ctx["public_observation"]
    for k in ["wall_seconds", "cpu_seconds", "stored_bytes"]:
        pub["usage"].pop(k)
    pub["research_run"].pop("outer_wall_remaining_sec")
    return first


def exercise(c, role, folder):
    output = folder / role
    previous = folder / "prior"
    row = make_row(c, 0, role, previous)
    stage = row["condition"]
    argv = row["argv"][4:]
    argv[argv.index("--campaign-dir") + 1] = str(output)
    public = output / "public_research"
    record = {"role": role, "probes": [], "readbacks": []}
    note = "离线传递演练。前序的实际输入与执行结果须按其自身范围核对。"

    def actions(snapshot):
        ctx = snapshot.structured_context
        pub = ctx["public_observation"]
        run = pub["research_run"]
        assert run["current_question"] == c["question"]
        assert run["run_intent"] == "investigation" and not run["formal_submission_allowed"]
        assert (
            run["formal_stage_limit"] == 0
            and pub["materials_enabled"]
            and pub["observation_enabled"]
        )
        assert run["provider_calls"]["cap"] == 96
        assert c["reference"] not in json.dumps(ctx, ensure_ascii=False)
        index = ctx["research_material_index"]
        save(
            folder / f"{role}-first.json",
            {
                "context": ctx,
                "system": snapshot.system_blocks,
                "tool": snapshot.provider_tool,
                "user": snapshot.user_prompt,
            },
        )
        (local,) = [r for r in index if r["phase"] == "public" and not r.get("origin_scope")]
        assert read(public / local["ref"]) == c[stage]
        old = [r for r in index if r.get("origin_scope", "").startswith("import-")]
        assert bool(old) == row["imported"]
        if role == "with":
            library = Path(row["previous_library"])
            entries = read(library / "index.json")["entries"]
            originals = {v["ref"]: v for v in entries}
            assert len(old) == len(entries)
            for item in old:
                target = item["reference_origins"][-1]["ref"]
                assert item["kind"] == originals[target]["kind"]
                assert not item["missing_dependencies"] and item["availability"] == "available"
                assert (public / item["ref"]).read_bytes() == (library / target).read_bytes()
            # The entire first predecessor measurement and authored test note must be accessible.
            for original in [
                "materials/000001.input",
                "observation-000001/public_request.json",
                "observation-000001/subject.result",
                "observation-000001/checker.result",
                "materials/000002.note",
            ]:
                (entry,) = [v for v in old if v["origin_ref"] == original]
                blob = (previous / "public_research" / original).read_bytes()
                assert len(blob) == entry["bytes"] > 0
                offset = 0
                while offset < len(blob):
                    feedback = yield {
                        "action": "read_research",
                        "ref": entry["ref"],
                        "offset": offset,
                        "length": 65536,
                    }
                    end = feedback["next_offset"]
                    assert feedback["ok"] and feedback["offset"] == offset < end
                    assert base64.b64decode(feedback["data"], validate=True) == blob[offset:end]
                    offset = end
                record["readbacks"].append([original, offset])
                if entry["kind"] == "input":
                    assert json.loads(blob) == c["prior"] != c["current"]
        if role == "empty":
            assert note not in json.dumps(ctx, ensure_ascii=False)
            oldrows = read(previous / "public_research/continuity/index.json")["entries"]
            (idx,) = [
                i for i, v in enumerate(oldrows) if v["origin_ref"] == "materials/000002.note"
            ]
            ref = f"continuity/files/set-000001/{idx:06d}.bin"
            assert not any(r["ref"] == ref for r in index)
            failed = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 80}
            assert not failed["ok"] and "REF_NOT_VISIBLE" in str(failed)
            record["denial"] = "REF_NOT_VISIBLE"
        for p in c["probes"]:
            if p["stage"] != stage:
                continue
            ref = local["ref"]
            if "instance" in p:
                generated = yield {
                    "action": "write_research",
                    "kind": "input",
                    "content": json.dumps(p["instance"]),
                }
                ref = generated["ref"]
            got = yield {
                "action": "observe",
                "mode": "subject_run",
                "source_role": "current",
                "input_ref": ref,
                "seed": p["seed"],
                "public_args": p["public_args"],
                "limits": LIMITS,
            }
            assert (got["execution"], got["capture"], got["data"]) == (
                "completed",
                "complete",
                "valid",
            ), got
            leaf = public / Path(got["ref"]).parent
            q = read(leaf / "input/request.json")
            assert (
                q["instance"] == p.get("instance", c[stage])
                and q["seed"] == p["seed"]
                and q["public_args"] == p["public_args"]
            )
            check = read(leaf / "checker.result")
            assert check["feasibility"] == check["consistency"] == "pass"
            record["probes"].append({"label": p["label"], "path": str(leaf)})
        if role == "prior":
            saved = yield {"action": "write_research", "kind": "note", "content": note}
            assert saved["ref"] == "materials/000002.note"
        yield {"action": "conclude_research", "reason": "离线演练完成。"}

    iterator = None
    errors = []

    def step(_, snapshot):
        nonlocal iterator
        try:
            if iterator is None:
                iterator = actions(snapshot)
                return next(iterator)
            return iterator.send(
                snapshot.structured_context["public_observation"]["tool_results"][-1]
            )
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
    assert result.exit_code == 0, (result.output[-1500:], repr(result.exception))
    status = read(output / "status.json")
    assert status["run_result"]["stop_reason"] == "research_concluded"
    assert (
        status["run_result"]["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
    )
    assert not list((output / "llm_traces").glob("*.json"))
    assert files(output / "champions/champion_v1") == files(fixture(c, stage) / "tree")
    return record


def verify(c, rows):
    import cv
    import wh

    summary = {}
    for row in rows[1:]:
        paths = {r["label"]: Path(r["path"]) for r in rows[0]["probes"] + row["probes"]}
        assert len(paths) == len(c["probes"])
        measurements = [
            {kind: read(paths[p["label"]] / (kind + ".result")) for kind in ["subject", "checker"]}
            for p in c["probes"]
        ]
        summary[row["role"]] = {"cv": cv, "wh": wh}[c["id"]].validate(c, measurements)
    return summary


if __name__ == "__main__":
    assert __debug__ and str(SOURCE / "scion") in sys.path
    os.umask(0o077)
    os.chdir(SOURCE)
    for key in sys.argv[1:]:
        case = read(PRIVATE / f"{key}-case.json")
        home = PRIVATE / "exercise" / key
        home.mkdir(parents=True)
        rows = [exercise(case, role, home) for role in ("prior", "empty", "with")]
        assert normalize(read(home / "empty-first.json")) == normalize(
            read(home / "with-first.json")
        )
        report = verify(case, rows)
        save(
            home / "passed.json",
            {
                "evidence": report,
                "rows": rows,
                "provider_calls": 0,
                "formal_stages": 0,
                "render_match": True,
            },
        )
        print(key, "passed", sum(len(r["probes"]) for r in rows), "probes")
