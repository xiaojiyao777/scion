"""Synthetic native records only. No model, solver, candidate execution or live data."""

import json
import marshal
import struct
from importlib.util import MAGIC_NUMBER, cache_from_source
from pathlib import Path

import formal_audit as f
import pytest


@pytest.fixture
def workspace_cache(tmp_path):
    source = tmp_path / "p.py"
    raw = b"raise RuntimeError('must never execute')\n"
    source.write_bytes(raw)
    cache = Path(cache_from_source(str(source), optimization=""))
    cache.parent.mkdir()
    header = struct.pack("<4sIII", MAGIC_NUMBER, 0, int(source.stat().st_mtime), len(raw))
    code = compile(raw, str(source), "exec", dont_inherit=True, optimize=0)
    cache.write_bytes(header + marshal.dumps(code))
    return cache, {Path("p.py"): raw}


def test_extra_cache_must_be_exactly_reproducible(tmp_path, workspace_cache):
    cache, original = workspace_cache
    assert f.verify_copy(tmp_path, original) == [str(cache.relative_to(tmp_path))]
    (tmp_path / "p.py").write_bytes(b"x=1")
    with pytest.raises(ValueError, match="source changed"):
        f.verify_copy(tmp_path, original)


@pytest.mark.parametrize("position", [0, 8, 16, -1])
def test_any_cache_byte_mismatch_fails(tmp_path, workspace_cache, position):
    cache, original = workspace_cache
    raw = bytearray(cache.read_bytes())
    raw[position] ^= 1
    cache.write_bytes(raw)
    with pytest.raises(ValueError, match="bytecode differs"):
        f.verify_copy(tmp_path, original)


@pytest.mark.parametrize("extra", ["other.py", "orphan.pyc", "p.extra.pyc"])
def test_no_broad_cache_exception(tmp_path, workspace_cache, extra):
    cache, original = workspace_cache
    (cache.parent / extra).write_bytes(cache.read_bytes())
    with pytest.raises(ValueError, match="unexpected candidate"):
        f.verify_copy(tmp_path, original)


def code_turn(choice, *, final=False):
    state = {"draft_revision": 2, "latest_draft_patch": {"file_path": "p.py"}, "tool_results": []}
    return {
        "ok": True,
        "request_kind": f.FINAL if final else f.C,
        "structured_context": {"code_research": state},
        "response": {"outcome" if final else "action": choice},
    }


def test_rejected_ready_then_abandon():
    t = code_turn("abandon", final=True)
    refused = {"action": "ready", "ok": False, "reason": "latest_draft_not_passing"}
    t["structured_context"]["code_research"]["tool_results"].append(refused)
    turns = [("T004", code_turn("ready")), ("T005", t)]
    events, revision = f.decisions(turns, False)
    assert (
        revision is None
        and events[0]["feedback"] == refused
        and not any(e["export"] for e in events)
    )
    with pytest.raises(ValueError, match="missing delivery"):
        f.decisions(turns, True)


def test_finalize_requires_actual_frozen_patch():
    t = code_turn("finalize_patch", final=True)
    with pytest.raises(ValueError, match="different final"):
        f.decisions([("T005", t)], True)
    state = t["structured_context"]["code_research"]
    state["frozen_ready_patch"] = state["latest_draft_patch"]
    assert f.decisions([("T005", t)], True)[1] == 2


@pytest.fixture
def stage(tmp_path):
    workspace = tmp_path / "candidate_workspaces/candidate-1"
    protocol = {
        "raw_metrics_ref": "metrics/round.json",
        "gate_outcome": "fail",
        "stage": "screening",
        "case_ids": ["private-one"],
        "seed_set": [3],
        "reason_codes": ["loss"],
        "total_pairs": 1,
        "attempted_pairs": 1,
        "valid_pairs": 1,
        "failed_pairs": 0,
    }
    raw = {
        **protocol,
        "pairs": [{"case": "private-one", "seed": 3, "comparison": "loss"}],
        "case_level_results": [],
        "complete": True,
        "failures": [],
        "solver_workdirs": {
            "candidate": str(workspace),
            "champion": str(tmp_path / "champions/champion_v1"),
        },
    }
    f.h.save(tmp_path / protocol["raw_metrics_ref"], raw)
    return workspace, protocol


