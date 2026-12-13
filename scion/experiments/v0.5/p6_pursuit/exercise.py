"""Script a complete offline pass through the native investigation CLI."""

import base64
import json
import os
import sys
import traceback
from copy import deepcopy
from unittest.mock import patch

from pursuit import (
    PRIVATE,
    SOURCE,
    cases,
    files,
    fixture,
    library,
    make_row,
    read,
    save,
)
from replay_index import GUIDE, HEADER, verify_prompt
from scion.cli.main import app
from scion.proposal.engine import CreativeLayer
from typer.testing import CliRunner

LIMITS = {"wall_seconds": 10, "cpu_seconds": 7, "memory_bytes": 536870912, "output_bytes": 1048576}
HOME = PRIVATE / "exercise"


def run(key, role):
    case = cases()[key]
    row = make_row(key, role, 0)
    campaign = HOME / key / role
    argv = row["argv"][4:]
    argv[argv.index("--campaign-dir") + 1] = str(campaign)
    public = campaign / "public_research"
    group = role == "group"
    result = {"role": role, "probes": [], "imported": 0}
    errors = []
    iterator = None

    def actions(ctx):
        pub = ctx["public_observation"]
        info = pub["research_run"]
        assert info["run_intent"] == "investigation" and info["formal_stage_limit"] == 0
        assert (
            not info["formal_submission_allowed"] and info["current_question"] == case["question"]
        )
        assert pub["materials_enabled"] and pub["observation_enabled"]
        index = ctx["research_material_index"]
        (local,) = [e for e in index if e["phase"] == "public" and not e.get("origin_scope")]
        assert read(public / local["ref"]) == case["instance"]
        old = [e for e in index if e.get("origin_scope", "").startswith("import-")]
        prior = library(key)
        refs = read(prior / "index.json")["entries"]
        expected = "materials/000013.note" if key == "cv" else "materials/000003.note"
        (n,) = [i for i, e in enumerate(refs) if e["origin_ref"] == expected]
        ref = f"continuity/files/set-000001/{n:06}.bin"
        if row["imported"]:
            assert old[n]["ref"] == ref and len(old) == len(refs)
            for entry, original in zip(old, refs, strict=True):
                assert entry["reference_origins"][-1]["ref"] == original["ref"]
                assert entry["availability"] == "available" and not entry["missing_dependencies"]
                assert (public / entry["ref"]).read_bytes() == (
                    prior / original["ref"]
                ).read_bytes()
            result["imported"] = len(old)
        else:
            assert not old and all(e["ref"] != ref for e in index)
        response = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}
        if row["imported"]:
            assert response["ok"] and response["complete"]
            assert (
                base64.b64decode(response["data"], validate=True)
                == (prior / refs[n]["ref"]).read_bytes()
            )
        else:
            assert not response["ok"] and response["reason_code"] == "REF_NOT_VISIBLE"
            result["denial"] = response["reason_code"]
        for p in case["probes"]:
            data = yield {
                "action": "observe",
                "mode": "subject_run",
                "source_role": "current",
                "input_ref": local["ref"],
                "limits": LIMITS,
                **p,
            }
            assert (data["execution"], data["capture"], data["data"]) == (
                "completed",
                "complete",
                "valid",
            ), data
            folder = (public / data["ref"]).parent
            original = read(folder / "input/request.json")
            assert original["instance"] == case["instance"] and all(
                original[k] == v for k, v in p.items()
            )
            check = read(folder / "checker.result")
            assert check["feasibility"] == check["consistency"] == "pass"
            result["probes"].append(check["recomputed_objective"])
        saved = yield {
            "action": "write_research",
            "kind": "note",
            "content": "离线验收。",
            "evidence_refs": [data["ref"]],
        }
        assert saved["dependencies"] == [data["ref"]]
        yield {
            "action": "conclude_research",
            "reason": "离线验收完毕。",
            "note_refs": [saved["ref"]],
        }

    def step(_, snapshot):
        nonlocal iterator
        try:
            ctx = snapshot.structured_context
            verify_prompt(snapshot.user_prompt, ctx, group_source_rows=group)
            if iterator is None:
                assert (GUIDE in snapshot.user_prompt) == group
                assert case["reference"] not in snapshot.user_prompt
                assert "evidence_refs" in json.dumps(snapshot.provider_tool)
                save(
                    HOME / key / f"{role}-first.json",
                    {
                        "context": ctx,
                        "prompt": snapshot.user_prompt,
                        "system": snapshot.system_blocks,
                        "tool": snapshot.provider_tool,
                    },
                )
                iterator = actions(ctx)
                return next(iterator)
            return iterator.send(ctx["public_observation"]["tool_results"][-1])
        except Exception:
            errors.append(traceback.format_exc())
            raise

    def forbidden(*args, **kwargs):
        errors.append("unexpected generation")
        raise AssertionError(errors[-1])

    with (
        patch.dict(os.environ, row["environment"]),
        patch.object(CreativeLayer, "call_hypothesis_research_turn", step),
        patch("scion.proposal.engine.provider_call.ProviderCaller.call", forbidden),
    ):
        status = CliRunner().invoke(app, argv + ["--mock-llm"])
    assert not errors, errors[:1]
    assert status.exit_code == 0, (status.output[-1000:], repr(status.exception))
    final = read(campaign / "status.json")
    assert final["run_result"]["stop_reason"] == "research_concluded"
    assert (
        final["run_result"]["evaluated_rounds"]
        == final["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
    )
    assert not list((campaign / "llm_traces").glob("*.json"))
    assert files(campaign / "champions/champion_v1") == files(fixture(key) / "tree")
    if key == "wh":
        assert [(x["subcategory_splits"], x["total_cost"]) for x in result["probes"]] == [
            (1, 6600),
            (2, 8400),
            (2, 8400),
        ]
    else:
        assert all(x["fleet_violation"] == 0 and x["routes"] == 3 for x in result["probes"])
    save(HOME / key / f"{role}-result.json", result)
    print(key, result, flush=True)


def normalized(first, *, keep_import):
    first = deepcopy(first)
    prefix, sep, _ = first["prompt"].rpartition(HEADER)
    assert sep
    first["prompt"] = prefix.removesuffix(GUIDE)
    ctx = first["context"]
    pub = ctx["public_observation"]
    for k in ("cpu_seconds", "wall_seconds", "stored_bytes"):
        pub["usage"].pop(k)
    pub["research_run"].pop("outer_wall_remaining_sec")
    if not keep_import:
        ctx["research_material_index"] = [
            e
            for e in ctx["research_material_index"]
            if not e.get("origin_scope", "").startswith("import-")
        ]
        for entry in ctx["research_material_index"]:
            entry["ref"] = entry["ref"].replace("set-000002/", "set-000001/")
    return first


def verify(key):
    path = HOME / key
    empty, plain, group = [read(path / f"{r}-first.json") for r in ("empty", "plain", "group")]
    assert normalized(empty, keep_import=False) == normalized(plain, keep_import=False)
    assert normalized(plain, keep_import=True) == normalized(group, keep_import=True)
    rows = [read(path / f"{r}-result.json") for r in ("empty", "plain", "group")]
    assert rows[0]["denial"] == "REF_NOT_VISIBLE" and rows[1]["imported"] == rows[2]["imported"] > 0
    assert all(len(row["probes"]) == 3 for row in rows)
    return {"rows": rows, "render_match": True, "provider_calls": 0, "formal_stages": 0}


if __name__ == "__main__":
    os.umask(0o077)
    assert __debug__ and str(SOURCE / "scion") in sys.path
    os.chdir(SOURCE)
    key = sys.argv[1]
    for role in sys.argv[2:]:
        run(key, role)
    save(HOME / key / "passed.json", verify(key))
