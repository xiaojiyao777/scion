"""Synthetic checks of the P6 offline calculations and assignment ledger."""
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
from tools import p6_mechanism_study as p6
from tools import p7_confirmation_audit as p7


def declaration(phase="formal", repetitions=6, tasks_per_stratum=8):
    return {
        "study_ref": f"example-{phase}",
        "phase": phase,
        "repetitions": repetitions if phase == "formal" else 2,
        "task_seed": 15,
        "assignment_seed": 19,
        "analysis_seed": 53,
        "tasks": [
            {
                "task_ref": f"{phase}/{stratum}/{i}",
                "family_ref": f"{phase}/{stratum}/{i}-family",
                "stratum": stratum,
                "question_ref": f"{phase}/tasks/{stratum}/{i}.json",
                "initial_tree_ref": f"source/{stratum}/{i}",
                "configuration_ref": f"config/{stratum}/{i}.json",
                "reference_ref": f"{phase}/private/{stratum}/{i}.json",
                "exposure_record_ref": f"{phase}/audit/{stratum}/{i}.json",
            }
            for stratum in p6.STRATA for i in range(tasks_per_stratum)
        ],
    }


def results_for(ledger, outcomes):
    dispositions, reviews = [], []
    for row in ledger["runs"]:
        key = row["run_ref"]
        disposition = {
            "run_ref": key, "disposition": "no_candidate", "terminal_reason": "synthetic terminal",
            "terminal_ref": f"raw/{key}/status.json", "evidence_status": "usable",
            "costs": {"physical_calls": 3, "input_tokens": None},
        }
        dispositions.append(disposition)
        outcome = outcomes[row["stratum"]][row["arm"]]
        for letter in ("first", "second"):
            reviews.append({
                "run_ref": key, "reviewer_ref": letter,
                "assessment_ref": f"independent/{letter}/{key}.json",
                "judgment": "supported" if outcome else "not_supported",
                "claim_ref": f"raw/{key}/first-qualifying-claim" if outcome else None,
                "reason": "synthetic scoped finding" if outcome else "no qualifying evidence",
            })
    return {"dispositions": dispositions, "reviews": reviews, "study_issues": []}


def constant_outcome(a, b, c):
    return {stratum: dict(zip(p6.ARMS, (a, b, c), strict=True)) for stratum in p6.STRATA}


def handoff_case():
    study = declaration()
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(1, 0, 0))
    first, second, third, fourth = results["dispositions"][:4]
    first.update(disposition="interrupted", terminal_reason="stopped after an earlier promotion")
    third.update(disposition="not_run", terminal_reason="batch stop", terminal_ref=None,
                 evidence_status="missing", costs={})
    results["dispositions"].remove(fourth)

    def evidence(row, promoted):
        raw = f"raw/{row['run_ref']}"
        return {
            "run_ref": row["run_ref"],
            "initial_tree_ref": f"{raw}/champions/champion_v1",
            "terminal_champion_tree_ref": (
                f"{raw}/champions/champion_v2" if promoted else f"{raw}/final_copy"
            ),
            "promotion_step_ref": f"{raw}/campaign_summary.json#/steps/3" if promoted else None,
            "verification_ref": f"{raw}/campaign_summary.json#/steps/0" if promoted else None,
            "protocol_refs": [f"{raw}/metrics/frozen.json"] if promoted else [],
            "exposure_record_ref": None,
            "configuration_ref": f"{raw}/configuration.json",
            "cost_ref": "results.json",
            "completed_stages": 4 if promoted else 1,
        }

    return study, ledger, results, [evidence(first, True), evidence(second, False)]


