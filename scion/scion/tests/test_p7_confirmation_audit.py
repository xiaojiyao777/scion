"""P7 offline coverage, not independent solver confirmation."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import run_fixed_candidate_funnel as driver
from tools.p7_confirmation_audit import STAGES, audit


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def allocation(ref):
    return {"campaign_ref": ref, "campaign_dir_ref": ref}


def native_promotion(root, row, funnel_stages):
    campaign = root / row["campaign_ref"]
    summary_ref = campaign / "campaign_summary.json"
    initial, champion = (campaign / "champions" / name for name in ("champion_v1", "champion_v2"))
    workspace = campaign / "candidate_workspaces/candidate-scored"
    shutil.copytree(row["initial_tree_ref"], initial)
    shutil.copytree(row["terminal_champion_tree_ref"], champion)
    shutil.copytree(champion, workspace)
    steps, raw_refs = [], []
    for i, funnel_stage in enumerate(funnel_stages):
        protocol = dict(funnel_stage["protocol"])
        raw = read(Path(protocol["raw_metrics_ref"]))
        raw["case_path_resolution"] = {"cases": {
            case: {
                "candidate": {"source": "workspace", "safe": True, "matched_root": str(workspace)},
                "champion": {"source": "workspace", "safe": True, "matched_root": str(initial)},
            }
            for case in raw["case_ids"]
        }}
        local_metrics = f"metrics/{protocol['stage']}.json"
        write(campaign / local_metrics, raw)
        protocol.update(raw_metrics_ref=local_metrics, total_pairs=raw["total_pairs"],
                        **{key: raw[key] for key in ("attempted_pairs", "valid_pairs", "failed_pairs")})
        steps.append({
            "round": i + 1,
            "branch_id": "branch-a",
            "base_champion_version": 1,
            "base_source_ref": "branch:branch-a:accepted-head:1" if i else "champion:v1",
            "contract_passed": None if i else True,
            "verification_passed": None if i else True,
            "canary_result": {"passed": True},
            "decision": funnel_stage["decision"],
            "execution_outcome": {"outcome": "evaluated", "provenance": {"stage": protocol["stage"]}},
            "protocol_result": protocol,
        })
        raw_refs.append(str((campaign / local_metrics).relative_to(root)))
    # The final recorded interruption follows the committed promotion.
    steps.append({"round": len(steps) + 1, "branch_id": "branch-b", "decision": None})
    terminal = {
        "campaign_id": "native-campaign-uuid", "champion_version": 2, "champion_source_tree": "champions/champion_v2",
        "run_result": {"status": "stopped", "formal_stage_limit": 4, "evaluated_rounds": len(funnel_stages)},
    }
    write(summary_ref, {**terminal, "steps": steps})
    write(campaign / "status.json", terminal)
    row.update(terminal_ref=str((campaign / "status.json").relative_to(root)),
               promotion_step_ref=f"{summary_ref.relative_to(root)}#/steps/{len(funnel_stages) - 1}",
               verification_ref=f"{summary_ref.relative_to(root)}#/steps/0",
               protocol_refs=[raw_refs[-1]], completed_stages=len(funnel_stages))


def native_no_candidate(root, campaign_ref, initial):
    campaign = root / campaign_ref
    champion = campaign / "champions/champion_v1"
    shutil.copytree(initial, champion)
    terminal = {
        "campaign_id": campaign_ref, "champion_version": 1, "champion_source_tree": "champions/champion_v1",
        "run_result": {"status": "completed", "evaluated_rounds": 4},
    }
    write(campaign / "status.json", terminal)
    write(campaign / "campaign_summary.json", {**terminal, "steps": []})
    return {"campaign_ref": campaign_ref, "terminal_class": "completed", "initial_tree_ref": str(initial),
            "terminal_champion_tree_ref": str(champion), "terminal_ref": str(campaign / "status.json")}


@pytest.fixture
def sheet(tmp_path):
    row = {
        "campaign_ref": "run-1",
        "terminal_class": "interrupted",
        "initial_tree_ref": str(tmp_path / "initial"),
        "terminal_champion_tree_ref": str(tmp_path / "nomination"),
        "formal_stage_limit": 4,
        "min_stages_from_start": 4,
        "formal_candidate_paths": [{"remaining_stages": 4, "min_stages": 4, "result": "promote"}],
        "furthest_stage": "frozen",
    }
    for key, value in (("initial_tree_ref", 1), ("terminal_champion_tree_ref", 2)):
        source = Path(row[key])
        source.mkdir()
        (source / "solver.py").write_text(f"VALUE = {value}\n", encoding="utf-8")
    links = {name: str(tmp_path / f"{name}.yaml") for name in (
        "protocol", "problem_spec", "split", "seeds", "retained_split", "retained_seeds")}
    plan = {
        "comparison_ref": "compare-1",
        "campaign_ref": "run-1",
        "comparator_kind": "original_b0",
        "comparator_source": str(tmp_path / "original-b0"),
        "candidate_source": row["terminal_champion_tree_ref"],
        "output_root": str(tmp_path / "fixed-funnel"),
        "timeout_guard_sec": 3,
        "outer_hardwall_sec": 300,
        "stages": [],
        **links,
    }
    output = Path(plan["output_root"])
    record = {"comparison_ref": "compare-1", "launch_disposition": "executed",
              "input_ref": str(output / "input.json"), "terminal_ref": str(output / "terminal.json")}
    for index, name in enumerate(STAGES):
        cases = [f"{name}-a", f"{name}-b"] if name == "expanded_screening" else [f"{name}-a"]
        seeds = [3] if name == "canary" else [index * 10 + 3, index * 10 + 7]
        plan["stages"].append({"stage": name, "cases": cases, "seeds": seeds,
                               "time_limit_sec": {case: 10 for case in cases}})

    write(output / "input.json", {
        **links, "declared_source_paths": {"baseline": plan["comparator_source"], "candidate": plan["candidate_source"]},
        "baseline_source": str(output / "input_snapshots/baseline"),
        "candidate_source": str(output / "input_snapshots/candidate"),
        "provider_calls": 0,
        "resources": {"max_solver_subprocesses": 22, "nominal_subject_seconds": 220,
                      "guarded_subject_seconds": 286, "timeout_guard_sec": 3, "outer_hardwall_sec": 300},
    })
    canary = {"passed": True, "reason_codes": [], "details": {
        "case_ids": ["canary-a"], "seed_set": [3], "attempted_pairs": 1,
        "total_pairs": 1, "complete_pairs_required": True}}
    stages = []
    for grid in plan["stages"][1:]:
        name = grid["stage"]
        cells = [{"case": case, "seed": seed, "comparison": "win", "delta": 4}
                 for case in grid["cases"] for seed in grid["seeds"]]
        metrics = output / "metrics" / f"{name}.json"
        summary = {"stage": STAGES[name], "case_ids": grid["cases"], "seed_set": grid["seeds"],
                   "gate_outcome": "pass", "reason_codes": ["PASS"]}
        counts = {"attempted_pairs": len(cells), "valid_pairs": len(cells), "failed_pairs": 0}
        stats = dict.fromkeys(driver.SUMMARY_FIELDS, 0)
        stats.update(counts, median_delta=4.0, ci_low=4.0, ci_high=4.0,
                     n_cases=len(grid["cases"]), wins=len(grid["cases"]), win_rate=1.0)
        write(metrics, {**summary, **counts, "total_pairs": len(cells), "pairs": cells, "complete": True,
                        "case_level_results": [{"case_id": value, "comparison": "win", "delta": 4}
                                               for value in grid["cases"]], "failures": []})
        stages.append({"name": name, "protocol": {**summary, "raw_metrics_ref": str(metrics), "stats": stats}})
    for stage, decision in zip(stages, ("queue_validate", "queue_frozen", "promote")):
        stage.update(decision=decision, decision_reason_codes=["ORIGINAL_DECISION"])
    native_promotion(tmp_path, row, stages[:-1])
    write(output / "terminal.json", {
        "status": "completed", "terminal_type": "PROMOTED_RETAINED", "stop_stage": "retained",
        "canary": canary, "stages": stages[:-1], "retained": stages[-1]["protocol"],
        "promotion": {"decision": "promote", "source": str(output / "promoted_candidate")},
        "counters": {"solver_subprocesses": 22, "nominal_subject_seconds": 220, "guarded_subject_seconds": 286},
    })
    return {"research_rows": [row], "campaign_allocations": [allocation("run-1")],
            "comparison_plans": [plan], "confirmation_outputs": [record], "max_confirmations": 1}


def result(sheet, root):
    return audit(sheet, [root])["research_rows"][0]["confirmations"][0]


def test_execution_matches_the_frozen_registry_export_option(tmp_path, sheet):
    plan = sheet["comparison_plans"][0]
    plan["allow_stock_registry_export"] = True
    with pytest.raises(ValueError, match="stock registry export handling differs from the plan"):
        audit(sheet, [tmp_path])
    path = Path(sheet["confirmation_outputs"][0]["input_ref"])
    record = read(path)
    record["allow_stock_registry_export"] = True
    write(path, record)
    assert result(sheet, tmp_path)["run_status"] == "completed"


def test_audits_complete_native_retained_evidence_and_solver_budget(tmp_path, sheet):
    outcome = result(sheet, tmp_path)
    assert outcome["nomination_status"] == "nominated"
    assert outcome["claim_status"] == "retained_protocol_pass"
    assert outcome["terminal_type"] == "PROMOTED_RETAINED"
    assert outcome["cost"] == outcome["planned_budget"] == {
        "solver_subprocesses": 22, "nominal_subject_seconds": 220, "guarded_subject_seconds": 286}
    assert [row["planned_pairs"] for row in outcome["stages"]] == [1, 4, 2, 2, 2]
    assert outcome["stages"][3]["decision"] == "promote"
    assert outcome["stages"][-1]["case_effect"]["median_delta"] == 4.0


def test_early_gate_failure_leaves_all_later_phases_unexecuted(tmp_path, sheet):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    del terminal["promotion"], terminal["retained"], terminal["stages"][1:]
    gate = {"gate_outcome": "fail", "reason_codes": ["SCREENING_FAIL_CASE_QUALITY"]}
    first = terminal["stages"][0]
    first["protocol"].update(gate)
    first["decision"] = "continue_explore"
    metrics_path = Path(first["protocol"]["raw_metrics_ref"])
    write(metrics_path, {**read(metrics_path), **gate})
    terminal.update(terminal_type="NOT_CONFIRMED", stop_stage="expanded_screening",
                    counters={"solver_subprocesses": 10, "nominal_subject_seconds": 100,
                              "guarded_subject_seconds": 130})
    write(path, terminal)
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_not_executed"
    assert [stage["attempted_pairs"] for stage in outcome["stages"]] == [1, 4, 0, 0, 0]
    assert outcome["stages"][1]["reason_codes"] == ["SCREENING_FAIL_CASE_QUALITY"]


@pytest.mark.parametrize(("scope", "claim"), [
    ("candidate", "retained_not_executed"),
    ("champion", "incomplete_comparator"),
])
def test_native_canary_failure_closes_the_funnel(tmp_path, sheet, scope, claim):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    del terminal["promotion"], terminal["retained"]
    terminal["canary"]["passed"] = False
    terminal["canary"]["details"]["pair_failure_scope"] = scope
    terminal["canary"]["reason_codes"] = [
        "CANARY_CHAMPION_FAILURE" if scope == "champion" else "CANARY_FAILED"]
    terminal.update(stages=[], stop_stage="canary", terminal_type="NOT_CONFIRMED",
                    counters={"solver_subprocesses": 2})
    if scope == "champion":
        terminal.update(status="completed_incomplete", terminal_type="INCOMPLETE_COMPARATOR_EVIDENCE")
    write(path, terminal)
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == claim
    assert [row["attempted_pairs"] for row in outcome["stages"]] == [1, 0, 0, 0, 0]


def test_completed_funnel_missing_canary_retains_stage_evidence(tmp_path, sheet):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    del terminal["canary"]
    write(path, terminal)
    outcome = result(sheet, tmp_path)
    assert outcome["terminal_type"] == "PROMOTED_RETAINED"
    assert outcome["claim_status"] == "no_confirmation_evidence"
    assert outcome["evidence_issues"] == ["canary_record_unavailable"]
    assert [row["disposition"] for row in outcome["stages"]] == ["evidence_missing"] + ["recorded"] * 4


@pytest.mark.parametrize("failure_record", [
    {"pair_failure_scope": "candidate"},
    {"pair_failure_scope": "champion"},
    {"pair_failure_scope": "shared"},
    {"pair_failure_scope": "bilateral"},
    {"candidate_failed_pairs": 1},
])
def test_passing_canary_cannot_record_a_failure(tmp_path, sheet, failure_record):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    terminal["canary"]["details"].update(failure_record)
    write(path, terminal)
    with pytest.raises(ValueError, match="passing canary records a pair failure"):
        audit(sheet, [tmp_path])


@pytest.mark.parametrize(("contradiction", "error"), [
    ("passed_screening_but_stopped", "contradicts the expanded_screening gate or Decision"),
    ("failed_screening_but_advanced", "contradicts the expanded_screening gate or Decision"),
    ("failed_canary_but_advanced", "contradicts its canary outcome"),
    ("comparator_incomplete_without_failure", "terminal contradicts the comparator evidence"),
])
def test_completed_funnel_cannot_claim_a_contradictory_stop(tmp_path, sheet, contradiction, error):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    del terminal["promotion"], terminal["retained"]
    if contradiction == "failed_canary_but_advanced":
        terminal["canary"]["passed"] = False
    if contradiction in {"failed_screening_but_advanced", "comparator_incomplete_without_failure"}:
        first = terminal["stages"][0]
        gate = {"gate_outcome": "fail", "reason_codes": ["SCREENING_FAIL_CASE_QUALITY"]}
        first["protocol"].update(gate)
        first["decision"] = "continue_explore"
        metrics_path = Path(first["protocol"]["raw_metrics_ref"])
        write(metrics_path, {**read(metrics_path), **gate})
    del terminal["stages"][2 if contradiction == "failed_screening_but_advanced" else 1:]
    terminal.update(terminal_type="NOT_CONFIRMED", stop_stage=terminal["stages"][-1]["name"])
    if contradiction == "comparator_incomplete_without_failure":
        terminal.update(status="completed_incomplete", terminal_type="INCOMPLETE_COMPARATOR_EVIDENCE")
    write(path, terminal)
    with pytest.raises(ValueError, match=error):
        audit(sheet, [tmp_path])


@pytest.mark.parametrize(("last_index", "gate_outcome", "decision", "candidate_failure"), [
    (0, "fail", "abandon", True),
    (1, "fail", "abandon", False),
    (2, "unclear", "continue_explore", False),
])
def test_stopped_stage_keeps_its_native_rejection(tmp_path, sheet, last_index, gate_outcome,
                                                  decision, candidate_failure):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    del terminal["promotion"], terminal["retained"], terminal["stages"][last_index + 1:]
    stage = terminal["stages"][-1]
    stage["decision"] = decision
    summary = stage["protocol"]
    metrics_path = Path(summary["raw_metrics_ref"])
    raw = read(metrics_path)
    gate = {"gate_outcome": gate_outcome, "reason_codes": ["ORIGINAL_REJECTION"]}
    summary.update(gate)
    raw.update(gate)
    if candidate_failure:
        pair = raw["pairs"][-1]
        failure = {"case": pair["case"], "seed": pair["seed"], "side": "candidate", "error_category": "timeout"}
        pair.update(comparison="invalid", delta=None, failure=failure)
        raw["failures"].append(failure)
        stats = {"valid_pairs": len(raw["pairs"]) - 1, "failed_pairs": 1, "candidate_failed_pairs": 1}
        raw.update(stats)
        summary["stats"].update(stats)
    write(metrics_path, raw)
    terminal.update(terminal_type="NOT_CONFIRMED", stop_stage=stage["name"])
    write(path, terminal)
    assert result(sheet, tmp_path)["claim_status"] == "retained_not_executed"

    for impossible in ("garbage", "promote", "queue_validate"):
        stage["decision"] = impossible
        write(path, terminal)
        with pytest.raises(ValueError, match="Decision differs from the native stage outcome"):
            audit(sheet, [tmp_path])


def test_retained_negative_uses_native_gate_and_ci(tmp_path, sheet):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    terminal["terminal_type"] = "PROMOTED_NOT_RETAINED"
    retained = terminal["retained"]
    gate = {"gate_outcome": "fail", "reason_codes": ["FROZEN_FAIL_UNCLEAR"]}
    retained.update(gate)
    retained["stats"].update(median_delta=0.0, ci_low=-2.0, ci_high=8.0)
    write(path, terminal)
    metrics_path = Path(retained["raw_metrics_ref"])
    write(metrics_path, {**read(metrics_path), **gate})
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_protocol_not_confirmed"
    assert outcome["stages"][-1]["case_effect"]["ci_low"] == -2.0


def test_retained_disposition_cannot_contradict_the_actual_final_stage(tmp_path, sheet):
    path = tmp_path / "fixed-funnel/terminal.json"
    terminal = read(path)
    terminal["terminal_type"] = "PROMOTED_NOT_RETAINED"
    write(path, terminal)
    with pytest.raises(ValueError, match="contradicts successful final Protocol evidence"):
        audit(sheet, [tmp_path])


def test_missing_raw_artifact_keeps_remaining_records_without_a_claim(tmp_path, sheet):
    path = tmp_path / "fixed-funnel/metrics/retained.json"
    path.unlink()
    outcome = result(sheet, tmp_path)
    assert outcome["terminal_type"] == "PROMOTED_RETAINED"
    assert outcome["claim_status"] == "no_confirmation_evidence"
    assert outcome["evidence_issues"] == ["retained_raw_metrics_unavailable"]
    assert outcome["stages"][-1]["disposition"] == "evidence_missing"
    assert outcome["stages"][3]["decision"] == "promote"


def test_nonstarted_and_faulted_rows_stay_in_denominators(tmp_path, sheet):
    row = sheet["research_rows"][0]
    sheet["research_rows"].extend([
        {**native_no_candidate(tmp_path, "run-2", tmp_path / "initial"),
         "formal_stage_limit": 4, "completed_stages": 4,
         "min_stages_from_start": 4,
         "formal_candidate_paths": [{"remaining_stages": 3, "min_stages": 4}]},
        {"campaign_ref": "run-3", "terminal_class": "infra_failure"},
        {"campaign_ref": "run-4", "terminal_class": "not_run"},
    ])
    sheet["campaign_allocations"].append(allocation("run-2"))
    sheet["confirmation_outputs"][0] = {
        "comparison_ref": "compare-1", "launch_disposition": "driver_unsupported",
        "reason_codes": ["added_file"]}
    report = audit(sheet, [tmp_path])
    assert row["terminal_class"] == "interrupted"
    assert [value["nomination_status"] for value in report["research_rows"]] == [
        "nominated", "no_candidate", "nomination_incomplete", "not_run"]
    assert report["counts"]["planned_promotion_reachable"] == 2
    assert report["counts"]["entered_reachable_path"] == 1
    assert report["counts"]["executed_comparisons"] == 0
    disposition = report["research_rows"][0]["confirmations"][0]
    assert disposition["run_status"] == "driver_unsupported"
    assert disposition["cost"]["solver_subprocesses"] == 0


@pytest.mark.parametrize("mutation", ["missing_disposition", "duplicate_pair", "wrong_baseline",
                                     "wrong_protocol", "escaped_path", "extra_budget"])
def test_rejects_invalid_coverage_and_artifact_bindings(tmp_path, sheet, mutation):
    output = tmp_path / "fixed-funnel"
    if mutation == "missing_disposition":
        sheet["confirmation_outputs"].clear()
    elif mutation == "duplicate_pair":
        path = output / "metrics/retained.json"
        raw = read(path)
        raw["pairs"][0] = raw["pairs"][-1]
        write(path, raw)
    elif mutation == "wrong_baseline":
        path = output / "input.json"
        payload = read(path)
        payload["declared_source_paths"]["baseline"] = str(tmp_path / "different-baseline")
        write(path, payload)
    elif mutation == "wrong_protocol":
        path = output / "input.json"
        payload = read(path)
        payload["protocol"] = str(tmp_path / "different-protocol.yaml")
        write(path, payload)
    elif mutation == "escaped_path":
        sheet["confirmation_outputs"][0]["terminal_ref"] = str(tmp_path / "../foreign.json")
    elif mutation == "extra_budget":
        sheet["comparison_plans"][0]["outer_hardwall_sec"] = 100
    with pytest.raises(ValueError):
        audit(sheet, [tmp_path])


def test_cli_reads_frozen_sheet_and_reports_json(tmp_path, sheet):
    manifest = tmp_path / "sheet.json"
    write(manifest, sheet)
    tool = Path(__file__).resolve().parents[2] / "tools/p7_confirmation_audit.py"
    completed = subprocess.run([sys.executable, str(tool), str(manifest), "--evidence-root", str(tmp_path)],
                               check=True, text=True, capture_output=True)
    assert json.loads(completed.stdout)["counts"]["executed_comparisons"] == 1


def test_interruption_retains_supplied_native_metrics_without_reconstructing_decision(tmp_path, sheet):
    output = tmp_path / "fixed-funnel"
    write(output / "terminal.json", {"status": "interrupted", "terminal_type": "OUTER_HARDWALL",
                                    "counters": {"solver_subprocesses": 15}})
    sheet["confirmation_outputs"][0]["observed_metrics_refs"] = {
        "expanded_screening": "metrics/expanded_screening.json",
        "validation": "metrics/validation.json",
    }
    path = output / "metrics/validation.json"
    metrics = read(path)
    metrics.update(complete=False, attempted_pairs=1, valid_pairs=1, pairs=metrics["pairs"][:1])
    write(path, metrics)
    outcome = result(sheet, tmp_path)
    assert outcome["run_status"] == "interrupted"
    assert outcome["cost"]["solver_subprocesses"] == 15
    assert outcome["claim_status"] == "no_confirmation_evidence"
    assert outcome["evidence_issues"] == ["validation_raw_metrics_partial"]
    assert [row["disposition"] for row in outcome["stages"]] == [
        "unknown", "recorded", "partial", "unknown", "unknown"]
    assert [row["attempted_pairs"] for row in outcome["stages"]] == [None, 4, 1, None, None]
    assert outcome["stages"][1]["decision"] is None


def test_comparator_failure_retains_whole_failed_grid_and_skips_later_stages(tmp_path, sheet):
    output = tmp_path / "fixed-funnel"
    terminal_path = output / "terminal.json"
    terminal = read(terminal_path)
    del terminal["retained"], terminal["promotion"], terminal["stages"][1:]
    first = terminal["stages"][0]
    first["decision"] = None
    gate = {"gate_outcome": "fail", "reason_codes": ["SCREENING_PARTIAL_CHAMPION_EVIDENCE"]}
    first["protocol"].update(gate)
    first["protocol"]["stats"].update(valid_pairs=3, failed_pairs=1, champion_failed_pairs=1)
    path = output / "metrics/expanded_screening.json"
    raw = read(path)
    raw.update(gate, valid_pairs=3, failed_pairs=1)
    failure = {"case": raw["pairs"][-1]["case"], "seed": raw["pairs"][-1]["seed"],
               "side": "champion", "error_category": "timeout"}
    raw["pairs"][-1].update(comparison="invalid", delta=None, failure=failure)
    raw["failures"].append(failure)
    write(path, raw)
    terminal.update(status="completed_incomplete", terminal_type="INCOMPLETE_COMPARATOR_EVIDENCE",
                    stop_stage="expanded_screening", counters={"solver_subprocesses": 10})
    write(terminal_path, terminal)
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "incomplete_comparator"
    assert outcome["stages"][1]["failures"] == [failure]
    assert outcome["stages"][1]["attempted_pairs"] == 4
    assert [row["disposition"] for row in outcome["stages"][2:]] == ["not_executed"] * 3


def add_second_campaign(sheet, new_root):
    sheet["max_confirmations"] = 2
    original = sheet["comparison_plans"][0]
    old = Path(original["output_root"])
    old_campaign = old.parent / "run-1"
    new_campaign = old.parent / "run-2"
    shutil.copytree(old_campaign, new_campaign)
    for artifact in [*new_campaign.glob("*.json"), *(new_campaign / "metrics").glob("*.json")]:
        write(artifact, json.loads(artifact.read_text(encoding="utf-8").replace(str(old_campaign), str(new_campaign))))
    second = {**sheet["research_rows"][0], "campaign_ref": "run-2"}
    for field in ("terminal_ref", "promotion_step_ref", "verification_ref"):
        second[field] = second[field].replace("run-1/", "run-2/")
    second["protocol_refs"] = [ref.replace("run-1/", "run-2/") for ref in second["protocol_refs"]]
    sheet["research_rows"].append(second)
    sheet["campaign_allocations"].append(allocation("run-2"))
    sheet["comparison_plans"].append({
        **original, "campaign_ref": "run-2", "comparison_ref": "compare-2", "output_root": str(new_root)
    })
    record = {**sheet["confirmation_outputs"][0], "comparison_ref": "compare-2",
              "input_ref": str(new_root / "input.json"), "terminal_ref": str(new_root / "terminal.json")}
    sheet["confirmation_outputs"].append(record)
    for source in list(old.rglob("*.json")):
        artifact = json.loads(source.read_text(encoding="utf-8").replace(str(old), str(new_root)))
        write(new_root / source.relative_to(old), artifact)
    return record


@pytest.mark.parametrize("reused", ["output_root", "terminal_ref", "input_ref"])
def test_two_campaigns_cannot_count_same_execution_twice(tmp_path, sheet, reused):
    original_root = tmp_path / "fixed-funnel"
    nested_root = original_root / "next"
    record = add_second_campaign(sheet, nested_root)
    original_record = sheet["confirmation_outputs"][0]
    if reused == "output_root":
        sheet["comparison_plans"][1]["output_root"] = str(original_root)
        match = "reused execution output root"
    else:
        # A nested path is valid under each declared root. The first row still
        # audits its own input and terminal. The second row claims the same
        # file by a path relative to its directory.
        first_ref = Path(original_record[reused])
        shared = nested_root / "shared.json"
        write(shared, read(first_ref))
        original_record[reused] = str(shared)
        record[reused] = "shared.json"
        match = "reused execution artifact"
    with pytest.raises(ValueError, match=match):
        audit(sheet, [tmp_path])


def test_distinct_executions_can_share_frozen_case_panel(tmp_path, sheet):
    add_second_campaign(sheet, tmp_path / "other-funnel")
    report = audit(sheet, [tmp_path])
    assert report["counts"]["executed_comparisons"] == 2
    assert report["counts"]["promoted"] == 2
    assert report["counts"]["retained_stages_recorded"] == 2
    assert report["counts"]["native_retained_protocol_passes"] == 2
    assert [row["confirmations"][0]["claim_status"] for row in report["research_rows"]] == [
        "retained_protocol_pass", "retained_protocol_pass"]


@pytest.mark.parametrize("comparison", ["invalid", "loss"])
def test_retained_pass_cannot_hide_native_pair_failure(tmp_path, sheet, comparison):
    path = tmp_path / "fixed-funnel/metrics/retained.json"
    raw = read(path)
    pair = raw["pairs"][-1]
    failure = {"case": pair["case"], "seed": pair["seed"], "side": "candidate",
               "error_category": "timeout"}
    pair.update(comparison=comparison, delta=None, failure=failure)
    raw["failures"].append(failure)
    write(path, raw)
    with pytest.raises(ValueError, match="recorded pair failures and failure counts differ"):
        audit(sheet, [tmp_path])


def test_saved_initial_and_terminal_trees_with_equal_bytes_are_no_candidate(tmp_path):
    initial = tmp_path / "initial"
    initial.mkdir()
    (initial / "solver.py").write_text("VALUE = 0\n", encoding="utf-8")
    sheet = {"research_rows": [native_no_candidate(tmp_path, "run", initial)],
             "campaign_allocations": [allocation("run")],
             "comparison_plans": [], "confirmation_outputs": [], "max_confirmations": 0}
    row, = audit(sheet, [tmp_path])["research_rows"]
    assert row["nomination_status"] == "no_candidate"
    assert row["initial_champion_bytes"] == "matches"
    assert row["nomination_evidence"] == {"status": "checked", "issues": []}


def test_missing_nomination_sources_preserve_terminal_without_counting_a_nomination(tmp_path, sheet):
    shutil.rmtree(sheet["research_rows"][0]["initial_tree_ref"])
    sheet["research_rows"].append({"campaign_ref": "same-missing-path", "terminal_class": "completed",
                                   "initial_tree_ref": "missing", "terminal_champion_tree_ref": "missing"})
    report = audit(sheet, [tmp_path])
    assert [row["nomination_status"] for row in report["research_rows"]] == ["nomination_incomplete"] * 2
    assert report["counts"]["promoted"] == 0
    confirmation, = report["research_rows"][0]["confirmations"]
    assert confirmation["terminal_type"] == "PROMOTED_RETAINED"
    assert confirmation["nomination_status"] == "nomination_incomplete"


def test_same_bytes_cannot_form_a_promotion_even_with_named_refs(tmp_path, sheet):
    row = sheet["research_rows"][0]
    shutil.copyfile(Path(row["initial_tree_ref"]) / "solver.py", Path(row["terminal_champion_tree_ref"]) / "solver.py")
    with pytest.raises(ValueError, match="comparison lacks a matching nomination"):
        audit(sheet, [tmp_path])


@pytest.mark.parametrize(("mutation", "state", "issue"), [
    ("missing_terminal", "unavailable", "status file unavailable"),
    ("missing_raw", "unavailable", "metrics/frozen.json"),
    ("foreign_protocol", "conflict", "references do not match"),
    ("verification_failed", "conflict", "lacks Contract, Verification or canary"),
    ("wrong_baseline_version", "conflict", "different baseline champion versions"),
    ("wrong_base_source", "conflict", "does not name the original champion"),
    ("wrong_frozen_initial", "conflict", "frozen initial and original initial source bytes differ"),
    ("wrong_execution_kind", "conflict", "was not evaluated"),
    ("wrong_terminal", "conflict", "terminal and summary disagree"),
    ("later_promotion", "conflict", "not the last original promotion"),
    ("wrong_evaluated_tree", "conflict", "evaluated candidate and champion source bytes differ"),
    ("missing_evaluated_tree", "unavailable", "workspace and its retained copy unavailable"),
    ("dataset_only_path", "unavailable", "do not identify the evaluated source workspace"),
])
def test_native_promotion_gaps_keep_the_original_funnel_record(tmp_path, sheet, mutation, state, issue):
    row = sheet["research_rows"][0]
    campaign = tmp_path / "run-1"
    summary_path = campaign / "campaign_summary.json"
    summary = read(summary_path)
    candidate = campaign / "candidate_workspaces/candidate-scored"
    if mutation == "missing_terminal":
        (campaign / "status.json").unlink()
    elif mutation == "missing_raw":
        (campaign / "metrics/frozen.json").unlink()
    elif mutation == "foreign_protocol":
        row["protocol_refs"] = ["fixed-funnel/metrics/frozen.json"]
    elif mutation == "verification_failed":
        summary["steps"][0]["verification_passed"] = False
    elif mutation == "wrong_baseline_version":
        summary["steps"][0].update(base_champion_version=99, base_source_ref="champion:v99")
    elif mutation == "wrong_base_source":
        summary["steps"][0]["base_source_ref"] = "champion:v99"
    elif mutation == "wrong_frozen_initial":
        row["frozen_initial_tree_ref"] = row["terminal_champion_tree_ref"]
    elif mutation == "wrong_execution_kind":
        summary["steps"][2]["execution_outcome"]["outcome"] = "interrupted"
    elif mutation == "wrong_terminal":
        row["terminal_ref"] = str(summary_path)
        summary["champion_version"] = 3
    elif mutation == "later_promotion":
        summary["steps"][-1]["decision"] = "promote"
    elif mutation == "wrong_evaluated_tree":
        (candidate / "dependency.py").write_text("DEFAULT = 0\n", encoding="utf-8")
    elif mutation == "missing_evaluated_tree":
        shutil.rmtree(candidate)
    elif mutation == "dataset_only_path":
        retain_evaluated_source(campaign, candidate)
        for source in (campaign / "metrics").glob("*.json"):
            raw = read(source)
            for sides in raw["case_path_resolution"]["cases"].values():
                sides["candidate"]["source"] = "safe_data_root"
            write(source, raw)
    write(summary_path, summary)
    checked, = audit(sheet, [tmp_path])["research_rows"]
    assert checked["nomination_status"] == "nomination_incomplete"
    assert checked["nomination_evidence"]["status"] == state
    assert issue in checked["nomination_evidence"]["issues"][0]
    assert checked["confirmations"][0]["claim_status"] == "retained_protocol_pass"


def retain_evaluated_source(campaign, candidate):
    retained = campaign / "public_research/retained_sources/retained-000002"
    write(retained / "source.json", {
        "original_path": str(candidate), "kind": "accepted_head", "branch": "branch-a"})
    shutil.move(candidate, retained / "tree")


def add_workdirs_with_external_cases(campaign):
    for path in (campaign / "metrics").glob("*.json"):
        raw = read(path)
        raw["solver_workdirs"] = {
            "candidate": str(campaign / "candidate_workspaces/candidate-scored"),
            "champion": str(campaign / "champions/champion_v1"),
        }
        for sides in raw["case_path_resolution"]["cases"].values():
            for side in sides.values():
                side.update(source="safe_data_root", status="resolved_safe_data_root",
                            matched_root=str(campaign.parent / "formal-data"))
        write(path, raw)


@pytest.mark.parametrize("retention", ["original", "accepted_head_copy", "missing"])
def test_native_solver_workdirs_link_a_promoted_tree_with_external_cases(tmp_path, sheet, retention):
    campaign = tmp_path / "run-1"
    candidate = campaign / "candidate_workspaces/candidate-scored"
    add_workdirs_with_external_cases(campaign)
    if retention == "accepted_head_copy":
        retain_evaluated_source(campaign, candidate)
    elif retention == "missing":
        shutil.rmtree(candidate)
    report = audit(sheet, [tmp_path])
    checked, = report["research_rows"]
    if retention == "missing":
        assert checked["nomination_status"] == "nomination_incomplete"
        assert checked["nomination_evidence"]["status"] == "unavailable"
    else:
        assert checked["nomination_status"] == "nominated"
        assert checked["nomination_evidence"]["status"] == "checked"
    assert checked["confirmations"][0]["claim_status"] == "retained_protocol_pass"


@pytest.mark.parametrize(("mutation", "state", "issue"), [
    ("broken_record", "conflict", "invalid original Protocol solver workdir references"),
    ("wrong_baseline", "conflict", "solver baseline workspace differs"),
    ("escaped_candidate", "conflict", "outside the declared roots"),
    ("wrong_workspace_kind", "conflict", "not an original candidate workspace"),
    ("mixed_stage_candidate", "conflict", "different candidate workspaces"),
    ("contradictory_case_path", "conflict", "solver candidate workspace differs from case resolution"),
    ("partly_missing_workdirs", "unavailable", "references are missing from part"),
])
def test_native_solver_workdir_evidence_distinguishes_missing_and_conflicts(tmp_path, sheet, mutation, state, issue):
    campaign = tmp_path / "run-1"
    add_workdirs_with_external_cases(campaign)
    metrics = campaign / "metrics/validation.json"
    raw = read(metrics)
    if mutation == "broken_record":
        raw["solver_workdirs"] = None
    elif mutation == "wrong_baseline":
        raw["solver_workdirs"]["champion"] = str(campaign / "champions/champion_v2")
    elif mutation == "escaped_candidate":
        raw["solver_workdirs"]["candidate"] = str(tmp_path / "other-campaign/candidate_workspaces/candidate-scored")
    elif mutation == "wrong_workspace_kind":
        raw["solver_workdirs"]["candidate"] = str(campaign / "champions/champion_v2")
    elif mutation == "mixed_stage_candidate":
        raw["solver_workdirs"]["candidate"] = str(campaign / "candidate_workspaces/candidate-other")
    elif mutation == "contradictory_case_path":
        for sides in raw["case_path_resolution"]["cases"].values():
            sides["candidate"].update(source="workspace", status="resolved_workspace",
                                      matched_root=str(campaign / "candidate_workspaces/candidate-other"))
    elif mutation == "partly_missing_workdirs":
        raw.pop("solver_workdirs")
    write(metrics, raw)
    checked, = audit(sheet, [tmp_path])["research_rows"]
    assert checked["nomination_status"] == "nomination_incomplete"
    assert checked["nomination_evidence"]["status"] == state
    assert issue in checked["nomination_evidence"]["issues"][0]
    assert checked["confirmations"][0]["claim_status"] == "retained_protocol_pass"


@pytest.mark.parametrize("escape", [False, True])
def test_legacy_absolute_data_paths_inspect_original_workspace_boundaries(tmp_path, sheet, escape):
    campaign = tmp_path / "run-1"
    for path in (campaign / "metrics").glob("*.json"):
        raw = read(path)
        for case, sides in raw["case_path_resolution"]["cases"].items():
            for side in sides.values():
                case_root = tmp_path if escape else Path(side["matched_root"])
                side.update(source="absolute", status="resolved_workspace", resolved=str(case_root / case))
        write(path, raw)
    checked, = audit(sheet, [tmp_path])["research_rows"]
    if escape:
        assert checked["nomination_status"] == "nomination_incomplete"
        assert checked["nomination_evidence"]["status"] == "conflict"
        assert "outside the declared roots" in checked["nomination_evidence"]["issues"][0]
    else:
        assert checked["nomination_status"] == "nominated"


def test_private_accepted_head_copy_can_replace_a_missing_exact_evaluated_path(tmp_path, sheet):
    campaign = tmp_path / "run-1"
    retain_evaluated_source(campaign, campaign / "candidate_workspaces/candidate-scored")
    checked, = audit(sheet, [tmp_path])["research_rows"]
    assert checked["nomination_status"] == "nominated"


@pytest.mark.parametrize("external_cases", [False, True])
def test_expanded_screening_counts_as_an_original_promotion_stage(tmp_path, sheet, external_cases):
    row = sheet["research_rows"][0]
    campaign = tmp_path / "run-1"
    summary_path = campaign / "campaign_summary.json"
    summary, status = read(summary_path), read(campaign / "status.json")
    first = summary["steps"][0]
    expand_raw = "metrics/expanded-screening.json"
    shutil.copyfile(campaign / first["protocol_result"]["raw_metrics_ref"], campaign / expand_raw)
    expanded = {**first, "base_source_ref": "branch:branch-a:accepted-head:1", "contract_passed": None,
                "verification_passed": None, "protocol_result": {**first["protocol_result"], "raw_metrics_ref": expand_raw}}
    first["decision"] = "expand_screening"
    summary["steps"].insert(1, expanded)
    for ordinal, step in enumerate(summary["steps"], 1):
        step["round"] = ordinal
    summary["run_result"]["evaluated_rounds"] = status["run_result"]["evaluated_rounds"] = 4
    write(summary_path, summary)
    write(campaign / "status.json", status)
    row.update(promotion_step_ref="run-1/campaign_summary.json#/steps/3", completed_stages=4)
    if external_cases:
        add_workdirs_with_external_cases(campaign)
    report = audit(sheet, [tmp_path])
    assert report["counts"]["promoted"] == 1
    assert report["research_rows"][0]["promotion_opportunity"]["completed_stages"] == 4


@pytest.mark.parametrize("move_to_another_allocation", [True, False])
def test_campaign_references_cannot_be_reassigned(tmp_path, sheet, move_to_another_allocation):
    row = sheet["research_rows"][0]
    plan = sheet["comparison_plans"][0]
    row["campaign_ref"] = plan["campaign_ref"] = "different-allocation"
    sheet["campaign_allocations"] = [allocation("different-allocation")] if move_to_another_allocation else []
    checked, = audit(sheet, [tmp_path])["research_rows"]
    assert checked["nomination_status"] == "nomination_incomplete"
    assert checked["nomination_evidence"]["status"] == ("conflict" if move_to_another_allocation else "unavailable")


@pytest.mark.parametrize(("name", "different_bytes", "expected"), [
    ("original_b0", False, "matches"),
    ("b0_fixed", False, "conflict"),
    ("original_b0", True, "conflict"),
])
def test_comparator_origin_checks_the_frozen_label_and_complete_tree(tmp_path, sheet, name, different_bytes, expected):
    plan = sheet["comparison_plans"][0]
    baseline = Path(plan["comparator_source"])
    baseline.mkdir()
    (baseline / "solver.py").write_text("VALUE = 0\n", encoding="utf-8")
    archive = tmp_path / "frozen-reference"
    shutil.copytree(baseline, archive)
    if different_bytes:
        (archive / "dependency.py").write_text("DEFAULT = 0\n", encoding="utf-8")
    plan["comparator_origin_ref"] = "historical-baseline.json"
    write(tmp_path / plan["comparator_origin_ref"], {"comparator_kind": name, "source_tree_ref": "frozen-reference"})
    outcome = result(sheet, tmp_path)
    assert outcome["comparator_origin"]["status"] == expected
    assert outcome["claim_status"] == "retained_protocol_pass"


@pytest.mark.parametrize(("deltas", "expected_interval", "original_gate"), [
    ([(6, 10), (0, 0), (-1, -3)], (-2, 8), "fail"),
    ([(4, 4)] * 3, (4, 4), "pass"),
    ([(1, 1)] * 3, (1, 1), "fail"),
])
def test_retained_case_effect_is_recomputed_from_the_original_pairs(
        tmp_path, sheet, deltas, expected_interval, original_gate):
    plan = sheet["comparison_plans"][0]
    grid = plan["stages"][-1]
    grid.update(cases=["a", "b", "c"], time_limit_sec={case: 10 for case in ("a", "b", "c")})
    config = {"case_aggregation": "paired_effect_median", "effect_metric": "distance"}
    write(Path(plan["protocol"]), config)
    output = Path(plan["output_root"])
    input_record = read(output / "input.json")
    input_record["resources"].update(max_solver_subprocesses=30, nominal_subject_seconds=300,
                                     guarded_subject_seconds=390, outer_hardwall_sec=450)
    plan["outer_hardwall_sec"] = 450
    write(output / "input.json", input_record)
    original = read(output / "terminal.json")
    protocol = original["retained"]
    protocol.update(case_ids=grid["cases"], gate_outcome=original_gate,
                    reason_codes=["FROZEN_PASS" if original_gate == "pass" else "FROZEN_FAIL_EFFECT"])
    raw = read(Path(protocol["raw_metrics_ref"]))
    pairs, cases = [], []
    for case, (left, right) in zip(grid["cases"], deltas, strict=True):
        effect = (left + right) / 2
        direction = "win" if effect > 0 else "loss" if effect < 0 else "tie"
        cases.append({"case_id": case, "comparison": direction, "delta": effect,
                      "metric_deltas": {"distance": effect}})
        pairs.extend({"case": case, "seed": seed, "comparison": direction, "delta": delta,
                      "metric_deltas": {"distance": delta}}
                     for seed, delta in zip(grid["seeds"], (left, right), strict=True))
    directions = [case["comparison"] for case in cases]
    counters = {"attempted_pairs": 6, "valid_pairs": 6, "failed_pairs": 0}
    protocol["stats"].update(counters, n_cases=3, wins=directions.count("win"), losses=directions.count("loss"),
                              ties=directions.count("tie"), win_rate=directions.count("win") / 3,
                              median_delta=cases[1]["delta"], ci_low=expected_interval[0], ci_high=expected_interval[1])
    raw.update(counters, case_ids=grid["cases"], gate_outcome=original_gate, reason_codes=protocol["reason_codes"],
               effect_metric="distance", case_aggregation={"method": "paired_effect_median",
                                                           "effect_metric": "distance", "equivalence_band": 0.0},
               pairs=pairs, total_pairs=6, case_level_results=cases)
    original["terminal_type"] = "PROMOTED_RETAINED" if original_gate == "pass" else "PROMOTED_NOT_RETAINED"
    original["counters"].update(solver_subprocesses=30, nominal_subject_seconds=300, guarded_subject_seconds=390)
    write(output / "terminal.json", original)
    write(Path(protocol["raw_metrics_ref"]), raw)
    stage = result(sheet, tmp_path)["stages"][-1]
    checks = stage["case_effect_audit"]
    assert checks["status"] == "checked"
    assert (checks["recomputed"]["ci_low"], checks["recomputed"]["ci_high"]) == expected_interval
    assert stage["gate_outcome"] == original_gate

    # A contradictory report cannot rewrite the original Protocol decision.
    original["retained"]["stats"]["ci_low"] += 1
    write(output / "terminal.json", original)
    altered = result(sheet, tmp_path)["stages"][-1]
    assert altered["case_effect_audit"]["issues"] == ["native_effect_or_interval_differs_from_paired_cells"]
    assert altered["gate_outcome"] == original_gate


@pytest.mark.parametrize("changed_copy", [None, "baseline", "candidate", "promoted"])
def test_full_source_bytes_are_checked_against_fixed_funnel_copies(tmp_path, sheet, changed_copy):
    plan = sheet["comparison_plans"][0]
    output = Path(plan["output_root"])
    copies = {role: output / "input_snapshots" / role for role in ("baseline", "candidate")}
    for role, field in (("baseline", "comparator_source"), ("candidate", "candidate_source")):
        source = Path(plan[field])
        source.mkdir(exist_ok=True)
        (source / "solver.py").write_text(f"ROLE = {role!r}\n", encoding="utf-8")
        (source / "dependency.py").write_text("DEFAULT = 0\n", encoding="utf-8")
        shutil.copytree(source, copies[role])
    copies["promoted"] = output / "promoted_candidate"
    shutil.copytree(copies["candidate"], copies["promoted"])
    if changed_copy:
        (copies[changed_copy] / "dependency.py").unlink()

    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_protocol_pass"
    expected = {role: "differs" if role == changed_copy else "matches" for role in copies}
    if changed_copy == "candidate":
        expected["promoted"] = "differs"
    assert outcome["source_bytes"] == expected


def population_files(root, sheet):
    plan = sheet["comparison_plans"][0]
    stage_cases = {grid["stage"]: grid["cases"] for grid in plan["stages"]}
    cases = root / "private_cases"
    cases.mkdir()
    for names in stage_cases.values():
        for name in names:
            (cases / name).write_text(name, encoding="utf-8")
    write(Path(plan["split"]), {"safe_data_roots": ["private_cases"],
                               **{STAGES[stage]: stage_cases[stage] for stage in STAGES if stage != "retained"}})
    write(Path(plan["retained_split"]), {"safe_data_roots": ["private_cases"], "frozen": stage_cases["retained"]})
    write(root / "visibility-review.json", {"frozen_before_confirmation": True})
    plan["independence_evidence_ref"] = "visibility-review.json"
    sheet["research_rows"][0]["exposure_record_ref"] = "exposures.json"
    write(root / "exposures.json", [{"case_ref": "private_cases/canary-a", "origin": "public canary",
                                    "exposure_kind": "available", "evidence_ref": "visibility-review.json"}])
    return cases


def test_population_audit_keeps_permitted_public_canary(tmp_path, sheet):
    population_files(tmp_path, sheet)
    outcome = result(sheet, tmp_path)
    assert outcome["population_audit"] == {"status": "recorded_cases_disjoint", "cases_checked": 6,
                                           "conflicts": [], "evidence_gaps": []}


@pytest.mark.parametrize("case_ref", ["private_cases/frozen-a", "renamed-case"])
@pytest.mark.parametrize("ledger_field", ["exposure_record_ref", "planned_exposure_record_ref"])
def test_unstarted_but_accessible_case_disqualifies_holdout_overlap(tmp_path, sheet, case_ref, ledger_field):
    cases = population_files(tmp_path, sheet)
    if case_ref == "renamed-case":
        shutil.copyfile(cases / "frozen-a", tmp_path / case_ref)
    write(tmp_path / "unused-task-case-list.json", [{
        "case_ref": case_ref, "origin": "readable unused task fixture",
        "exposure_kind": "available", "evidence_ref": "visibility-review.json", "seeds": [999],
    }])
    sheet["research_rows"].append({"campaign_ref": "not-started", "terminal_class": "not_run",
                                   ledger_field: "unused-task-case-list.json"})
    population = result(sheet, tmp_path)["population_audit"]
    assert population["status"] == "conflict"
    assert population["evidence_gaps"] == []
    overlap, = population["conflicts"]
    assert overlap["issue"] == "holdout_exposed"
    assert overlap["stage"] == "frozen"
    assert overlap["exposure"]["campaign_ref"] == "not-started"


def test_population_audit_combines_planned_and_actual_exposure(tmp_path, sheet):
    population_files(tmp_path, sheet)
    sheet["research_rows"][0]["planned_exposure_record_ref"] = "planned.json"
    write(tmp_path / "planned.json", [{"case_ref": "private_cases/frozen-a", "origin": "planned question",
                                      "exposure_kind": "available", "evidence_ref": "visibility-review.json"}])
    write(tmp_path / "exposures.json", [{"case_ref": "private_cases/retained-a", "origin": "native output",
                                        "exposure_kind": "executed", "evidence_ref": "visibility-review.json"}])
    population = result(sheet, tmp_path)["population_audit"]
    assert population["status"] == "conflict"
    assert population["evidence_gaps"] == []
    assert {conflict["stage"]: conflict["exposure"]["exposure_kind"] for conflict in population["conflicts"]} == {
        "frozen": "available", "retained": "executed",
    }


@pytest.mark.parametrize(("contents", "issue"), [
    (None, "planned_exposure_record_unavailable"),
    ({"coverage": "legacy metadata"}, "planned_exposure_record_invalid"),
    ([{"case_ref": "missing-kind"}], "planned_exposure_entry_invalid"),
    ([{"case_ref": "unknown-case", "origin": "declared tools", "exposure_kind": "unknown",
       "evidence_ref": "visibility-review.json"}], "unknown_case_exposure"),
])
def test_incomplete_planned_exposure_is_an_independence_gap(tmp_path, sheet, contents, issue):
    population_files(tmp_path, sheet)
    sheet["research_rows"].append({"campaign_ref": "not-started", "terminal_class": "not_run",
                                   "planned_exposure_record_ref": "planned.json"})
    if contents is not None:
        write(tmp_path / "planned.json", contents)
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_protocol_pass"
    assert outcome["population_audit"]["status"] == "unverified"
    gap, = outcome["population_audit"]["evidence_gaps"]
    assert gap["campaign_ref"] == "not-started"
    assert gap["issue"] == issue


def test_started_row_with_planned_exposure_still_requires_actual_record(tmp_path, sheet):
    population_files(tmp_path, sheet)
    row = sheet["research_rows"][0]
    row["planned_exposure_record_ref"] = row.pop("exposure_record_ref")
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_protocol_pass"
    assert outcome["population_audit"]["status"] == "unverified"
    gap, = outcome["population_audit"]["evidence_gaps"]
    assert gap["campaign_ref"] == row["campaign_ref"]
    assert gap["issue"] == "exposure_record_unavailable"


def test_explicitly_unresolved_planned_reference_preserves_independence_gap(tmp_path, sheet):
    population_files(tmp_path, sheet)
    row = sheet["research_rows"][0]
    row["planned_exposure_record_ref"] = None
    outcome = result(sheet, tmp_path)
    assert outcome["claim_status"] == "retained_protocol_pass"
    assert outcome["population_audit"]["status"] == "unverified"
    gap, = outcome["population_audit"]["evidence_gaps"]
    assert gap["campaign_ref"] == row["campaign_ref"]
    assert gap["issue"] == "planned_exposure_record_unavailable"


def test_distinct_holdout_panels_cannot_reuse_same_case_bytes(tmp_path, sheet):
    cases = population_files(tmp_path, sheet)
    shutil.copyfile(cases / "frozen-a", cases / "retained-a")
    population = result(sheet, tmp_path)["population_audit"]
    assert population["status"] == "conflict"
    assert population["conflicts"] == [{"stage": "retained", "case": "retained-a",
                                       "issue": "holdout_reuses_funnel_case",
                                       "other": {"stage": "frozen", "case": "frozen-a"}}]


@pytest.mark.parametrize("gap", ["split", "exposure", "unknown", "evidence", "population_case"])
def test_missing_population_evidence_remains_unverified(tmp_path, sheet, gap):
    cases = population_files(tmp_path, sheet)
    if gap == "split":
        (tmp_path / "retained_split.yaml").unlink()
    elif gap == "exposure":
        (tmp_path / "exposures.json").unlink()
    elif gap == "unknown":
        write(tmp_path / "exposures.json", [{"case_ref": "unknown-a", "origin": "review log",
                                            "exposure_kind": "unknown", "evidence_ref": "visibility-review.json"}])
    elif gap == "evidence":
        (tmp_path / "visibility-review.json").unlink()
    else:
        (cases / "retained-a").unlink()
    outcome = result(sheet, tmp_path)
    assert outcome["terminal_type"] == "PROMOTED_RETAINED"
    assert outcome["population_audit"]["status"] == "unverified"
    assert outcome["population_audit"]["evidence_gaps"]


def test_frozen_case_in_candidate_workspace_is_not_independent(tmp_path, sheet):
    cases = population_files(tmp_path, sheet)
    candidate = Path(sheet["comparison_plans"][0]["candidate_source"])
    shutil.copyfile(cases / "frozen-a", candidate / "frozen-a")
    population = result(sheet, tmp_path)["population_audit"]
    assert population["conflicts"] == [{"stage": "frozen", "case": "frozen-a",
                                       "issue": "holdout_in_subject_workspace", "subject": "candidate_source"}]


def test_planned_heldout_grid_must_match_frozen_population_manifest(tmp_path, sheet):
    population_files(tmp_path, sheet)
    retained = tmp_path / "retained_split.yaml"
    write(retained, {**read(retained), "frozen": ["other-retained"]})
    population = result(sheet, tmp_path)["population_audit"]
    assert population["conflicts"] == [{"issue": "stage_population_differs", "stage": "retained"}]
