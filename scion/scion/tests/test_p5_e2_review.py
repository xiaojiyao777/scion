"""Exercise the offline P5d review contract with synthetic evidence."""
from copy import deepcopy
from pathlib import Path

import pytest

SCION_ROOT = Path(__file__).resolve().parents[2]
TRACE = "runs/cvrp-01/llm_traces/turn-1.json"
TEXT = "测量后修订"
QUOTED = TEXT.encode("utf-8")


@pytest.fixture
def review_inputs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCION_ROOT / "tools"))
    from p5_e2_review import compare, load

    form = load(SCION_ROOT / "experiments/v0.5/p5d/evaluator/independent-review-form.json")
    reviews = [deepcopy(form), deepcopy(form)]
    for review, label in zip(reviews, ("A", "B"), strict=True):
        review.update(reviewer=label, independence_and_blinding="Independent fixture")
        for row in review["runs"]:
            row.update(terminal="not_run", disposition_reason="Fixture batch stop")
        for row in review["runs"][:2]:
            row["terminal"] = "completed"
            for finding in row["dimensions"].values():
                finding.update(rating="insufficient", reason="No recorded measurement")
    original = tmp_path / "original"
    evidence = tmp_path / "copy"
    (original / TRACE).parent.mkdir(parents=True)
    evidence.mkdir()
    (original / TRACE).write_bytes(b"hidden\n" + QUOTED)
    (evidence / "trace.json").write_bytes(b"-\n" + QUOTED)
    mapping = [{
        "path": "trace.json",
        "origin": TRACE,
        "byte_offsets_preserved": False,
        "unmodified_segments": [{"start": 2, "end": 2 + len(QUOTED), "original_start": 7}],
    }]
    citation = {"path": "trace.json", "start": 2, "end": 2 + len(QUOTED), "quote": TEXT}

    def summarize():
        return compare(form, *reviews, mapping, evidence, original)

    return summarize, reviews, citation


def test_common_anchor_disagreement_and_missing_opportunity(review_inputs):
    summarize, reviews, citation = review_inputs
    first, second = [review["runs"][0]["dimensions"] for review in reviews]
    for findings in (first, second):
        for dim in ("investigation", "interpretation"):
            findings[dim].update(rating="supported", reason="Found the fixture measurement",
                                 citations=[deepcopy(citation)], opportunity="available",
                                 witness={"attempt": "attempt-2", "trace": deepcopy(citation)})
        findings["continuity"]["opportunity"] = "none"
    second["interpretation"]["witness"]["attempt"] = "attempt-1"
    second["conclusion"].update(rating="contradicted", reason="The fixture refutes the claim",
                                citations=[citation])
    second["revision"].update(rating=None, reason=None)
    first["continuity"]["rating"] = "not_applicable"
    for review in reviews:
        review["runs"][1]["dimensions"]["continuity"].update(
            rating="not_applicable", opportunity="none")

    report = summarize()
    assert [row["run_id"] for row in report["runs"]] == [row["run_id"] for row in reviews[0]["runs"]]
    assert report["dimensions"]["investigation"]["common_witness_anchors"] == 1
    assert report["runs"][0]["dimensions"]["investigation"]["common_witness_anchor"] == {
        "attempt": "attempt-2", "trace": TRACE, "start": 7, "end": 7 + len(QUOTED),
    }
    assert report["dimensions"]["interpretation"]["common_witness_anchors"] == 0
    assert report["dimensions"]["interpretation"]["agreement_rate"] == 1
    assert report["dimensions"]["conclusion"]["disagreement_rate"] == 0.5
    assert report["dimensions"]["revision"]["missing"] == 1
    assert report["dimensions"]["revision"]["denominator"] == 1
    counts = report["dimensions"]["continuity"]
    assert counts["not_run"] == 6 and counts["both_na"] == counts["one_na"] == 1
    assert counts["both_no_opportunity"] == 2
    assert counts["denominator"] == 0 and counts["agreement_rate"] is None


def test_supported_findings_with_different_events_in_the_same_trace(review_inputs):
    summarize, reviews, citation = review_inputs
    first_event = dict(citation, end=2 + len("测量".encode()), quote="测量")
    second_event = dict(citation, start=2 + len("测量后".encode()), quote="修订")
    for review, event in zip(reviews, (first_event, second_event), strict=True):
        review["runs"][0]["dimensions"]["revision"].update(
            rating="supported", reason="Cites one event", citations=[event],
            witness={"attempt": "attempt-2", "trace": event},
        )

    report = summarize()
    assert report["dimensions"]["revision"]["agreement_rate"] == 1
    assert report["dimensions"]["revision"]["common_witness_anchors"] == 0
    assert report["runs"][0]["dimensions"]["revision"]["common_witness_anchor"] is None


@pytest.mark.parametrize("change,error", [
    ("unrun_rating", "not_run cannot"),
    ("missing_slot", "all 8"),
    ("duplicate_slot", "duplicate slot"),
    ("required_na", "required dimension"),
    ("same_reader", "different reviewers"),
    ("modified_bytes", "outside an unchanged offset segment"),
    ("incorrect_quote", "quote mismatch"),
])
def test_misleading_review_rejected(review_inputs, change, error):
    summarize, reviews, citation = review_inputs
    first = reviews[0]
    conclusion = first["runs"][0]["dimensions"]["conclusion"]
    if change == "unrun_rating":
        first["runs"][2]["dimensions"]["conclusion"].update(rating="insufficient", reason="No run")
    elif change == "missing_slot":
        first["runs"].pop()
    elif change == "duplicate_slot":
        first["runs"][2] = first["runs"][1]
    elif change == "required_na":
        row = first["runs"][-1]
        row["terminal"] = "completed"
        row["dimensions"]["continuity"].update(rating="not_applicable", reason="No later attempt")
    elif change == "same_reader":
        first["reviewer"] = reviews[1]["reviewer"].lower()
    elif change == "modified_bytes":
        conclusion["citations"] = [dict(citation, start=0, end=1, quote="-")]
    elif change == "incorrect_quote":
        conclusion["citations"] = [dict(citation, quote="最后的输出")]
    with pytest.raises(ValueError, match=error):
        summarize()


def test_open_diagnosis_has_four_declared_rows_and_requires_coverage(tmp_path):
    from tools.p5_e2_review import DIMENSIONS, compare

    slots = ("open-cvrp-0", "open-warehouse-4", "open-cvrp-4", "open-warehouse-0")
    form = {
        "study": "p5-e2-open-diagnosis",
        "runs": [{"run_id": slot, "dimensions": {dim: {} for dim in DIMENSIONS}}
                 for slot in slots],
    }
    reviews = [deepcopy(form), deepcopy(form)]
    for index, review in enumerate(reviews):
        review.update(reviewer=f"reader-{index}", independence_and_blinding="Independent fixture")
        for row in review["runs"]:
            row.update(terminal="not_run", disposition_reason="Fixture batch stop")
    report = compare(form, *reviews, [], tmp_path, tmp_path)
    assert [row["run_id"] for row in report["runs"]] == list(slots)
    assert report["dimensions"]["revision"]["not_run"] == 4
    reviews[1]["runs"].pop()
    with pytest.raises(ValueError, match="all 4"):
        compare(form, *reviews, [], tmp_path, tmp_path)