def test_handoff_preserves_every_assignment_and_promotion_before_interruption(tmp_path):
    study, ledger, results, evidence = handoff_case()
    before = deepcopy(results)
    report = p6.handoff(study, ledger, results, evidence)
    rows = report["research_rows"]
    assert [row["campaign_ref"] for row in rows] == [row["run_ref"] for row in ledger["runs"]]
    promoted, no_candidate, not_run, missing = rows[:4]
    assert promoted["terminal_class"] == "interrupted"
    assert promoted["promotion_step_ref"] == evidence[0]["promotion_step_ref"]
    assert promoted["frozen_initial_tree_ref"] == ledger["runs"][0]["initial_tree_ref"]
    assert promoted["initial_tree_ref"] != promoted["frozen_initial_tree_ref"]
    assert promoted["handoff_evidence_status"] == "references_partial"
    assert promoted["p6_evidence_status"] == "usable"
    assert no_candidate["p6_disposition"] == "no_candidate"
    assert not_run["terminal_reason"] == "batch stop"
    assert not_run["handoff_evidence_status"] == "not_applicable"
    assert not_run["terminal_champion_tree_ref"] is None
    assert missing["terminal_class"] == "unreported" and missing["terminal_ref"] is None
    for row_index, row in enumerate(rows[:2]):
        files = {row["initial_tree_ref"]: "value = 0\n",
                 row["terminal_champion_tree_ref"]: f"value = {1 if row_index == 0 else 0}\n"}
        for ref, content in files.items():
            tree = tmp_path / ref
            tree.mkdir(parents=True)
            (tree / "solver.py").write_text(content)
    audited = p7.audit({**report, "comparison_plans": [], "confirmation_outputs": [],
                        "max_confirmations": 0}, [tmp_path])
    assert [row["nomination_status"] for row in audited["research_rows"][:4]] == [
        "nomination_incomplete", "nomination_incomplete", "not_run", "nomination_incomplete",
    ]
    assert results == before
    results["reviews"].clear()
    assert p6.handoff(study, ledger, results, evidence) == report


def test_handoff_cli_retains_unavailable_evidence_status(tmp_path):
    study, ledger, results, evidence = handoff_case()
    absent = evidence[0]
    absent.update(dict.fromkeys((*p6.HANDOFF_REFS, "completed_stages")))
    absent["protocol_refs"] = []
    results["dispositions"][0]["evidence_status"] = "missing"
    inputs = [tmp_path / f"input-{i}.json" for i in range(4)]
    for path, payload in zip(inputs, (study, ledger, results, evidence), strict=True):
        path.write_text(json.dumps(payload))
    output = tmp_path / "handoff.json"
    proc = subprocess.run([sys.executable, p6.__file__, "handoff", *inputs, output],
                          capture_output=True, check=False)
    assert proc.returncode == 0, proc.stderr
    first = json.loads(output.read_text())["research_rows"][0]
    assert first["p6_evidence_status"] == "missing"
    assert first["handoff_evidence_status"] == "references_missing"
    assert first["initial_tree_ref"] is None and first["promotion_step_ref"] is None


@pytest.mark.parametrize("problem", ["duplicate", "unstarted", "contradictory", "over_budget"])
def test_handoff_validates_run_and_artifact_binding(problem):
    study, ledger, results, evidence = handoff_case()
    if problem == "duplicate":
        evidence.append(deepcopy(evidence[0]))
        reason = "duplicate handoff evidence"
    elif problem == "unstarted":
        evidence[0]["run_ref"] = results["dispositions"][2]["run_ref"]
        reason = "requires a started run"
    elif problem == "contradictory":
        evidence[1]["promotion_step_ref"] = evidence[0]["promotion_step_ref"]
        reason = "conflicts with the run disposition"
    else:
        evidence[0]["completed_stages"] = 5
        reason = "exceed the frozen allocation"
    with pytest.raises(ValueError, match=reason):
        p6.handoff(study, ledger, results, evidence)


def test_analysis_preserves_actual_call_overrun_without_changing_other_rows():
    study = declaration()
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(1, 1, 1))
    first = ledger["runs"][0]
    cap = first["budget"]["physical_calls"]
    results["dispositions"][0]["costs"]["physical_calls"] = cap + 1
    report = p6.analyze(study, ledger, results, synthetic=True)
    assert report["runs"][0]["actual"]["costs"]["physical_calls"] == cap + 1
    assert report["study_issues"] == [f"{first['run_ref']}: {cap + 1} calls exceed frozen cap {cap}"]
    assert all(row["classification"] == "incomplete" for row in report["contrasts"].values())
    assert len(report["runs"]) == len(ledger["runs"])


@pytest.mark.parametrize("stop", ["local_failure", "provider_failure", "resource_stop",
                                "infra_failure", "interrupted"])
