"""No model, solver, experiment files or formal data needed."""

import base64
import json
from pathlib import Path

import hc_check as hc
import pytest


def read_context(r):
    return {
        "code_research": {"tool_results": [{"result_available_in": "public_observation"}]},
        "public_observation": {"phase": "code", "tool_results": [r]},
    }


def test_legal_handoff_is_an_independent_copy(tmp_path):
    ref = "handoff-000001/000000.bin"
    entry = {"ref": ref, "origin_ref": "a", "kind": "note"}
    ctx = {"research_handoff": [ref], "research_material_index": [{"ref": hc.LOCAL}, entry]}
    hc.save(tmp_path / "handoff-000001/index.json", [entry])
    (tmp_path / "a").write_bytes(b"text")
    copy = tmp_path / ref
    copy.write_bytes(b"text")
    assert hc.handoff(ctx, "a", tmp_path) == ref
    copy.unlink()
    copy.hardlink_to(tmp_path / "a")
    with pytest.raises(ValueError, match="bad handoff"):
        hc.handoff(ctx, "a", tmp_path)


@pytest.mark.parametrize("field", ["dependencies", "supersedes_ref"])
def test_handoff_cannot_smuggle_in_history(tmp_path, field):
    ref = "handoff-000001/000000.bin"
    entry = {"ref": ref, "origin_ref": "a", "kind": "note", field: "unselected"}
    ctx = {"research_handoff": [ref], "research_material_index": [{"ref": hc.LOCAL}, entry]}
    with pytest.raises(ValueError, match="bad handoff"):
        hc.handoff(ctx, "a", tmp_path)


@pytest.mark.parametrize("leak", ["history", "index", "prompt"])
def test_c_projection_excludes_history(leak):
    ctx = read_context({})
    ctx.update(
        research_handoff=["selected"], research_material_index=[{"phase": "public", "ref": hc.LOCAL}]
    )
    if leak == "history":
        ctx["prior_research_history"] = ["old"]
    if leak == "index":
        ctx["research_material_index"].append({"phase": "hypothesis", "ref": "old"})
    shown = {k: v for k, v in ctx.items() if k != "code_research"}
    if leak == "prompt":
        shown["prior_research_history"] = ["old"]
    with pytest.raises(ValueError, match="prompt differs|general history"):
        hc.inspect_context({"context": ctx, "prompt": hc.focus.HEADER + json.dumps(shown)})


@pytest.mark.parametrize("mutation", ["offset", "bytes", "ref", "complete"])
def test_readback_must_match_requested_body(tmp_path, mutation):
    (tmp_path / "check").write_bytes(b"checked")
    result = {
        "action": "read_research",
        "ok": True,
        "ref": "check",
        "offset": 0,
        "next_offset": 7,
        "encoding": "base64",
        "data": base64.b64encode(b"checked").decode(),
        "complete": True,
        "total_bytes": 7,
    }
    if mutation == "offset":
        result.update(offset=1, data=base64.b64encode(b"hecked").decode())
    elif mutation == "bytes":
        result["data"] = base64.b64encode(b"changed").decode()
    elif mutation == "ref":
        result["ref"] = "other"
    else:
        result["complete"] = False
    generator = hc.fetch(tmp_path, "check")
    next(generator)
    with pytest.raises(ValueError):
        generator.send(read_context(result))


def test_refusal_cannot_return_body():
    reply = {"action": "read_research", "ok": False, "reason_code": "REF_NOT_VISIBLE"}
    assert hc.feedback(read_context(reply), "read_research", "REF_NOT_VISIBLE") == reply
    with pytest.raises(ValueError):
        hc.feedback(read_context(dict(reply, data="data")), "read_research", "REF_NOT_VISIBLE")


@pytest.mark.parametrize("key", ["cv", "wh"])
def test_revisions_against_original_and_same_conditions(tmp_path, monkeypatch, key):
    path = tmp_path / "fixtures" / key / "current/tree" / hc.TARGET[key]
    path.parent.mkdir(parents=True)
    source = "from __future__ import annotations\n" + hc.CHANGE[key][0]
    path.write_text(source)
    monkeypatch.setattr(hc, "PRIOR", tmp_path)
    values = []
    for bad in (True, False):
        p = hc.revision(key, bad)["patch"]
        assert source.count(p["old_string"]) == 1 and p["file_path"] == hc.TARGET[key]
        values.append(source.replace(p["old_string"], p["new_string"]))
    assert values[0].replace("import json\n", "") == values[1] != source
    spec = {"seed": 29, "public_args": {"time_limit_sec": 0.25}}
    assert dict(hc.subject(spec, "draft"), source_role="base") == hc.subject(spec, "base")


@pytest.mark.parametrize("which", ["runner", "checker", "subject"])
def test_execution_is_the_complete_declared_tree(tmp_path, monkeypatch, which):
    prior = tmp_path / "prior/observation-000001"
    actual = tmp_path / "actual"
    monkeypatch.setattr(hc, "original", lambda _: tmp_path / "prior/continuity")
    for d in (prior, actual):
        for name in ("runner", "checker", "subject"):
            (d / name).mkdir(parents=True)
            (d / name / "code.py").write_bytes(b"original")
        hc.save(d / "source_files.json", ["code.py"])
    tree = {Path("code.py"): b"original"}
    hc.verify_sources("cv", actual, tree, "base")
    (actual / which / "code.py").write_bytes(b"mutated")
    with pytest.raises(ValueError):
        hc.verify_sources("cv", actual, tree, "base")