def test_failed_gate_has_real_stage_and_may_lack_retention(tmp_path, stage):
    root, protocol = stage
    recorded, path = f.screening(tmp_path, {"protocol_result": protocol})
    assert recorded["coverage"] == "recorded" and recorded["pairs"] == {"loss": 1}
    assert path == root and f.retained(tmp_path, "b", path) == (None, None, None)
    protocol["valid_pairs"] = 0
    with pytest.raises(ValueError, match="different stage"):
        f.screening(tmp_path, {"protocol_result": protocol})


def test_retained_workspace_is_both_branch_and_path_specific(tmp_path, stage):
    root, _ = stage
    folder = tmp_path / "public_research/retained_sources/r1"
    f.h.save(
        folder / "source.json",
        {
            "original_path": str(root),
            "branch": "b",
            "kind": "accepted_head",
            "public_paths": ["p.py"],
        },
    )
    for part in ("tree", "projection"):
        (folder / part).mkdir()
        (folder / part / "p.py").write_bytes(b"candidate")
    assert f.retained(tmp_path, "b", root)[1] == {Path("p.py"): b"candidate"}
    assert f.retained(tmp_path, "b", root.parent / "candidate-2") == (None, None, None)
    with pytest.raises(ValueError, match="wrong retained head"):
        f.retained(tmp_path, "other", root)
    (folder / "projection/p.py").write_bytes(b"other")
    with pytest.raises(ValueError, match="different retained projection"):
        f.retained(tmp_path, "b", root)


@pytest.mark.parametrize("diff,revision", [(True, 1), (False, 1), (False, 2)])
def test_revision_patch_and_complete_projection_are_distinct(tmp_path, diff, revision):
    public = tmp_path / "public_research"
    observation = public / "observation-000001"
    item = {
        "source_condition": {
            "role": "draft",
            "source_ref": "session-000002/draft",
            "draft_revision": 1,
        },
        "mode": "subject_run",
        "execution": "completed",
        "data": "valid",
        "ref": "observation-000001/public.json",
    }
    f.h.save(public / item["ref"], item)
    f.h.save(observation / "source_files.json", ["p.py", "registry.yaml"])
    (observation / "subject").mkdir()
    (observation / "subject/p.py").write_bytes(b"draft")
    (observation / "subject/registry.yaml").write_bytes(b"registry")
    patch = {Path("p.py"): b"draft"}
    projection = {**patch, Path("registry.yaml"): b"other" if diff else b"registry"}
    (result,) = f.compare(
        tmp_path,
        [{**item, "ok": True, "action": "observe"}],
        revision,
        tmp_path,
        projection,
        ["p.py"],
        patch,
    )
    assert result["exported_revision"] == (revision == 1)
    assert result["matches_screened_projection"] == (not diff)
    assert result["matches_screening_patch_files"]


@pytest.fixture
def delivered():
    proposal = {
        "action": "modify",
        "target_file": "p.py",
        "change_locus": "locus",
        "hypothesis_text": "one",
    }
    choice = {
        "ok": True,
        "request_kind": f.H,
        "response": {"action": "finalize_hypothesis", "hypothesis": proposal},
    }
    t = code_turn("ready")
    t["structured_context"].update(
        approved_hypothesis=proposal, public_observation={"tool_results": []}
    )
    step = {
        "execution_outcome": {"outcome": "research_rejected", "reason_code": "bad patch"},
        "hypothesis": {
            "action": "modify",
            "target_file": "p.py",
            "change_locus": "locus",
            "text": "one",
        },
        "failure_stage": "patch_contract",
        "verification_passed": False,
        "contract_passed": False,
        "decision": None,
        "decision_reason_codes": [],
        "changed_files": ["p.py"],
    }
    counts = {
        "round_num": 1,
        "hypotheses_exported": 1,
        "patches_completed": 1,
        "code_candidates_ready": 0,
        "accounting_state": "closed",
    }
    turns = [("T001", choice), ("T002", t)]
    return counts, step, turns