def test_partial_run_keeps_trace_cost_and_evidence_separate_from_unstarted(stop):
    study = declaration()
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(1, 1, 1))
    first, second = results["dispositions"][:2]
    first.update(disposition=stop, terminal_reason="fixture stop after partial evidence",
                 trace_refs=["partial/h-turn.json", "partial/c-turn.json"],
                 costs={"physical_calls": 2, "outer_wall_seconds": 6.5, "research_wall_seconds": 0,
                        "total_wall_seconds": 10, "output_tokens": None, "formal_evaluated_rounds": 0})
    first["missing_costs"] = {field: "not recorded in fixture"
                              for field in p6.AUDIT_COSTS if first["costs"].get(field) is None}
    second.update(disposition="not_run", terminal_reason="batch stop", terminal_ref=None,
                  evidence_status="missing", trace_refs=[], costs={})
    results["reviews"] = [r for r in results["reviews"] if r["run_ref"] != second["run_ref"]]

    report = p6.analyze(study, ledger, results, synthetic=True)
    measured, unstarted = report["runs"][:2]
    assert measured["actual"] == first and measured["Y"] == 1
    assert unstarted["actual"] == second and unstarted["Y_reason"] == "not_run"
    assert report["costs"]["total_wall_seconds"]["known_total"] == 10
    assert report["costs"]["outer_wall_seconds"]["known_total"] == 6.5
    assert report["costs"]["output_tokens"] == {
        "known_total": 0, "known_rows": 1, "unknown_rows": len(ledger["runs"]) - 1,
    }
    assert report["costs"]["formal_evaluated_rounds"] == {
        "known_total": 0, "known_rows": 2, "unknown_rows": len(ledger["runs"]) - 2,
    }


def test_unstarted_cannot_claim_execution_trace_even_with_zero_cost():
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = {"dispositions": [{
        "run_ref": ledger["runs"][0]["run_ref"], "disposition": "not_run",
        "terminal_reason": "batch stop", "terminal_ref": None, "evidence_status": "missing",
        "trace_refs": ["copied/turn.json"], "costs": {"physical_calls": 0},
    }], "reviews": [], "study_issues": []}
    with pytest.raises(ValueError, match="not_run cannot contain execution evidence"):
        p6.pilot(study, ledger, results, synthetic=True)


@pytest.mark.parametrize("usage", ["research_wall_seconds", "research_cpu_seconds",
                                 "public_storage_bytes", "formal_evaluated_rounds", "outer_wall_seconds",
                                 "started_subjects", "started_analyses", "started_checkers"])
def test_recorded_budget_overrun_preserves_actual_usage_and_flags_comparability(usage):
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 0, 0))
    chosen = next(row for row in ledger["runs"] if row["arm"] == "B")
    measured = next(row for row in results["dispositions"] if row["run_ref"] == chosen["run_ref"])
    limit = chosen["budget"][p6.BUDGET_USAGE[usage]]
    measured["costs"][usage] = limit + 1
    report = p6.pilot(study, ledger, results, synthetic=True)
    assert report["study_issues"] == [f"{chosen['run_ref']}: {limit + 1} {usage} exceed frozen cap {limit}"]
    assert report["costs"][usage]["known_total"] == limit + 1
    assert report["planning_scope"] == "synthetic_fixture"


def test_public_run_counts_preserve_missing_measurements_and_flag_disabled_arm():
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 0, 0))
    chosen = next(row for row in ledger["runs"] if row["arm"] == "A")
    measured = next(row for row in results["dispositions"] if row["run_ref"] == chosen["run_ref"])
    measured["costs"].update(started_subjects=1, started_analyses=0, started_checkers=None)
    report = p6.pilot(study, ledger, results, synthetic=True)
    assert report["study_issues"] == [f"{chosen['run_ref']}: 1 started_subjects exceed frozen cap 0"]
    assert report["costs"]["started_subjects"] == {"known_total": 1, "known_rows": 1, "unknown_rows": 23}
    assert report["costs"]["started_analyses"] == {"known_total": 0, "known_rows": 1, "unknown_rows": 23}
    assert report["costs"]["started_checkers"] == {"known_total": None, "known_rows": 0, "unknown_rows": 24}
    measured["costs"]["started_subjects"] = 0.5
    with pytest.raises(ValueError, match="cost count must be integer"):
        p6.pilot(study, ledger, results, synthetic=True)


@pytest.mark.parametrize("private_field", ["reference_ref", "exposure_record_ref"])
def test_public_question_cannot_point_to_another_tasks_operator_file(private_field):
    study = declaration("pilot")
    shared = study["tasks"][0]["question_ref"]
    study["tasks"][1][private_field] = f"{shared}#operator-evidence"
    with pytest.raises(ValueError, match="public question path"):
        p6.assign(study)


