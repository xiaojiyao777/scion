"""No study files or provider access required."""

import base64

import metrics
import pytest
from scion.observation.material_prompt import GUIDE, render_public_data


def projection():
    return {
        "public_observation": {
            "schema_version": 1,
            "phase": "hypothesis",
            "materials_enabled": True,
            "observation_enabled": True,
            "input_description": "",
            "args_description": "",
            "usage": {},
            "limits": {},
            "remaining_actions": 0,
            "tool_results": [],
        },
        "research_material_index": [
            {
                "ref": f"materials/{i}.py",
                "kind": "source",
                "phase": "hypothesis",
                "bytes": 3,
                "source_condition": {"role": "current", "source_ref": "retained-000001"},
            }
            for i in range(16)
        ],
    }


def test_replay_holds_request_fixed_and_accounts_for_guide():
    ctx = projection()
    text = ["原问题" + render_public_data(ctx, group_source_rows=g) for g in (False, True)]
    assert GUIDE in text[1]
    a, b = [metrics.rendering(text[g], ctx, g) for g in (False, True)]
    assert a["actual_bytes"] == b["plain_bytes"] == len(text[0].encode())
    assert b["actual_bytes"] == a["group_bytes"] == len(text[1].encode())
    assert a["saved_bytes"] == b["saved_bytes"] == a["actual_bytes"] - b["actual_bytes"]
    assert a["plain_index_bytes"] - b["group_index_bytes"] == a["saved_bytes"] + len(GUIDE.encode())
    with pytest.raises(ValueError):
        metrics.rendering(text[1], ctx, False)
    ctx["research_material_index"].pop()
    with pytest.raises(ValueError):
        metrics.rendering(text[1], ctx, True)


def segment(lo, hi, session=1):
    return {
        "scope": "imported",
        "session": session,
        "ref": "note",
        "kind": "note",
        "range": [lo, hi],
        "size": 8,
        "tag": f"T{lo}{hi}",
    }


def test_coverage_never_joins_sessions_or_counts_search_or_repeats():
    chunks = [segment(4, 8), segment(4, 8), segment(0, 4, 2), segment(0, 0)]
    totals, complete = metrics.coverage(chunks, {"note", "second"})
    assert not complete and totals["imported_partial"] == 2
    assert totals["imported_without_direct_bytes"] == 1 and totals["imported_empty_pieces"] == 1
    counts, complete = metrics.coverage(chunks + [segment(0, 6)], {"note", "second"})
    assert counts["imported_whole"] == counts["imported_partial"] == 1
    assert complete[0]["session"] == 1 and complete[0]["arrived"] == "T06"


@pytest.mark.parametrize("fault", ["complete", "total_bytes", "data", "ref", "availability"])
def test_partial_read_must_agree_with_original_bytes(tmp_path, fault):
    (tmp_path / "a").write_bytes(b"ABC")
    entry = {"ref": "a", "bytes": 3, "kind": "input", "origin_scope": "session-000002"}
    info = {
        "ref": "a",
        "encoding": "base64",
        "data": base64.b64encode(b"BC").decode(),
        "total_bytes": 3,
        "offset": 1,
        "next_offset": 3,
        "complete": True,
    }
    r = metrics.receipt(entry, info, tmp_path, 2, "T002")
    assert r["scope"] == "previous_H" and r["range"] == [1, 3]
    if fault == "availability":
        entry["availability"] = "unavailable"
    else:
        info[fault] = {"complete": False, "total_bytes": 2, "data": "QkQ=", "ref": "b"}[fault]
    with pytest.raises(ValueError):
        metrics.receipt(entry, info, tmp_path, 2, "T002")


def test_missing_usage_cannot_be_zero_filled():
    costs = {"physical_calls": 2, **dict.fromkeys(metrics.FIELDS)}
    turns = [{"usage": {"input_tokens": 8, "cache_read_input_tokens": 0}}, {"usage": {}}]
    tokens = metrics.tokens(turns, costs)
    assert tokens["input_tokens"] == {"known_calls": 1, "known_sum": 8, "peak": None, "total": None}
    assert tokens["cache_tokens"]["known_calls"] == 1 and tokens["cache_tokens"]["total"] is None
    with pytest.raises(ValueError):
        metrics.tokens(turns, {**costs, "input_tokens": 8})


def test_no_contrast_for_failures_or_unbalanced_first(monkeypatch):
    a = {"run_ref": "one", "role": "group", "traces": 1, "complete": True}
    b = {"run_ref": "two", "role": "plain"}
    assert metrics.contrast(a, b)["delta"] is None
    monkeypatch.setattr(metrics, "first", lambda row, keep: row["run_ref"])
    b.update(traces=1, complete=True)
    pair = metrics.contrast(a, b)
    assert pair["matched_first"] is False and pair["delta"] is None
    monkeypatch.setattr(metrics, "first", lambda row, keep: "same")
    b["complete"] = False
    pair = metrics.contrast(a, b)
    assert pair["matched_first"] is True and pair["delta"] is None


def test_all_not_run_keeps_six_assignments(tmp_path, monkeypatch):
    monkeypatch.setattr(metrics, "ROOT", tmp_path)
    monkeypatch.setattr(metrics, "EXEC", tmp_path)
    rows, assignments = [], []
    for key in ("cv", "wh"):
        for role in metrics.ROLES:
            name = f"slot-{len(rows) + 1:02d}"
            assignments.append(
                {
                    "run_ref": name,
                    "pair": key,
                    "role": role,
                    "imported": role != "empty",
                    "campaign_dir": str(tmp_path / "runs" / name),
                }
            )
            rows.append(
                {
                    "run_ref": name,
                    "disposition": "not_run",
                    "terminal_reason": "preflight",
                    "costs": {},
                }
            )
    metrics.save(tmp_path / "run-plan.json", {"sequential_runs": assignments})
    metrics.save(tmp_path / "results.json", {"dispositions": rows})
    metrics.save(
        tmp_path / "batch-terminal.json",
        {
            "dispositions": {"not_run": 6},
            "started": 0,
            "admitted_dispatch_accounting_upper_bound": 0,
        },
    )
    report = metrics.measure()
    assert len(report["slots"]) == 6
    assert all(row["terminal_reason"] == "preflight" for row in report["slots"].values())
    assert all(c["delta"] is None for pair in report["contrasts"].values() for c in pair.values())
