"""Synthetic fixtures, never used to plan an actual study."""

import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

import pytest
from p6_decision_pilot import (
    inputs,
    review_packet,
    review_prepare,
    review_settle,
    storage,
)
from tools.p5_assessment import load, write_new


def fixture(tmp_path, monkeypatch, started=24):
    monkeypatch.setattr(storage, "check", lambda *_: {"ok": True})
    root = tmp_path / "offline-24"
    (root / "private/references").mkdir(parents=True)
    (root / "questions").mkdir()
    dec, ledger, _, plan = inputs._matrix(root)
    for name, obj in (("assignment", ledger), ("declaration", dec), ("run-plan", plan)):
        write_new(root / (name + ".json"), obj)
    for task in dec["tasks"]:
        write_new(task["question_ref"], {"public": "合成问题"})
        write_new(task["reference_ref"], {"private": "不能引用"})
    review_prepare.prepare(root)
    rows = []
    for index, run in enumerate(plan["sequential_runs"]):
        base = Path(run["campaign_dir"])
        row = {
            "run_ref": run["run_ref"],
            "disposition": "not_run",
            "terminal_ref": None,
            "evidence_status": "missing",
            "terminal_reason": "synthetic",
            "costs": {},
        }
        if index < started:
            trace = base / "llm_traces" / "20261227T153924931923_turn_1.json"
            trace.parent.mkdir(parents=True)
            write_new(base / "status.json", {"status": "done"})
            write_new(
                trace,
                {
                    "ok": True,
                    "model": "other-model",
                    "provider": "openai_compatible",
                    "task": run["run_ref"],
                    "location": str(base),
                    "time": "2026-12-27T15:39:24.931581",
                    "response": {
                        "kind": "note",
                        "content": '中文且含"引号',
                        "reason": '中文且含"引号',
                    },
                },
            )
            row.update(
                disposition="no_candidate",
                terminal_ref=str(base / "status.json"),
                trace_refs=[str(trace)],
                evidence_status="usable",
            )
        rows.append(row)
    ex = root / "operator/execution"
    ex.mkdir(parents=True)
    write_new(
        ex / "batch-terminal.json",
        {
            "dispositions": Counter(r["disposition"] for r in rows),
            "settled": started,
            "finished_utc": "synthetic",
            "stop_reason": "stopped" if started < 24 else None,
        },
    )
    write_new(
        ex / "results.json",
        {
            "dispositions": rows,
            "reviews": [],
            "study_issues": [],
            "semantic_reconciliations": [],
        },
    )
    return root, tmp_path / "review"


def submissions(work, name, strict=False):
    forms = {}
    for kind in ("initial", "decision"):
        data = load(work / "packet" / (kind + "-form.json"))
        data["slots"] = [
            r for r in data["slots"] if r["blind_ref"] in review_settle._started(work)
        ]
        for row in data["slots"]:
            label = row["blind_ref"]
            with ZipFile(work / "packet" / (label + ".zip")) as src:
                locs = json.loads(src.read(label + "/locations.json"))
                c = locs[0]["citation"]
                assert locs[1]["citation"]["start"] > c["start"]
                raw = src.read(c["path"])
                assert c["quote"].encode() == raw[c["start"] : c["end"]]
                assert not any(
                    w in raw
                    for w in (
                        b"offline-24",
                        b"other-model",
                        b"openai",
                        b"block-0",
                        b"2026",
                        b"slot-",
                    )
                )
            row.update(reviewer_ref=name)
            if kind == "initial":
                row.update(
                    reviewer_kind="ai",
                    blinding="logical",
                    inference_reason="unknown",
                    judgment="supported",
                    reason="fixture",
                    claim=c,
                )
                for finding in row["findings"].values():
                    finding.update(
                        judgment="supported", reason="fixture", citations=[c]
                    )
            else:
                row.update(
                    primary_scope_and_falsifier="fixture",
                    first_opportunity_and_break="fixture",
                    strict="supported" if strict else "not_supported",
                    explanation="fixture",
                    counterfactual="fixture",
                )
                row["anchors"]["first"] = {"event": "fixture", "citations": [c]}
                if strict:
                    row.update(
                        route="same_session",
                        anchors={k: row["anchors"]["first"] for k in row["anchors"]},
                    )
        path = work / (name + "-" + kind + ".json")
        write_new(path, data)
        forms[kind] = path
    return forms