def test_assignment_replays_fixed_disjoint_cycles():
    study = declaration("pilot")
    ledger = p6.assign(study)
    assert len(ledger["blocks"]) == 8
    assert len(ledger["runs"]) == 24
    assert ledger["ceiling"] == {
        "campaigns": 24, "physical_calls": 2880, "outer_wall_seconds": 108000,
        "formal_evaluated_rounds": 96, "public_wall_seconds": 16800,
        "public_cpu_seconds": 11040, "public_storage_bytes": 20 * 1024**3,
        "public_subject_runs": 960, "public_analysis_runs": 960, "public_checker_runs": 960,
        "external_confirmations": 0,
    }
    for field in ledger["runs"][0]["budget"]:
        if field != "per_solve_seconds":
            assert sum(row["budget"][field] for row in ledger["runs"]) == ledger["ceiling"][field]
    for cycle in (ledger["blocks"][:4], ledger["blocks"][4:]):
        assert {block["stratum"] for block in cycle} == set(p6.STRATA)
    for block, group in zip(ledger["blocks"], range(0, 24, 3), strict=True):
        rows = ledger["runs"][group : group + 3]
        assert {row["arm"] for row in rows} == set(p6.ARMS)
        assert [row["slot_index"] for row in rows] == [1, 2, 3]
        for row in rows:
            assert row["block_ref"] == block["block_ref"]
            assert row["initial_tree_ref"] == block["initial_tree_ref"]
            assert row["run_intent"] == "formal_target"
            assert row["public_observation_enabled"] == (row["arm"] != "A")
            assert row["research_materials_enabled"] == (row["arm"] == "C")
            public_run_cap = {"open": 96, "diagnostic": 24}[row["stratum"].split("/")[1]]
            for budget_field in p6.PUBLIC_RUN_BUDGETS.values():
                assert row["budget"][budget_field] == (0 if row["arm"] == "A" else public_run_cap)
    assert [row["arm"] for row in ledger["runs"][:3]] == ["B", "A", "C"]
    study["tasks"].reverse()
    assert p6.verify(study, ledger) == ledger


@pytest.mark.parametrize("mutation", ["remove", "duplicate", "source", "order", "type"])
def test_assignment_audit_rejects_mutation(mutation):
    study = declaration("pilot")
    ledger = p6.assign(study)
    if mutation == "remove":
        ledger["runs"].pop()
    elif mutation == "duplicate":
        ledger["runs"].append(ledger["runs"][0])
    elif mutation == "source":
        ledger["runs"][0]["initial_tree_ref"] = "other/source"
    elif mutation == "order":
        ledger["runs"][0], ledger["runs"][1] = ledger["runs"][1], ledger["runs"][0]
    else:
        ledger["runs"][0]["slot_index"] = True
    with pytest.raises(ValueError, match="assignment differs"):
        p6.verify(study, ledger)


def test_pilot_and_formal_task_families_checked_separately():
    pilot = declaration("pilot")
    formal = declaration()
    p6.check_disjoint_tasks(pilot, formal)
    formal["tasks"][0]["family_ref"] = pilot["tasks"][0]["family_ref"]
    with pytest.raises(ValueError, match="overlap by family_ref"):
        p6.check_disjoint_tasks(pilot, formal)


@pytest.mark.parametrize("outcome,repeats,expected_counts", [
    ((0, 0, 0), 19, (0, 0)),
    ((0, 1, 0), 35, (2, 2)),
])
def test_pilot_precision_and_budget_bounds(outcome, repeats, expected_counts):
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(*outcome))
    cap = {"physical_calls": 30000, "outer_wall_seconds": 2_000_000,
           "public_storage_bytes": 400 * 1024**3}
    report = p6.pilot(study, ledger, results, cap, synthetic=True)
    assert report["repetitions_per_stratum"] == repeats
    assert report["formal_ceiling"]["campaigns"] == 12 * repeats
    assert report["formal_ceiling"]["physical_calls"] == 1440 * repeats
    assert report["formal_ceiling"]["outer_wall_seconds"] == 54000 * repeats
    assert report["formal_ceiling"]["formal_evaluated_rounds"] == 48 * repeats
    assert report["planning_scope"] == "synthetic_fixture"
    for values, count in zip(report["contrasts"].values(), expected_counts, strict=True):
        assert all(item["known_discordant"] == count and item["unknown"] == 0 for item in values.values())
    assert report["funding"]["status"] == ("within_cap" if repeats == 19 else "exceeds_cap")
    assert max(report["planned_halfwidths"].values()) <= 0.20


