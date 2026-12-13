"""Small, synthetic target and evidence counterexamples. No study or solver required."""

import base64
import json
from copy import deepcopy
from pathlib import Path

import focus
import note_visibility
import pytest
from note_visibility import complete
from scion.observation.material_prompt import render_public_data
from scion.problem.public_input import PublicInputError


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
    return path.read_bytes()


def test_same_name_same_total_and_reserialized_equivalent(tmp_path):
    raws = [
        b'{"orders":[9,11],"x":1}',
        b'{"orders":[13,7],"x":1}',
        b'{"x": 1, "orders": [9, 11]}',
        b'{"orders":[9,11],"x":true}',
    ]
    entries = []
    for i, body in enumerate(raws):
        ref = focus.LOCAL if not i else f"previous/{i}.bin"
        put(tmp_path / ref, body)
        e = {"kind": "input", "phase": "public", "ref": ref, "bytes": len(body)}
        if i:
            e.update(origin_scope="import-000001", origin_ref=focus.LOCAL)
        entries.append(e)
    rows = focus.targets(entries, tmp_path, json.loads(raws[0]))
    assert [r["matches_current"] for r in rows] == [True, False, True, False]
    assert rows[2]["scope"] and rows[2]["origin"] == rows[0]["ref"]
    with pytest.raises(ValueError, match="misdirected"):
        focus.targets(entries, tmp_path, json.loads(raws[1]))
    for bad in (
        entries[1:],
        entries + [entries[0]],
        [dict(entries[0], availability="unavailable")],
        [dict(entries[0], origin_ref=focus.LOCAL)],
        [dict(entries[0], ref="../unknown")],
    ):
        with pytest.raises(ValueError):
            focus.targets(bad, tmp_path, json.loads(raws[0]))
    with pytest.raises(PublicInputError):
        focus.instance(b'{"x":1,"x":2}')


def test_old_and_variant_exchange_roles_without_switching_names():
    old = {
        "scope": "import-000001/session-000001",
        "origin": focus.LOCAL,
        "ref": "old",
        "matches_current": False,
    }
    variant = dict(old, origin=focus.VARIANT, ref="variant", matches_current=True)
    assert focus.contrasts([old, variant], "cv-variant")[focus.VARIANT] == "variant"
    with pytest.raises(ValueError, match="wrong historical"):
        focus.contrasts([old, variant], "cv-original")
    old["matches_current"], variant["matches_current"] = True, False
    assert focus.contrasts([old, variant], "cv-original")[focus.LOCAL] == "old"
    for bad in (
        [],
        [old, old, variant],
        [old, dict(variant, scope="import-000002/session-000001")],
    ):
        with pytest.raises(ValueError, match="ambiguous"):
            focus.contrasts(bad, "cv-original")


def snapshot(text):
    question = {"current_question": text}
    public = {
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
        "research_run": {
            **question,
            "run_intent": "investigation",
            "formal_submission_allowed": False,
            "formal_stage_limit": 0,
            "formal_stages_used": 0,
            "provider_calls": {},
            "outer_wall_remaining_sec": 100,
        },
    }
    extra = {"public_observation": public, "research_material_index": []}
    system = focus.CANONICAL + json.dumps({"research_question": question})
    return {
        "system": [{"text": system}],
        "context": {"research_question": question, **extra},
        "prompt": "user " + render_public_data(extra, group_source_rows=True),
        "tool": {"actions": ["observe"]},
    }


def test_only_question_changes_in_both_renderings():
    a = "这批订单"
    b = a + "\n" + focus.REFERENCE
    first = snapshot(a)
    second = snapshot(b)
    control = focus.normalized(first, a)
    assert control == focus.normalized(second, b)
    for key in ("system", "context", "prompt"):
        with pytest.raises(ValueError):
            focus.normalized({**first, key: second[key]}, a)
    second["tool"]["actions"].clear()
    assert control != focus.normalized(second, b)
    second = snapshot(b)
    second["context"]["code"] = "unexpected"
    assert control != focus.normalized(second, b)


def read_result(raw, ref, start=0):
    return {
        "ok": True,
        "action": "read_research",
        "ref": ref,
        "offset": start,
        "next_offset": len(raw),
        "complete": True,
        "total_bytes": len(raw),
        "encoding": "base64",
        "data": base64.b64encode(raw[start:]).decode(),
    }


def test_direct_coverage_is_not_a_suffix_or_a_duplicate():
    item = read_result(b"abcdef", "note", 2)
    assert focus.delivered(item, "note", b"abcdef") == (2, 6)
    assert not complete([(2, 6), (2, 6)], 6)
    assert not complete([(0, 1), (2, 6)], 6)
    assert complete([(2, 6), (0, 3)], 6)
    with pytest.raises(ValueError):
        focus.delivered(item, "note", b"xxxxxx")
    with pytest.raises(ValueError):
        focus.delivered(item, "other", b"abcdef")


