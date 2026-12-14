"""Synthetic faults only. Never issue a provider call or evaluate a candidate."""

import base64
import json

import pytest

from . import retrospective as r


def turn(i, start=0, end=5, ref="checker", **kw):
    note = {
        "action": "read_research",
        "ok": True,
        "ref": ref,
        "offset": start,
        "next_offset": end,
        "total_bytes": 5,
        "complete": end == 5,
    }
    return {"id": i, "session": "C2", "revision": 1, "success": True, "arrived": [note]} | kw


def read(events):
    return r.coverage(events, "C2", "checker", 2, 1)


def test_reverse_order_completed_at_decision():
    assert read([turn(1, 3), turn(2, 0, 3)]) == {"status": "full", "at": 2}


@pytest.mark.parametrize(
    "first",
    [
        turn(1, 0, 2),
        turn(1, 0, 3, ref="other"),
        turn(1, session="H1"),
        turn(1, session="C4"),
        turn(1, revision=2),
        turn(1, success=False),
    ],
)
def test_no_splicing(first):
    assert read([first, turn(2, 3), turn(3)])["status"] == "partial"


def test_overlap_gap_and_empty_tail():
    assert read([turn(0, 0, 2), turn(1, 0, 2), turn(2, 3)])["status"] == "partial"
    assert read([turn(2, 5)])["status"] == "unread"


@pytest.mark.parametrize(
    "item",
    [
        {"ok": True, "action": "observe", "data": "valid", "output_refs": ["checker"]},
        {"ok": True, "action": "test_patch", "score": 738},
        {"ok": True, "action": "search_research", "matches": [{"ref": "checker"}]},
        {"ok": False, "action": "read_research", "ref": "checker"},
    ],
)
def test_non_reads(item):
    assert read([turn(2, arrived=[item])])["status"] == "unread"


def test_wrong_bytes_before_coverage(tmp_path):
    (tmp_path / "checker").write_bytes(b"score")
    item = turn(1)["arrived"][0] | {
        "encoding": "base64",
        "data": base64.b64encode(b"other").decode(),
    }
    with pytest.raises(ValueError, match="byte range"):
        r.evidence.feedback(tmp_path, {"checker": {"bytes": 5}}, item, tmp_path, "T001")


def test_selected_originals():
    all_files = {
        "obs/" + name: {"status": "full"}
        for name in ("public_request.json", "public.json", "checker.result")
    }
    assert r.originals(all_files, "obs")
    assert not r.originals(
        {"note": {"status": "full"}, "obs/analysis.result": {"status": "full"}}, "obs"
    )
    checker = all_files.pop("obs/checker.result")
    assert not r.originals(all_files | {"older/checker.result": checker}, "obs")
    assert not r.originals(all_files | {"obs/checker.result": {"status": "partial"}}, "obs")


CASE = {
    "seed": 29,
    "public_args": {"time_limit_sec": 2, "max_iterations": 150},
    "instance": {"n": 1},
}
OBS = CASE | {
    "id": "d",
    "condition": {"role": "draft", "source_ref": "session-000002/draft", "draft_revision": 1},
    "execution": "completed",
    "capture": "complete",
    "data": "valid",
    "independent_check": True,
    "same_config": True,
    "current": True,
    "changed": ["algo.py"],
    "outer_wall_limit": 7,
}
SENT = {
    "revision": 1,
    "observation": "d",
    "matches_screened_projection": True,
    "exported_revision": True,
}


def test_solver_budget_not_outer_wall():
    actual = CASE | {
        "outer_wall_limit": 5,
        "public_args": {"time_limit_sec": 2.0, "max_iterations": 150},
    }
    assert r.matched(OBS, CASE, actual, [SENT], 1)


@pytest.mark.parametrize(
    "edit",
    [
        {"seed": 30},
        {"seed": True},
        {"public_args": {"time_limit_sec": 3, "max_iterations": 150}},
        {"public_args": {"time_limit_sec": 2, "max_iterations": 151}},
        {"public_args": {"time_limit_sec": True, "max_iterations": 150}},
        {"instance": {"n": 2}},
        {"instance": {"n": True}},
    ],
)
def test_wrong_runtime_conditions(edit):
    assert not r.matched(OBS, CASE, CASE | edit, [SENT], 1)


@pytest.mark.parametrize(
    "edit",
    [
        {"same_config": False},
        {"current": False},
        {"changed": []},
        {"execution": "limited"},
        {"capture": "partial"},
        {"data": "invalid"},
        {"independent_check": False},
        {"condition": OBS["condition"] | {"draft_revision": 2}},
        {"condition": OBS["condition"] | {"source_ref": "session-000004/draft"}},
    ],
)
def test_invalid_comparison(edit):
    assert not r.matched(OBS | edit, CASE, CASE, [SENT], 1)


@pytest.mark.parametrize(
    "edit",
    [
        {"revision": 2},
        {"matches_screened_projection": False},
        {"exported_revision": False},
        {"observation": "old"},
    ],
)
def test_submission_binding(edit):
    assert not r.matched(OBS, CASE, CASE, [SENT | edit], 1)


def test_all_repeats():
    assert r.contrast([{"distance": 774}, {"distance": 785}], {"distance": 780}) == [
        {"distance": -6},
        {"distance": 5},
    ]


def test_not_reachable(tmp_path, monkeypatch):
    monkeypatch.setattr(r.h, "ROOT", tmp_path)
    data = tmp_path / "inputs/cvrp/formal-data"
    data.mkdir(parents=True)
    case = data / "sample.vrp"
    case.write_text("DIMENSION : 22\n")
    (tmp_path / "metrics.json").write_text(json.dumps({"case_ids": [str(case)]}))
    source = tmp_path / "tree/policies/baseline_modules/scheduler.py"
    source.parent.mkdir(parents=True)
    source.write_text("if 0 < self.max_routes <= instance.customer_count <= 20: ...")
    result = r.scope(tmp_path, {"screened_tree": "tree", "stage": {"metrics": "metrics.json"}})
    assert result == {"customers": [21], "within_20": 0}