def test_attempt_rejects_different_approved_h(tmp_path, delivered):
    counts, step, turns = delivered
    r = f.attempt(tmp_path, counts, step, turns)
    assert r["h_contract_passed"] and not r["step_contract_passed"] and r["exported_revision"] == 2
    assert r["stage"] is None
    turns[-1][1]["structured_context"]["approved_hypothesis"] = {"hypothesis_text": "two"}
    with pytest.raises(ValueError, match="different approved"):
        f.attempt(tmp_path, counts, step, turns)


def test_screened_attempt_audits_metric_and_preserves_workspace_gap(tmp_path, delivered, stage):
    _, protocol = stage
    counts, step, turns = delivered
    step.update(
        round=1,
        branch_id="b",
        contract_passed=True,
        verification_passed=True,
        failure_stage=None,
        execution_outcome={"outcome": "evaluated", "reason_code": "done"},
        decision="abandon",
        protocol_result=protocol,
    )
    counts.update(
        code_candidates_ready=1,
        provider_calls={"budget_admitted": 2, "by_request_kind": {f.H: 1, f.C: 1}},
    )
    summary = {
        "champion_version": 1,
        "proposal_runtime": {"provider_calls": counts["provider_calls"], "attempts": [counts]},
        "steps": [step],
        "run_result": {
            "formal_stage_limit": 1,
            "evaluated_rounds": 1,
            "formal_screened_candidates": 1,
            "protocol_stage_counts": {"screening": 1, "validation": 0, "frozen": 0},
            "stop_reason": "formal_stage_limit_reached",
        },
    }
    history = {
        "hypothesis": step["hypothesis"],
        "protocol": {},
        "decision": {"value": "abandon"},
        "patch": {"changes": [{"file_path": "p.py", "source": "draft"}]},
    }
    (tmp_path / "research_history.jsonl").write_text(json.dumps(history) + "\n")
    paths = [tmp_path / name for name, _ in turns]
    for name, trace in turns:
        f.h.save(tmp_path / name, trace)
    result = f.audit(tmp_path, summary, paths)
    (row,) = result["attempts"]
    assert result["formal_count"] == 1 and row["stage"]["gate_outcome"] == "fail"
    assert row["history_patch_files"] == ["p.py"] and row["screened_tree"] is None
    assert row["history_patch_matches_screened_files"] is None
    with pytest.raises(ValueError, match="dispatch types"):
        counts["provider_calls"]["by_request_kind"] = {f.H: 2}
        f.audit(tmp_path, summary, paths)


def test_no_run_and_active_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(f.h, "ROOT", tmp_path)
    monkeypatch.setattr(f.h, "EXEC", tmp_path / "execution")
    execution = f.h.EXEC
    f.h.save(execution / "batch-terminal.json", {"started": 0})
    f.h.save(execution / "active-slot.json", {})
    with pytest.raises(ValueError, match="still running"):
        f.batch()
    (execution / "active-slot.json").unlink()
    rows = [{"run_ref": str(i)} for i in range(4)]
    f.h.save(tmp_path / "run-plan.json", {"sequential_runs": rows})
    f.h.save(
        execution / "results.json",
        {
            "dispositions": [
                {**r, "disposition": "not_run", "terminal_reason": "probe"} for r in rows
            ]
        },
    )
    result = f.batch()
    assert len(result) == 4 and all(
        r["terminal_reason"] == "probe" and "totals" not in r for r in result.values()
    )
