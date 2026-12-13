"""Synthetic first-turn and exposure counterexamples. No campaign or generator."""

import importlib.util
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest
from scion.observation.material_prompt import render_public_data


def load_local(name):
    spec = importlib.util.spec_from_file_location(
        "local_" + name, Path(__file__).with_name(name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


exercise = load_local("exercise")
exposure = load_local("exposure_check")


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())


def snapshot(text, imported):
    run = {
        "current_question": text,
        "run_intent": "investigation",
        "formal_submission_allowed": False,
        "formal_stage_limit": 0,
        "formal_stages_used": 0,
        "provider_calls": {},
        "outer_wall_remaining_sec": 100,
    }
    capability = {
        "schema_version": 1,
        "phase": "hypothesis",
        "input_description": "",
        "args_description": "",
        "observation_enabled": True,
        "materials_enabled": True,
        "limits": {},
        "usage": {"stored_bytes": 15, "wall_seconds": 1, "cpu_seconds": 1},
        "remaining_actions": 10,
        "tool_results": [],
        "research_run": run,
    }
    item = {
        "kind": "source",
        "ref": "continuity/files/set-000001/000000.bin",
        "bytes": 42,
        "phase": "hypothesis",
        "source_condition": None,
        "origin_scope": "retained-000001",
    }
    entries = [item]
    if imported:
        entries = [
            dict(item, origin_scope="import-000001/source"),
            dict(item, ref="continuity/files/set-000002/000000.bin"),
        ]
    data = {"public_observation": capability, "research_material_index": entries}
    question = {"current_question": text}
    return {
        "context": {"research_question": question, **data},
        "prompt": "prefix " + render_public_data(data, group_source_rows=True),
        "tool": {"actions": ["observe"]},
        "system": [
            {"text": exercise.focus.CANONICAL + json.dumps({"research_question": question})}
        ],
    }


def test_only_target_changed_in_a_and_only_imports_in_b():
    plain, named = "orders", "orders\n" + exercise.focus.REFERENCE
    aa, ab = snapshot(plain, True), snapshot(named, True)
    ba = snapshot(named, False)
    control = exercise.control
    assert control(aa, plain, "a") == control(ab, named, "a")
    assert control(ba, named, "a") != control(ab, named, "a")
    assert control(ba, named, "b") == control(ab, named, "b")
    assert control(aa, plain, "b") != control(ab, named, "b")
    altered = deepcopy(ab)
    altered["tool"]["actions"] = []
    for study in ("a", "b"):
        assert control(ab, named, study) != control(altered, named, study)
        with pytest.raises(ValueError):
            control(dict(ab, prompt=ba["prompt"]), named, study)


def test_argv_is_isolated_and_plan_unmodified():
    args = [
        "python",
        "-B",
        "-m",
        "scion.cli.main",
        "run",
        "--campaign-dir",
        "real",
        "--stop-on-proxy-unavailable",
    ]
    row = {"argv": args.copy(), "campaign_dir": "real"}
    assert exercise.argv_for(row, "exercise") == [*args[4:6], "exercise", args[-1], "--mock-llm"]
    assert row["argv"] == args
    with pytest.raises(ValueError):
        exercise.argv_for(row, "real")


def test_imports_require_all_bytes_and_dependencies(tmp_path):
    prior, public = tmp_path / "prior", tmp_path / "public"
    original = {
        "ref": "files/1",
        "kind": "note",
        "origin_ref": "note",
        "origin_scope": "session",
        "dependencies": [],
        "bytes": 3,
    }
    row = dict(
        original,
        ref="continuity/files/set-000001/000000.bin",
        origin_scope="import-000001/session",
        reference_origins=[{"ref": "files/1", "scope": "import-000001"}],
        availability="available",
        source_availability="projection_only",
        missing_dependencies=[],
    )
    put(prior / "index.json", {"entries": [original]})
    put(prior / original["ref"], b"abc")
    put(public / row["ref"], b"abc")
    assert exercise.verify_import(public, [row], prior) == 1
    with pytest.raises(ValueError):
        exercise.verify_import(public, [row], None)
    with pytest.raises(ValueError):
        exercise.verify_import(public, [], prior)
    with pytest.raises(ValueError):
        exercise.verify_import(public, [dict(row, dependencies=["other"])], prior)
    put(public / row["ref"], b"xyz")
    with pytest.raises(ValueError):
        exercise.verify_import(public, [row], prior)


@pytest.mark.parametrize("fault", ["checker", "request", "supplied", "missing"])
def test_execution_requires_same_instance(tmp_path, fault):
    root = tmp_path / "observation-000001"
    body = {"n": 1}
    paths, counters, unknown = set(), Counter(), set()
    put(
        root / "record.json",
        {"usage": {"subject": {"started": True}, "checker": {"started": True}}},
    )
    put(root / "public_request.json", {"input_ref": "order"})
    put(tmp_path / "order", body)
    put(root / "input/instance.json", body)
    put(root / "input/request.json", {"instance": body})
    put(root / "checker_input/request.json", {"instance": body})
    exposure.actual_inputs(tmp_path, paths, unknown, counters)
    assert paths == {root / "input/instance.json"} and not unknown
    assert counters == {"subject": 1, "checker": 1}
    if fault == "missing":
        (root / "input/instance.json").unlink()
        exposure.actual_inputs(tmp_path, set(), unknown, counters)
        assert unknown == paths
        return
    other = {"n": True}
    if fault == "supplied":
        put(tmp_path / "order", other)
    else:
        where = "checker_input" if fault == "checker" else "input"
        put(root / where / "request.json", {"instance": other})
    with pytest.raises(ValueError):
        exposure.actual_inputs(tmp_path, set(), unknown, counters)
