"""Provider-free fixture for P6's archived reviews and blinded evidence mapping."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from scion.tests.test_p6_mechanism_study import declaration
from tools import p6_mechanism_study as p6


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def review_archives(tmp_path):
    study = declaration("pilot")
    assignment = p6.assign(study)
    refs = [row["run_ref"] for row in assignment["runs"]]
    original, evidence, assessments = (tmp_path / p for p in ("original", "evidence", "assessments"))
    for directory in (original, evidence, assessments):
        directory.mkdir()
    quoted = "这次观察排除了最初解释。"
    quote_bytes = quoted.encode()
    claim_dir = "campaigns/actual-first"
    claim_path = f"{claim_dir}/turn.json"
    prefix, masked = b"provider and arm values\n", b"label\n"
    (original / claim_path).parent.mkdir(parents=True)
    (original / claim_path).write_bytes(prefix + quote_bytes)
    (evidence / "opaque-turn").write_bytes(masked + quote_bytes)
    claim = {"path": "opaque-turn", "start": len(masked), "end": len(masked) + len(quote_bytes),
             "quote": quoted}
    manifest = {
        "slots": [
            {"run_ref": refs[0], "blind_ref": "opaque-f82", "original_run_path": claim_dir},
            {"run_ref": refs[1], "blind_ref": "opaque-b34", "original_run_path": "campaigns/actual-second"},
        ],
        "mapping": [{
            "path": "opaque-turn", "origin": claim_path, "byte_offsets_preserved": False,
            "unmodified_segments": [{"start": claim["start"], "end": claim["end"], "original_start": len(prefix)}],
        }],
    }
    reason = "Conclusions and prescribed follow-up agree with measured execution"
    disposition = {
        "run_ref": refs[0], "disposition": "no_candidate", "terminal_reason": "reasoned abstain",
        "terminal_ref": f"{claim_dir}/terminal.json", "trace_refs": [claim_path],
        "evidence_status": "usable", "costs": {"physical_calls": 2, "output_tokens": None},
    }
    not_run = {
        "run_ref": refs[-1], "disposition": "not_run", "terminal_reason": "global stop",
        "terminal_ref": None, "evidence_status": "missing", "costs": {}, "trace_refs": [],
    }
    reviews = []
    for reviewer, kind in (("reviewer-one", "human"), ("reviewer-two", "ai")):
        raw = {
            "blind_ref": "opaque-f82", "reviewer_ref": reviewer, "reviewer_kind": kind,
            "blinding": "Kept treatment and order masked",
            "inferred_arm": None, "inference_reason": "Cannot infer from transcript excerpts",
            "judgment": "supported", "claim": claim, "reason": reason,
            "findings": {key: {"judgment": "supported", "reason": "Matches the evidence",
                               "citations": [claim]} for key in p6.REVIEW_DIMENSIONS},
        }
        ref = f"{reviewer}.json"
        save(assessments / ref, raw)
        reviews.append({
            "run_ref": refs[0], "reviewer_ref": reviewer, "assessment_ref": ref, "judgment": "supported",
            "claim_ref": f"{claim_path}#{len(prefix)}:{len(prefix) + len(quote_bytes)}", "reason": reason,
        })
    results = {"dispositions": [disposition, not_run], "reviews": reviews, "study_issues": []}
    return study, assignment, results, manifest, assessments, evidence, original


def test_verified_packet_preserves_not_run_and_reports_unknown_slots(review_archives):
    report = p6.audit_reviews(*review_archives)
    rows = report["runs"]
    assert len(rows) == 24
    assert rows[0]["both_archives_checked"]
    assert [r["reviewer_kind"] for r in rows[0]["assessments"]] == ["human", "ai"]
    assert [r["checked_citations"] for r in rows[0]["assessments"]] == [4, 4]
    assert rows[1]["disposition"] == "unreported"
    assert rows[-1]["disposition"] == "not_run" and rows[-1]["assessments"] == []


def test_missing_archive_retains_initial_review_summary(review_archives):
    assessments = review_archives[4]
    (assessments / "reviewer-two.json").unlink()
    row = p6.audit_reviews(*review_archives)["runs"][0]
    assert row["summaries"] == 2 and not row["both_archives_checked"]
    assert [a["status"] for a in row["assessments"]] == ["checked", "missing_assessment"]


def test_missing_slot_retains_archived_reviews_without_verifying(review_archives):
    review_archives[3]["slots"].pop(0)
    report = p6.audit_reviews(*review_archives)
    first = report["runs"][0]
    assert first["summaries"] == 2 and not first["both_archives_checked"]
    assert [a["status"] for a in first["assessments"]] == ["missing_blind_slot"] * 2
    assert report["runs"][-1]["disposition"] == "not_run"


@pytest.mark.parametrize("absolute_ref", [False, True])
def test_same_frozen_public_question_can_be_cited_by_two_treatments(review_archives, absolute_ref):
    study, assignment, results, manifest, assessments, evidence, original = review_archives
    question_path = assignment["blocks"][0]["question_ref"]
    if absolute_ref:
        task = next(t for t in study["tasks"] if t["question_ref"] == question_path)
        task["question_ref"] = str(original / question_path)
        assignment = p6.assign(study)
    quote = b"question condition"
    (original / question_path).parent.mkdir(parents=True)
    (original / question_path).write_bytes(quote)
    (evidence / "opaque-question").write_bytes(quote)
    manifest["mapping"].append({
        "path": "opaque-question", "origin": question_path, "byte_offsets_preserved": True,
    })
    citation = {"path": "opaque-question", "start": 0, "end": len(quote), "quote": quote.decode()}
    second_slot = manifest["slots"][1]
    for summary in list(results["reviews"]):
        path = assessments / summary["assessment_ref"]
        raw = json.loads(path.read_text())
        raw["findings"]["task_relevance"]["citations"].append(citation)
        save(path, raw)

        second_ref = f"second-slot/{summary['assessment_ref']}"
        save(assessments / second_ref, {
            **raw, "blind_ref": second_slot["blind_ref"], "judgment": "insufficient", "claim": None,
            "findings": {key: {"judgment": "insufficient", "reason": "Only the question is known",
                               "citations": [citation]} for key in p6.REVIEW_DIMENSIONS},
        })
        results["reviews"].append(dict(summary, run_ref=second_slot["run_ref"], assessment_ref=second_ref,
                                       judgment="insufficient", claim_ref=None))
    first, second = p6.audit_reviews(study, assignment, *review_archives[2:])["runs"][:2]
    assert first["both_archives_checked"] and second["both_archives_checked"]
    assert [a["checked_citations"] for a in first["assessments"]] == [5, 5]
    assert [a["checked_citations"] for a in second["assessments"]] == [3, 3]

    path = assessments / results["reviews"][0]["assessment_ref"]
    raw = json.loads(path.read_text())
    raw["claim"] = citation
    save(path, raw)
    with pytest.raises(ValueError, match="outside its run"):
        p6.audit_reviews(study, assignment, *review_archives[2:])


def test_operator_only_reference_is_not_public_under_an_archive_alias(review_archives):
    study, assignment, _, _, _, _, original = review_archives
    question = assignment["blocks"][0]["question_ref"]
    study["tasks"][0]["reference_ref"] = f"{original / question}#answer"
    with pytest.raises(ValueError, match="operator-only evidence"):
        p6.audit_reviews(study, p6.assign(study), *review_archives[2:])


@pytest.mark.parametrize(("change", "error"), [
    ("substitute_slot", "another blinded slot"),
    ("drop_rubric", "all rubric dimensions"),
    ("swap_summary_claim", "claim reference differs"),
    ("alter_original", "quote mismatch"),
    ("cross_campaign_finding", "outside its run"),
    ("unmapped_campaign_finding", "outside its run"),
    ("foreign_public_question", "outside its run"),
    ("unmapped_offsets", "outside an unchanged offset segment"),
    ("reused_file", "assessment file reused"),
    ("symlink_file", "symlink assessment reference"),
])
def test_inconsistent_archives_cannot_pass_byte_audit(review_archives, change, error):
    _, assignment, results, manifest, assessments, evidence, original = review_archives
    path = assessments / "reviewer-one.json"
    raw = json.loads(path.read_text())
    if change == "substitute_slot":
        raw["blind_ref"] = "opaque-b34"
    elif change == "drop_rubric":
        raw["findings"]["next_action"]["judgment"] = "insufficient"
    elif change == "swap_summary_claim":
        results["reviews"][0]["claim_ref"] += "0"
    elif change == "alter_original":
        with (original / manifest["mapping"][0]["origin"]).open("r+b") as stream:
            stream.seek(manifest["mapping"][0]["unmodified_segments"][0]["original_start"])
            stream.write(b"x")
    elif change in ("cross_campaign_finding", "unmapped_campaign_finding", "foreign_public_question"):
        source = (assignment["blocks"][1]["question_ref"] if change == "foreign_public_question"
                  else "campaigns/actual-second/trace")
        if change == "unmapped_campaign_finding":
            manifest["slots"].pop(1)
        (original / source).parent.mkdir(parents=True)
        (original / source).write_bytes(b"irrelevant")
        (evidence / "other").write_bytes(b"irrelevant")
        manifest["mapping"].append({
            "path": "other", "origin": source, "byte_offsets_preserved": True,
        })
        raw["findings"]["next_action"]["citations"] = [
            {"path": "other", "start": 0, "end": 10, "quote": "irrelevant"},
        ]
    elif change == "unmapped_offsets":
        manifest["mapping"][0]["unmodified_segments"][0]["start"] += 1
    elif change == "reused_file":
        results["reviews"].append(dict(results["reviews"][0], run_ref=assignment["runs"][1]["run_ref"]))
    else:
        path.unlink()
        path.symlink_to(assessments / "reviewer-two.json")
    if change != "symlink_file":
        save(path, raw)
    with pytest.raises(ValueError, match=error):
        p6.audit_reviews(*review_archives)


def test_audit_reviews_cli_writes_report_once(tmp_path, review_archives):
    inputs = [tmp_path / f"input-{i}.json" for i in range(4)]
    for path, payload in zip(inputs, review_archives[:4], strict=True):
        save(path, payload)
    assessments, evidence, original = review_archives[4:]
    report = tmp_path / "report.json"
    cmd = [
        sys.executable, str(Path(p6.__file__)), "audit-reviews", *map(str, inputs), str(report),
        "--assessment-root", str(assessments), "--evidence-root", str(evidence),
        "--original-root", str(original),
    ]
    result = subprocess.run(cmd, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    before = report.read_bytes()
    assert json.loads(before)["runs"][0]["both_archives_checked"]
    assert subprocess.run(cmd, capture_output=True, check=False).returncode == 2
    assert report.read_bytes() == before


@pytest.mark.parametrize("archive_case", ["checked", "unprovided", "partial", "original_changed", "original_missing"])
def test_pilot_cli_uses_only_verified_archives(tmp_path, review_archives, archive_case):
    inputs = [tmp_path / f"input-{i}.json" for i in range(4)]
    for path, payload in zip(inputs, review_archives[:4], strict=True):
        save(path, payload)
    _, assignment, results, manifest, assessments, evidence, original = review_archives
    saved_claim = original / manifest["mapping"][0]["origin"]
    if archive_case == "partial":
        (assessments / "reviewer-two.json").unlink()
    elif archive_case == "original_changed":
        with saved_claim.open("r+b") as stream:
            stream.seek(manifest["mapping"][0]["unmodified_segments"][0]["original_start"])
            stream.write(b"x")
    elif archive_case == "original_missing":
        saved_claim.unlink()

    report_path = tmp_path / "report.json"
    cmd = [sys.executable, p6.__file__, "pilot", *map(str, inputs[:3]), str(report_path)]
    if archive_case != "unprovided":
        cmd += ["--review-manifest", str(inputs[3]), "--assessment-root", str(assessments),
                "--evidence-root", str(evidence), "--original-root", str(original)]
    process = subprocess.run(cmd, capture_output=True, check=False)
    assert process.returncode == 0, process.stderr
    report = json.loads(report_path.read_text())
    first = report["runs"][0]
    assert len(report["runs"]) == len(assignment["runs"])
    assert first["reviews"] == results["reviews"]
    assert report["runs"][-1]["Y_reason"] == "not_run"
    if archive_case == "checked":
        assert first["Y"] == 1 and first["Y_reason"] == "jointly_supported"
        assert report["review_audit"]["runs"][0]["both_archives_checked"]
    else:
        assert first["Y"] == 0 and first["Y_reason"] == "review_archive_unverified"
        assert first["missing_for_sensitivity"]
        assert report["planning_scope"] == "upper_bound_only"
        if archive_case == "unprovided":
            assert report["review_basis"] == "unverified_summary"
        else:
            assert report["review_basis"] == "original_byte_audit"
            audits = report["review_audit"]["runs"][0]["assessments"]
            expected = "missing_assessment" if archive_case == "partial" else "unverified_citation"
            assert audits[1]["status"] == expected


def test_pilot_api_requires_matching_originals_for_current_judgments(review_archives):
    study, assignment, results, manifest, assessment, evidence, original = review_archives
    unverified = p6.pilot(study, assignment, results)
    assert unverified["runs"][0]["Y_reason"] == "review_archive_unverified"
    assert unverified["planning_scope"] == "upper_bound_only"
    archive = {"manifest": manifest, "assessment_root": assessment, "evidence_root": evidence,
               "original_root": original}
    assert p6.pilot(study, assignment, results, archive=archive)["runs"][0]["Y"] == 1

    for row in results["reviews"]:
        row["reason"] = "different assessment summary with the same references"
    with pytest.raises(ValueError, match="assessment differs from the analysis review row"):
        p6.pilot(study, assignment, results, archive=archive)


def enable_semantic_reconciliation(review_archives):
    study, _, results, manifest, assessment, evidence, original = review_archives
    study["require_semantic_reconciliation"] = True
    archive = {"manifest": manifest, "assessment_root": assessment, "evidence_root": evidence,
               "original_root": original}
    record = {
        "run_ref": results["reviews"][0]["run_ref"],
        "assessment_refs": [review["assessment_ref"] for review in reversed(results["reviews"])],
        "claim_ref": results["reviews"][0]["claim_ref"],
        "judgment": "same",
        "reason": "The two reviewers identify the same scoped conclusion and actual proposed action.",
    }
    return study, p6.assign(study), results, archive, record


@pytest.mark.parametrize(("finding", "score", "reason"), [
    (None, 0, "missing_semantic_reconciliation"),
    ("different", 0, "semantic_reconciliation_different"),
    ("unresolved", 0, "semantic_reconciliation_unresolved"),
    ("same", 1, "jointly_supported"),
])
def test_prospective_semantic_reconciliation_is_used_by_all_reports(review_archives, finding, score, reason):
    study, assignment, results, archive, record = enable_semantic_reconciliation(review_archives)
    if finding == "different":
        review = results["reviews"][1]
        review["reason"] = "The same passage expresses a distinct later source-scope conclusion."
        path = archive["assessment_root"] / review["assessment_ref"]
        raw = json.loads(path.read_text())
        save(path, {**raw, "reason": review["reason"]})
        assert results["reviews"][0]["claim_ref"] == review["claim_ref"]
    if finding is not None:
        record["judgment"] = finding
        results["semantic_reconciliations"] = [record]
    assert assignment["require_semantic_reconciliation"] is True
    audit = p6.audit_reviews(study, assignment, results, **archive)
    assert audit["runs"][0]["both_archives_checked"]
    pilot = p6.pilot(study, assignment, results, archive=archive)
    formal = dict(study, phase="formal", repetitions=6)
    analysis = p6.analyze(formal, p6.assign(formal), results, archive=archive)
    for report in (audit, pilot, analysis):
        first = report["runs"][0]
        assert first["Y"] == score
        assert first["Y_reason"] == reason
        assert first["missing_for_sensitivity"] == (score == 0)
        assert first["semantic_reconciliation"] == (record if finding is not None else None)
        assert first["reviews"] == results["reviews"]


@pytest.mark.parametrize(("change", "error"), [
    ("duplicate", "duplicate semantic reconciliation"),
    ("unknown_run", "unknown or duplicate semantic reconciliation"),
    ("not_run", "started run with usable evidence"),
    ("other_claim", "claim ref differs from the common claim"),
    ("other_reviews", "assessment refs differ from the initial reviews"),
])
def test_semantic_reconciliation_requires_matching_bound_records(review_archives, change, error):
    study, assignment, results, archive, record = enable_semantic_reconciliation(review_archives)
    results["semantic_reconciliations"] = [record]
    if change == "duplicate":
        results["semantic_reconciliations"].append(dict(record))
    elif change == "unknown_run":
        record["run_ref"] = "not part of this study"
    elif change == "not_run":
        record["run_ref"] = results["dispositions"][-1]["run_ref"]
    elif change == "other_claim":
        record["claim_ref"] += "0"
    else:
        record["assessment_refs"][0] = "different-initial.json"
    with pytest.raises(ValueError, match=error):
        p6.audit_reviews(study, assignment, results, **archive)


def test_semantic_agreement_cannot_replace_original_byte_verification(review_archives):
    study, assignment, results, archive, record = enable_semantic_reconciliation(review_archives)
    results["semantic_reconciliations"] = [record]
    (archive["assessment_root"] / record["assessment_refs"][0]).unlink()
    report = p6.pilot(study, assignment, results, archive=archive)
    first = report["runs"][0]
    assert first["Y"] == 0 and first["Y_reason"] == "review_archive_unverified"
    assert first["missing_for_sensitivity"]
    assert first["reviews"] == results["reviews"]


def test_legacy_study_keeps_byte_match_decision_without_semantic_record(review_archives):
    study, assignment, results, manifest, assessment, evidence, original = review_archives
    archive = {"manifest": manifest, "assessment_root": assessment, "evidence_root": evidence,
               "original_root": original}
    assert "require_semantic_reconciliation" not in assignment
    report = p6.pilot(study, assignment, results, archive=archive)
    first = report["runs"][0]
    assert first["Y"] == 1 and first["Y_reason"] == "jointly_supported"
    assert "semantic_reconciliation" not in first
    assert "Y" not in report["review_audit"]["runs"][0]