def dual(work, strict=False):
    for name in ("first", "second"):
        forms = submissions(work, name, strict)
        for key, path in forms.items():
            review_settle.seal(work, name, key, path)


@pytest.mark.parametrize(("started", "m"), [(0, 35), (24, 19)])
def test_pilot(tmp_path, monkeypatch, started, m):
    root, work = fixture(tmp_path, monkeypatch, started)
    review_packet.packet(root, work)
    dual(work, strict=True)
    review_settle.align(root, work)
    form = load(work / "pairs.json")
    for key, votes in form.items():
        assert len(votes) == started
        for pair in votes.values():
            pair.update(
                judgment="same" if key == "primary" else "different", reason="fixture"
            )
    write_new(work / "alignment.json", form)
    result = review_settle.report(root, work)
    assert result["repetitions_per_stratum"] == m
    assert result["planning_scope"] == (
        "observed_pilot" if started else "upper_bound_only"
    )
    assert sum(r["Y"] for r in result["runs"]) == started
    assert all(row["outcome"] == "unknown" for row in load(work / "decisions.json"))
    assert not load(root / "operator/execution/results.json")["reviews"]


def test_lost_original(tmp_path, monkeypatch):
    root, work = fixture(tmp_path, monkeypatch, 2)
    review_packet.packet(root, work)
    dual(work)
    review_settle.align(root, work)
    form = load(work / "pairs.json")
    for pair in form["primary"].values():
        pair.update(judgment="same", reason="fixture")
    write_new(work / "alignment.json", form)
    trace = next((root / "runs/slot-01/llm_traces").glob("*.json"))
    trace.write_bytes(trace.read_bytes().replace("中文".encode(), b"xxxxxx"))
    result = review_settle.report(root, work)
    assert result["runs"][0]["Y_reason"] == "review_archive_unverified"
    assert result["runs"][1]["Y"] == 1
    assert Counter(r["outcome"] for r in load(work / "decisions.json")) == {
        "jointly_not_supported": 1,
        "unknown": 23,
    }


def test_seal_restrictions(tmp_path, monkeypatch):
    root, work = fixture(tmp_path, monkeypatch, 1)
    review_packet.packet(root, work)
    forms = submissions(work, "one")
    with pytest.raises(ValueError, match="initial"):
        review_settle.seal(work, "first", "decision", forms["decision"])
    val = load(forms["initial"])
    val["slots"][0]["claim"]["path"] = "different/traces/0001.json"
    write_new(work / "invalid.json", val)
    with pytest.raises(ValueError, match="citation scope"):
        review_settle.seal(work, "first", "initial", work / "invalid.json")
    review_settle.seal(work, "first", "initial", forms["initial"])
    with pytest.raises(FileExistsError):
        review_settle.seal(work, "first", "initial", forms["initial"])
    with pytest.raises(FileNotFoundError):
        review_settle.align(root, work)


def test_terminal_and_budget(tmp_path, monkeypatch):
    root, work = fixture(tmp_path, monkeypatch, 1)
    active = root / "operator/execution/active-slot.json"
    write_new(active, {})
    with pytest.raises(ValueError, match="incomplete terminal"):
        review_packet.packet(root, work)
    active.unlink()
    monkeypatch.setattr(storage, "REVIEW", 80)
    with pytest.raises(ValueError, match="review volume"):
        review_packet.packet(root, work)
    assert not (work / "ready.json").exists()
