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


@pytest.fixture
def sheet(tmp_path):
    row = {
        "campaign_ref": "run-1",
        "terminal_class": "interrupted",
        "initial_tree_ref": str(tmp_path / "initial"),
        "terminal_champion_tree_ref": str(tmp_path / "nomination"),
        "promotion_step_ref": "promotion.json",
        "verification_ref": "verification.json",
        "protocol_refs": ["protocol-result.json"],
        "formal_stage_limit": 4,
        "min_stages_from_start": 4,
        "completed_stages": 4,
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
    write(output / "terminal.json", {
        "status": "completed", "terminal_type": "PROMOTED_RETAINED", "stop_stage": "retained",
        "canary": canary, "stages": stages[:-1], "retained": stages[-1]["protocol"],
        "promotion": {"decision": "promote", "source": str(output / "promoted_candidate")},
        "counters": {"solver_subprocesses": 22, "nominal_subject_seconds": 220, "guarded_subject_seconds": 286},
    })
    return {"research_rows": [row], "comparison_plans": [plan], "confirmation_outputs": [record],
            "max_confirmations": 1}


def result(sheet, root):
    return audit(sheet, [root])["research_rows"][0]["confirmations"][0]


def test_audits_complete_native_retained_evidence_and_solver_budget(tmp_path, sheet):
    outcome = result(sheet, tmp_path)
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
        {"campaign_ref": "run-2", "terminal_class": "completed", "initial_tree_ref": "initial",
         "terminal_champion_tree_ref": "initial", "formal_stage_limit": 4, "completed_stages": 4,
         "min_stages_from_start": 4,
         "formal_candidate_paths": [{"remaining_stages": 3, "min_stages": 4}]},
        {"campaign_ref": "run-3", "terminal_class": "infra_failure"},
        {"campaign_ref": "run-4", "terminal_class": "not_run"},
    ])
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


@pytest.mark.parametrize("mutation", ["missing_disposition", "duplicate_pair", "wrong_baseline", "escaped_path", "extra_budget"])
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
    sheet["research_rows"].append({**sheet["research_rows"][0], "campaign_ref": "run-2"})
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
    initial, terminal = (tmp_path / name for name in ("initial", "champion_v1"))
    initial.mkdir()
    (initial / "solver.py").write_text("VALUE = 0\n", encoding="utf-8")
    shutil.copytree(initial, terminal)
    sheet = {"research_rows": [{"campaign_ref": "run", "terminal_class": "completed",
                                "initial_tree_ref": str(initial), "terminal_champion_tree_ref": str(terminal)}],
             "comparison_plans": [], "confirmation_outputs": [], "max_confirmations": 0}
    row, = audit(sheet, [tmp_path])["research_rows"]
    assert row["nomination_status"] == "no_candidate"
    assert row["initial_champion_bytes"] == "matches"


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
def test_unstarted_but_accessible_case_disqualifies_holdout_overlap(tmp_path, sheet, case_ref):
    cases = population_files(tmp_path, sheet)
    if case_ref == "renamed-case":
        shutil.copyfile(cases / "frozen-a", tmp_path / case_ref)
    write(tmp_path / "unused-task-case-list.json", [{
        "case_ref": case_ref, "origin": "readable unused task fixture",
        "exposure_kind": "available", "evidence_ref": "visibility-review.json", "seeds": [999],
    }])
    sheet["research_rows"].append({"campaign_ref": "not-started", "terminal_class": "not_run",
                                   "exposure_record_ref": "unused-task-case-list.json"})
    population = result(sheet, tmp_path)["population_audit"]
    assert population["status"] == "conflict"
    overlap, = population["conflicts"]
    assert overlap["issue"] == "holdout_exposed"
    assert overlap["stage"] == "frozen"
    assert overlap["exposure"]["campaign_ref"] == "not-started"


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
