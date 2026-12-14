"""D4 checks over small fabricated readbacks. No execution, provider or external files."""

from copy import deepcopy

import pytest

from . import exercise as x

CASE = {"name": "example", "seed": 29, "public_args": {"time_limit_sec": 0.25}}


def selection():
    parts = x.originals("observation-000001")
    refs = [f"handoff-000001/{n:06}.bin" for n in range(3)]
    entries = [{"ref": x.h.LOCAL}]
    for origin, ref, kind in zip(parts, refs, ("request", "observation", "output"), strict=True):
        entries.append(
            {
                "origin_ref": origin,
                "ref": ref,
                "kind": kind,
                "phase": "hypothesis",
                "source_condition": dict(x.H_CURRENT),
            }
        )
    return {"research_handoff": refs, "research_material_index": entries}, parts


def test_selected_only():
    ctx, parts = selection()
    assert x.bundle(ctx, parts) == ctx["research_handoff"]


@pytest.mark.parametrize("change", ["omitted", "note", "history", "mixed", "stale", "extra"])
def test_partial_or_mixed_selection_is_not_a_readable_baseline(change):
    ctx, parts = selection()
    entries = ctx["research_material_index"]
    if change == "omitted":
        ctx["research_handoff"].pop()
        entries.pop()
    if change == "note":
        entries[2]["kind"] = "note"
    if change == "history":
        entries[1]["origin_ref"] = "continuity/files/set-000001/000002.bin"
    if change == "mixed":
        entries[-1]["origin_ref"] = "observation-000003/checker.result"
    if change == "stale":
        entries[-1]["source_condition"]["source_ref"] = "session-000004/current"
    if change == "extra":
        entries.append({"ref": "other"})
    with pytest.raises(ValueError, match="wrong selection"):
        x.bundle(ctx, parts)


def receipt():
    req, record, checker = x.originals("observation-000003")
    view = {
        "source_condition": x.condition("draft"),
        "mode": "subject_run",
        "ref": record,
        "request_ref": req,
        "output_refs": [checker],
        "execution": "completed",
        "capture": "complete",
        "data": "valid",
    }
    checked = {
        "consistency": "pass",
        "feasibility": "pass",
        "recomputed_objective": {"total_distance": 10},
    }
    return deepcopy(x.hc.subject(CASE, "draft")), view, checked


@pytest.mark.parametrize(
    "bad",
    ["role", "seed", "time", "order", "requested", "revision", "partial", "missing", "failed"],
)
def test_reject_wrong_result(bad):
    request, view, checked = receipt()
    assert x.objective(request, view, checked, "draft", CASE) == {"total_distance": 10}
    if bad == "role":
        request["source_role"] = "base"
    if bad == "seed":
        request["seed"] = 3
    if bad == "time":
        request["public_args"]["time_limit_sec"] = 0.5
    if bad == "order":
        request["input_ref"] = "materials/000002.input"
    if bad == "requested":
        view["request_ref"] = "observation-000002/public_request.json"
    if bad == "revision":
        view["source_condition"]["draft_revision"] = 2
    if bad == "partial":
        view["capture"] = "partial"
    if bad == "missing":
        view["output_refs"] = []
    if bad == "failed":
        checked["consistency"] = "fail"
    with pytest.raises(ValueError):
        x.objective(request, view, checked, "draft", CASE)


@pytest.mark.parametrize(
    "score,finding", [((1, 400), "变差"), ((0, 774), "持平"), ((0, 756), "改善")]
)
def test_preserve_baseline_variability_and_rank_fleet_first(score, finding):
    values = ((0, 785), (0, 774), score)
    results = {
        role: {"fleet_violation": a, "total_distance": b}
        for role, (a, b) in zip(x.ROLES, values, strict=True)
    }
    text = x.decision("cv", CASE, results)
    assert "H current (0, 785)" in text and "C base (0, 774)" in text and finding in text
    assert "draft r1" in text and "放弃" in text and "未验证重复性" in text


def test_warehouse_primary_precedes_cost():
    values = ((2, 8400), (2, 8400), (1, 9900))
    results = {
        role: {"subcategory_splits": a, "total_cost": b}
        for role, (a, b) in zip(x.ROLES, values, strict=True)
    }
    assert "改善" in x.decision("wh", CASE, results)
