"""Synthetic dispatch sequences for the retrospective only."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from p6_hypothesis_transfer.audit import (
    HEADER,
    C,
    H,
    _contains,
    _handoff,
    audit,
    audit_slot,
)

ROOT = Path(
    "/home/clawd/research/scion-experiments/v05-p6-decision-pilot-sol62-20261228"
)


def block(title, obj):
    return {"text": f"## Direct V3 Canonical {title}\n" + json.dumps(obj)}


def pair():
    hypothesis = {
        "action": "modify",
        "change_locus": "algorithm",
        "target_file": "example.py",
        "hypothesis_text": "试一次反向选择",
        "expected_effect": "应能降低开销",
        "target_weakness": "方向未选择",
        "predicted_direction": "improve",
    }
    basis = {
        "observable_prediction": '更快 "一倍"\n耗时减半',
        "falsification_condition": "耗时增加",
    }
    step = {
        "contract_passed": True,
        "selected_hypothesis_research_basis": {**basis, "history_review": []},
        "hypothesis": {
            k: hypothesis[k] for k in ("action", "change_locus", "target_file")
        }
        | {"text": hypothesis["hypothesis_text"]},
    }
    src = {"research_question": {"current_question": "哪个方向？"}}
    h = {
        "request_kind": H,
        "structured_context": src,
        "system_blocks": [block("Hypothesis Evidence", src)],
        "response": {
            "action": "finalize_hypothesis",
            "hypothesis": hypothesis,
            "research_basis": basis,
        },
    }
    dst = {
        "approved_hypothesis": deepcopy(hypothesis),
        "code_research": {"turn_index": 0},
    }
    c = {
        "request_kind": C,
        "structured_context": dst,
        "system_blocks": [block("Code Context", dst)],
        "user_prompt": "test",
    }
    return h, c, step


def setup_slot(root, traces, steps):
    slot = "slot-01"
    base = root / "runs" / slot
    row = {
        "slot": slot,
        "arm": "A",
        "question": "哪个方向？",
        "run_ref": "r1",
        "campaign_dir": str(base),
    }
    (base / "llm_traces").mkdir(parents=True)
    paths = []
    for i, t in enumerate(traces):
        p = base / "llm_traces" / f"{i}.json"
        p.write_text(json.dumps({"ok": True, "attempt_index": 0, **t}))
        paths.append(str(p))
    (base / "campaign_summary.json").write_text(
        json.dumps({"campaign_id": slot, "steps": steps})
    )
    return row, {
        "run_ref": "r1",
        "trace_refs": paths,
        "costs": {"physical_calls": len(paths)},
    }


def test_finalization_is_not_approval(tmp_path):
    h, c, step = pair()
    invalid = deepcopy(h)
    invalid["response"]["hypothesis"]["target_file"] = "another.py"
    row, record = setup_slot(
        tmp_path, [invalid, h, c], [step, {"contract_passed": None}]
    )
    result = audit_slot(tmp_path, row, record)
    assert result["submitted"] == 2
    (first,) = result["pairs"]
    assert first["h"] == 2 and first["c"] == 3
    assert first["expected_effect"] and not first["current_question"]
    assert not first["observable_prediction"] and not first["falsification_condition"]


def test_literal_only_does_not_join_or_infer(tmp_path):
    h, c, step = pair()
    text = h["response"]["research_basis"]["observable_prediction"]
    assert not _contains(text.splitlines(keepends=True), text)
    assert not _contains("速度加倍，耗时减半", text)
    for obj in (
        c["structured_context"]["approved_hypothesis"],
        h["response"]["hypothesis"],
    ):
        obj["expected_effect"] = text + "，还要测"
    c["system_blocks"] = [block("Code Context", c["structured_context"])]
    row, record = setup_slot(tmp_path, [h, c], [step])
    assert audit_slot(tmp_path, row, record)["pairs"][0]["observable_prediction"]


@pytest.mark.parametrize(
    "bad",
    [
        "unapproved",
        "unrelated",
        "wrong_step",
        "missing",
        "link",
        "cross_slot",
        "cross_row",
        "wrong_basis",
        "not_first",
        "missing_approval",
        "render",
        "user",
        "no_dispatch",
        "nonterminal_h",
        "out_of_order",
    ],
)
def test_never_substitute_for_missing_sources(tmp_path, bad):
    h, c, step = pair()
    traces = [h, c]
    if bad == "unapproved":
        step["contract_passed"] = False
    elif bad == "unrelated":
        h["response"]["hypothesis"]["expected_effect"] = "相反"
    elif bad == "wrong_step":
        step["hypothesis"]["text"] = "another proposal"
    elif bad == "wrong_basis":
        step["selected_hypothesis_research_basis"]["observable_prediction"] = (
            "another prediction"
        )
    elif bad == "not_first":
        c["structured_context"]["code_research"]["turn_index"] = 1
    elif bad == "missing_approval":
        step["selected_hypothesis_research_basis"] = {}
    elif bad == "render":
        c["system_blocks"] = []
    elif bad == "user":
        c["user_prompt"] = HEADER + "{}"
    elif bad == "no_dispatch":
        traces.pop()
    elif bad == "nonterminal_h":
        h["response"]["action"] = "read_source"
    elif bad == "out_of_order":
        traces.reverse()
    row, record = setup_slot(tmp_path, traces, [step])
    first = Path(record["trace_refs"][0])
    if bad == "missing":
        first.unlink()
    if bad == "cross_slot":
        row["campaign_dir"] = str(tmp_path / "runs/slot-02")
    if bad == "cross_row":
        record["run_ref"] = "r2"
    if bad == "link":
        moved = first.rename(tmp_path / "moved")
        first.symlink_to(moved)
    with pytest.raises((ValueError, FileNotFoundError)):
        audit_slot(tmp_path, row, record)


@pytest.mark.parametrize(
    "bad", [None, "missing", "extra", "wrong_scope", "different", "origin", "absent"]
)
def test_selected_files_are_not_dereferenced_from_another_scope(tmp_path, bad):
    h, c, _ = pair()
    src = h["structured_context"]["research_material_index"] = []
    dst = c["structured_context"]["research_material_index"] = []
    refs = c["structured_context"]["research_handoff"] = []
    public = tmp_path / "public_research"
    (public / "observation-000001").mkdir(parents=True)
    (public / "handoff-000001").mkdir()
    for i, name in enumerate(["public.json", "public_request.json", "checker.result"]):
        orig = f"observation-000001/{name}"
        ref = f"handoff-000001/{i:06d}.bin"
        src.append({"ref": orig, "bytes": 1, "phase": "hypothesis"})
        refs.append(ref)
        dst.append(dict(src[-1], ref=ref, origin_ref=orig))
        for path in (orig, ref):
            (public / path).write_bytes(b"x")
    h["response"]["handoff_observations"] = [src[0]["ref"]]
    if bad == "missing":
        (public / refs[0]).unlink()
    if bad == "extra":
        refs.append("unused")
    if bad == "wrong_scope":
        src[0]["origin_scope"] = "session-000001"
    if bad == "different":
        (public / refs[2]).write_bytes(b"y")
    if bad == "origin":
        dst[1]["origin_ref"] = src[0]["ref"]
    if bad == "absent":
        h["response"].pop("handoff_observations")
    (public / "handoff-000001/index.json").write_text(json.dumps(dst))
    if bad:
        with pytest.raises((ValueError, FileNotFoundError)):
            _handoff(tmp_path, h, c["structured_context"])
    else:
        assert _handoff(tmp_path, h, c["structured_context"]) == 3


@pytest.mark.skipif(not ROOT.is_dir(), reason="private pilot archive unavailable")
def test_original_pilot():
    result = audit(ROOT)
    groups = result["groups"]
    assert [groups[k]["paired"] for k in ("A", "B", "C")] == [17, 20, 16]
    assert [groups[k]["current_question"] for k in ("A", "B", "C")] == [0, 20, 16]
    total = groups["all"]
    assert (total["submitted"], total["paired"], total["expected_effect"]) == (
        62,
        53,
        53,
    )
    assert total["observable_prediction"] == total["falsification_condition"] == 0
    assert [
        (s["slot"], p["h"], p["c"], p["handoff_files"])
        for s in result["slots"]
        for p in s["pairs"]
        if p["handoff_files"]
    ] == [("slot-10", 12, 13, 3)]
