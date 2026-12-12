"""Offline C-arm accounting. No provider, runner, or historical files."""

from base64 import b64encode

import pytest
from tools import p6_material_reuse as reuse


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(reuse.encode(value))
    return path


def entry(ref, kind="note", origin="materials/left.note", **extra):
    return dict(
        {
            "ref": "continuity/" + ref,
            "kind": kind,
            "origin_ref": origin,
            "bytes": 3,
            "availability": "available",
            "branch": "b",
        },
        **extra,
    )


def test_opportunity_separates_prior_tests_content_and_branch(tmp_path):
    old_test = entry("a", "output", "development-tests/session/1/result.json")
    save(tmp_path / old_test["ref"], {"feedback": {"outcome": "passed"}})
    index = [
        old_test,
        entry("b", bytes=0),
        entry("c", availability="missing"),
        dict(entry("d"), ref="materials/self.note"),
    ]
    run = {
        "formal_cap": 4,
        "formal_stages_used": 1,
        "provider_calls": {"remaining": 57},
    }

    def inspect(minimum):
        return reuse.opportunity(
            1, {"branch_id": "b"}, {"history_index": []}, index, tmp_path, run, minimum
        )

    result = inspect(4)
    assert result["other"] and result["same_branch_other"] and result["only_passing_tests"]
    assert not result["content"] and not result["promotion_reachable_by_stage_count"]
    index.append(entry("e", "output", "observation-1/subject.result", branch="a"))
    result = inspect(3)
    assert result["content"] and not result["same_branch_content"]
    assert result["promotion_reachable_by_stage_count"]
    index.append(entry("f"))
    assert inspect(4)["same_branch_content"]


def test_bytes_and_visible_sources_are_exact(tmp_path):
    row = entry("a", "source", "x.py", source_path="x.py")
    ref = row["ref"]
    (tmp_path / "continuity").mkdir()
    (tmp_path / ref).write_bytes(b"abc")
    result = {
        "ref": ref,
        "offset": 1,
        "next_offset": 3,
        "data": b64encode(b"bc"),
        "encoding": "base64",
        "complete": True,
    }
    history = {"visible_sources": [{"path": "x.py", "content": "abc\n"}]}
    delivered = reuse.received(result, row, tmp_path, history, 17)
    assert not delivered["full"] and delivered["visible_with_extra_lf"]
    assert not delivered["same_as_visible_source"]
    with pytest.raises(ValueError, match="differ"):
        reuse.received(dict(result, data="AAAA"), row, tmp_path, history, 17)
    (tmp_path / "symlink").symlink_to(tmp_path / ref)
    for name in ["symlink", str(tmp_path / ref), "continuity/../continuity/a"]:
        with pytest.raises(ValueError, match="unsafe"):
            reuse.file_bytes(tmp_path, name)


def test_column_experiment_preserves_order_duplicates_and_absent_fields():
    rows = [entry("a", condition=None), entry("b"), entry("a", condition=None)] * 9
    assert reuse.column_size(rows) < len(reuse.encode(rows))


def test_count_each_new_delivery_once_and_repeat_in_next_h(tmp_path):
    public = tmp_path / "public_research"
    row = entry("prior")
    (public / "continuity").mkdir(parents=True)
    (public / row["ref"]).write_bytes(b"abc")
    read = {"action": "read_research", "ref": row["ref"]}
    delivery = dict(
        read,
        ok=True,
        offset=0,
        next_offset=3,
        encoding="base64",
        data="YWJj",
        complete=True,
    )
    paths, chronology = [], []
    steps = [{"branch_id": f"branch-{i}"} for i in range(3)]
    save(tmp_path / "campaign_summary.json", {"steps": steps})
    for i in range(3):
        index = [row] if i else []
        for turn in range(3):
            history = {"history_index": [], "turn_index": turn, "visible_sources": []}
            pub = {
                "phase": "hypothesis",
                "materials_enabled": True,
                "research_run": {
                    "formal_stages_used": i,
                    "provider_calls": {"remaining": 30},
                },
                "tool_results": [delivery] if i and turn else [],
            }
            context = {
                "hypothesis_research": history,
                "research_material_index": index,
                "public_observation": pub,
            }
            response = read if i and turn == 0 else {"action": "read_source"}
            trace = {
                "ok": True,
                "response": response,
                "structured_context": context,
                "system_blocks": [],
                "user_prompt": reuse.encode(context),
            }
            paths.append(save(tmp_path / "llm_traces" / f"trace-{len(paths)}", trace))
            chronology.append(
                {
                    "request_kind": "hypothesis_research_turn",
                    "ok": True,
                    "action": response["action"],
                }
            )
    plan = {"budget": {"formal_evaluated_rounds": 4}, "stratum": "cvrp/open"}
    sessions = reuse.sessions(tmp_path, paths, chronology, plan)
    rows = [
        {
            "slot": 1,
            "disposition": "completed",
            "replies": 9,
            "sessions": sessions,
            "claim_turn": 3,
            "last_trace_citation": 4,
            "public_citations": [],
        }
    ]
    report = reuse.summary(rows)
    assert report["later_h"] == 2
    assert report["later_received"] == {"note": 2}
    assert report["later_new_ranges"] == {"note": 1}
    assert (
        report["claim_before_second_or_no_second"] == report["trace_cited_at_or_after_second"] == 1
    )
    save(paths[-1], dict(trace, user_prompt="omitted"))
    with pytest.raises(ValueError, match="not delivered"):
        reuse.sessions(tmp_path, paths, chronology, plan)


def test_never_assume_a_missing_trace_is_an_archived_failure(tmp_path):
    actual = tmp_path / "private/reviews/actual"
    slot = {"run_ref": "study/C", "blind_ref": "012", "original_run_path": "runs/1"}
    save(actual / "manifest.json", {"slots": [slot]})
    save(
        actual / "packet/inventory.json",
        [dict(slot, chronology=[], disposition="not_run")],
    )
    save(
        actual / "native-review-audit.json",
        {"runs": [dict(slot, disposition="not_run", Y=0)]},
    )
    save(
        tmp_path / "run-plan.json",
        {"sequential_runs": [dict(slot, sequence=1, arm="C", stratum="warehouse/open")]},
    )
    save(
        tmp_path / "operator/execution/results.json",
        {"dispositions": [dict(slot, disposition="not_run")]},
    )
    report = reuse.summary(reuse.audit(tmp_path))
    assert report["assigned"] == 1 and report["later_h"] == report["started_without_reply"] == 0
    save(
        actual / "packet/inventory.json",
        [dict(slot, chronology=[{"ok": True}], disposition="not_run")],
    )
    with pytest.raises(ValueError, match="invalid inventory"):
        reuse.audit(tmp_path)