@pytest.mark.parametrize("problem", ["unstarted", "initial_review_missing", "evidence_missing", "disposition_missing"])
def test_pilot_unknown_pair_contributes_upper_bound(problem):
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 0, 0))
    target = next(row for row in ledger["runs"] if row["arm"] == "B")
    key = target["run_ref"]
    actual = next(row for row in results["dispositions"] if row["run_ref"] == key)
    indexes = [i for i, row in enumerate(results["reviews"]) if row["run_ref"] == key]
    if problem == "unstarted":
        actual.update(disposition="not_run", terminal_reason="shared auth stop", terminal_ref=None,
                      evidence_status="missing", costs={})
        for i in reversed(indexes):
            results["reviews"].pop(i)
    elif problem == "initial_review_missing":
        results["reviews"].pop(indexes[1])
    elif problem == "evidence_missing":
        actual["evidence_status"] = "missing"
    else:
        results["dispositions"].remove(actual)
    report = p6.pilot(study, ledger, results, synthetic=True)
    for counts in report["contrasts"].values():
        assert counts[target["stratum"]] == {
            "known_discordant": 0, "unknown": 1, "planning_discordance": 1, "planning_variance": 0.75,
        }
    assert report["planning_scope"] == "synthetic_fixture"
    assert report["repetitions_per_stratum"] > 19


def test_hand_calculated_contrasts_and_missing_review_bounds():
    study = declaration()
    ledger = p6.assign(study)
    outcomes = {stratum: dict(zip(p6.ARMS, outcome, strict=True)) for stratum, outcome in zip(
        p6.STRATA, [(0, 1, 1), (0, 1, 0), (1, 1, 1), (0, 0, 1)], strict=True)}
    results = results_for(ledger, outcomes)
    report = p6.analyze(study, ledger, results, synthetic=True)
    assert report["by_arm"] == {"A": 0.25, "B": 0.75, "C": 0.75}
    ba, cb = (report["contrasts"][name] for name in ("B-A", "C-B"))
    assert (ba["effect"], cb["effect"]) == (0.5, 0.0)
    assert ba["halfwidth"] == pytest.approx(0.2636151208123841)
    assert ba["interval"] == pytest.approx([0.23638487918761591, 0.763615120812384])
    assert ba["classification"] == "insufficient"
    assert report["costs"]["physical_calls"] == {"known_total": 216, "known_rows": 72, "unknown_rows": 0}
    assert report["costs"]["input_tokens"] == {"known_total": None, "known_rows": 0, "unknown_rows": 72}
    target = next(row for row in ledger["runs"] if row["stratum"] == p6.STRATA[1] and row["arm"] == "B")
    dissent = next(row for row in results["reviews"] if row["run_ref"] == target["run_ref"])
    dissent.update(judgment="not_supported", claim_ref=None)
    updated = p6.analyze(study, ledger, results, synthetic=True)
    assert updated["contrasts"]["B-A"]["sensitivity_bounds"] == pytest.approx([11/24, 1/2])
    assert updated["contrasts"]["C-B"]["sensitivity_bounds"] == pytest.approx([0, 1/24])
    assert updated["contrasts"]["B-A"]["effect"] == pytest.approx(11/24)
    assert updated["contrasts"]["C-B"]["effect"] == pytest.approx(1/24)
    assert next(row for row in updated["runs"] if row["run_ref"] == target["run_ref"])["Y_reason"] == "reviews_disagree"


def test_boundaries_stop_one_arm_without_dropping_any_run():
    study = declaration(repetitions=20)
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 1, 1))
    reviewed = p6.analyze(study, ledger, results, synthetic=True)
    assert reviewed["contrasts"]["B-A"]["classification"] == "supports_practical_gain"
    assert reviewed["contrasts"]["C-B"]["classification"] == "does_not_support_target_gain"
    actual = results["dispositions"][-1]
    actual.update(disposition="not_run", terminal_reason="shared fault", terminal_ref=None,
                  evidence_status="missing", costs={})
    results["reviews"] = [row for row in results["reviews"] if row["run_ref"] != actual["run_ref"]]
    stopped = p6.analyze(study, ledger, results, synthetic=True)
    assert len(stopped["runs"]) == 240
    assert stopped["runs"][-1]["Y_reason"] == "not_run"
    assert stopped["runs"][-1]["missing_for_sensitivity"] is False
    assert all(item["classification"] == "incomplete" for item in stopped["contrasts"].values())