def test_a_later_session_read_cannot_deliver_a_note_to_the_original_author(tmp_path, monkeypatch):
    # The two sessions share the same public file, but only the second H reads it.
    monkeypatch.setattr(note_visibility, "PRIOR", tmp_path)
    monkeypatch.setattr(note_visibility, "question", lambda *_: "order")
    monkeypatch.setattr(note_visibility, "verify_question", lambda *_: None)
    name = "slot-01"
    campaign = tmp_path / "runs" / name
    body = put(campaign / "public_research/note", b"testable prediction")
    write = {"action": "write_research", "kind": "note", "content": body.decode()}
    saved = {"action": "write_research", "ok": True, "kind": "note", "ref": "note"}
    get = {"action": "read_research", "ref": "note", "offset": 0, "length": len(body)}
    end = {"action": "conclude_research"}
    steps = [
        (0, [], write),
        (1, [saved], end),
        (0, [], get),
        (1, [read_result(body, "note")], end),
    ]
    paths = []
    for turn, (index, results, response) in enumerate(steps):
        path = campaign / f"llm_traces/{turn}.json"
        put(
            path,
            {
                "ok": True,
                "request_kind": "hypothesis_research_turn",
                "structured_context": {
                    "hypothesis_research": {"turn_index": index},
                    "public_observation": {"tool_results": results},
                },
                "user_prompt": json.dumps(results),
                "system_blocks": [],
                "response": response,
            },
        )
        paths.append(str(path))
    row = {"run_ref": name, "pair": "cv", "role": "group", "campaign_dir": str(campaign)}
    disposition = {"run_ref": name, "trace_refs": paths, "costs": {"physical_calls": 4}}
    out = note_visibility.inspect(row, disposition)
    assert out["sessions"] == 2
    (note,) = out["notes"]
    assert note["reads"] == [] and note["arrived"] is None and not note["next_has_body"]
    with pytest.raises(ValueError, match="missing traces"):
        note_visibility.inspect(row, dict(disposition, trace_refs=paths[1:]))


@pytest.fixture
def observed(tmp_path):
    e = tmp_path / "o1"
    addr = "o1/checker.result"
    req = {
        "action": "observe",
        "mode": "subject_run",
        "source_role": "current",
        "input_ref": focus.LOCAL,
        "public_args": {},
        "seed": 17,
        "limits": {"cpu_seconds": 7},
    }
    src = {"role": "current"}
    view = {
        "mode": "subject_run",
        "ref": "o1/public.json",
        "request_ref": "o1/public_request.json",
        "source_condition": src,
        "execution": "completed",
        "capture": "complete",
        "data": "valid",
        "output_refs": [addr],
        "usage": {"started_subjects": 1, "started_checkers": 1},
    }
    run = {"started": True, "returncode": 0, "reason_code": "COMPLETED"}
    inp = {"demand": 54}
    put(tmp_path / focus.LOCAL, inp)
    put(e / "public.json", view)
    put(
        e / "record.json",
        {
            **{k: view[k] for k in ("mode", "execution", "capture", "data")},
            "source_condition": src,
            "usage": {"subject": run, "checker": run},
            "requested_limits": req["limits"],
        },
    )
    put(e / "public_request.json", req)
    put(
        e / "input/request.json",
        {"instance": inp, "public_args": {}, "seed": 17, "source_config": {}},
    )
    put(e / "input/instance.json", inp)
    put(e / "subject/a.py", b"abc")
    put(e / "subject.result", {"outcome": "returned", "solution": [1]})
    put(e / "checker_input/request.json", {"instance": inp, "solution": [1]})
    raw = put(
        e / "checker.result",
        {"feasibility": "pass", "consistency": "pass", "recomputed_objective": {"distance": 599}},
    )
    return (
        tmp_path,
        req,
        dict(view, action="observe", ok=True),
        read_result(raw, addr),
        {Path("a.py"): b"abc"},
    )


@pytest.mark.parametrize(
    "bad", ["status", "other", "suffix", "different", "solution", "missing_start", "source", "role"]
)
def test_receiving_this_measurement_requires_matching_input_and_result(observed, bad):
    assert focus.measured(*observed) == {"distance": 599}
    root, req, view, item, tree = deepcopy(observed)
    if bad == "status":
        item = view
    elif bad == "other":
        item["ref"] = "o2/checker.result"
    elif bad == "suffix":
        item = read_result((root / item["ref"]).read_bytes(), item["ref"], 1)
    elif bad == "different":
        put(root / focus.LOCAL, {"demand": 48})
    elif bad == "solution":
        put(root / "o1/checker_input/request.json", {"instance": {"demand": 54}, "solution": [2]})
    elif bad == "missing_start":
        rec = focus.read(root / "o1/record.json")
        rec["usage"]["checker"]["started"] = False
        put(root / "o1/record.json", rec)
    elif bad == "source":
        put(root / "o1/subject/a.py", b"xyz")
    else:
        req["source_role"] = "base"
    with pytest.raises(ValueError):
        focus.measured(root, req, view, item, tree)


@pytest.mark.parametrize("subdir", ["subject", "checker", "runner"])
def test_removing_file_is_not_a_matching_projection(tmp_path, monkeypatch, subdir):
    monkeypatch.setattr(focus, "PRIOR", tmp_path)
    old = tmp_path / "runs/slot-06/public_research/observation-000001"
    public = tmp_path / "public"
    new = public / "observation-000001"
    tree = {Path("a.py"): b"abc", Path("b.py"): b"xyz"}
    for folder in (old, new):
        put(folder / "source_files.json", [str(k) for k in tree])
        for path, data in tree.items():
            put(folder / "subject" / path, data)
            put(folder / "checker" / path, data)
            put(folder / "runner" / path, data)
    put(
        public / "session-000001-index.json",
        {
            "usage": {
                "started_subjects": 1,
                "started_checkers": 1,
                "started_analyses": 0,
                "wall_seconds": 1,
                "cpu_seconds": 1,
            }
        },
    )
    args = (public, "cv", tree, [{"check": "observation-000001/checker.result"}])
    focus.verify_workspaces(*args)
    (new / subdir / "a.py").unlink()
    with pytest.raises(ValueError, match="incomplete"):
        focus.verify_workspaces(*args)