def test_resource_stop_preserves_reviewed_evidence_within_budget():
    study = declaration(tasks_per_stratum=1, repetitions=20)
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 1, 1))
    target = next(row for row in ledger["runs"] if row["arm"] == "B")
    recorded = next(row for row in results["dispositions"] if row["run_ref"] == target["run_ref"])
    recorded.update(disposition="resource_stop", terminal_reason="after supported conclusion")
    reported = p6.analyze(study, ledger, results, synthetic=True)
    measured = next(row for row in reported["runs"] if row["run_ref"] == target["run_ref"])
    assert measured["Y"] == 1
    contrast = reported["contrasts"]["B-A"]
    assert contrast["main_classification"] == "supports_practical_gain"
    assert contrast["classification"] == "insufficient"
    assert contrast["task_cluster"] is None


def test_independent_scores_for_different_claims_are_disagreement():
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(1, 1, 1))
    results["reviews"][0]["claim_ref"] = "a different claim"
    report = p6.pilot(study, ledger, results, synthetic=True)
    assert report["repetitions_per_stratum"] > 19
    assert report["planning_scope"] == "synthetic_fixture"


@pytest.mark.parametrize("field", ["reviewer_ref", "assessment_ref"])
def test_duplicate_initial_review_rejected(field):
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 0, 0))
    results["reviews"][1][field] = results["reviews"][0][field]
    with pytest.raises(ValueError, match="requires independent reviews"):
        p6.pilot(study, ledger, results, synthetic=True)


def test_review_validation_separates_invalid_bundle_from_unknown():
    study = declaration("pilot")
    ledger = p6.assign(study)
    results = results_for(ledger, constant_outcome(0, 0, 0))
    invalid = deepcopy(results)
    invalid["dispositions"].append(invalid["dispositions"][0])
    with pytest.raises(ValueError, match="duplicate disposition"):
        p6.pilot(study, ledger, invalid, synthetic=True)
    invalid = deepcopy(results)
    invalid["reviews"][0]["run_ref"] = "unassigned review"
    with pytest.raises(ValueError, match="unassigned run"):
        p6.pilot(study, ledger, invalid, synthetic=True)
    invalid = deepcopy(results)
    invalid["dispositions"][0]["costs"]["physical_calls"] = 0.1
    with pytest.raises(ValueError, match="cost count must be integer"):
        p6.pilot(study, ledger, invalid, synthetic=True)


def test_randomization_exact_and_sampled_zero_handling():
    exact = p6._sign_test([1, 1, 0], 7)
    assert exact == {"method": "exact", "p": 0.5, "assignments": 8}
    sampled = p6._sign_test([1] * 20, 7)
    assert sampled == p6._sign_test([1] * 20, 7)
    assert sampled["method"] == "sampled"
    assert sampled["p"] >= 1 / 100001
    assert p6._sign_test([0] * 20, 7)["p"] == 1


def test_ordinary_json_cli_uses_existing_plan_and_exclusive_outputs(tmp_path):
    script = Path(p6.__file__)
    inputs, assigned, result, report = (tmp_path / name for name in (
        "declared.json", "assigned.json", "results.json", "report.json",
    ))
    inputs.write_text(json.dumps(declaration("pilot")))

    def invoke(*args):
        return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, check=False)

    assert invoke("assign", inputs, assigned).returncode == 0
    assert invoke("verify", inputs, assigned).returncode == 0
    ledger = json.loads(assigned.read_text())
    result.write_text(json.dumps(results_for(ledger, constant_outcome(0, 0, 0))))
    assert invoke("pilot", inputs, assigned, result, report, "--synthetic").returncode == 0
    before = report.read_bytes()
    synthetic = json.loads(before)
    assert synthetic["repetitions_per_stratum"] == 19
    assert synthetic["review_basis"] == "summary_only_calculation"
    assert synthetic["planning_scope"] == "synthetic_fixture"
    assert invoke("pilot", inputs, assigned, result, report, "--synthetic").returncode == 2
    assert report.read_bytes() == before
