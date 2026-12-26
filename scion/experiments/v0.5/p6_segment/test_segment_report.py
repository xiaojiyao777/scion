"""Synthetic period checks, without any campaign or review files."""

import pytest
from segment_report import STRATA, describe, report


def sample():
    return [
        {
            "stratum": s,
            "arm": a,
            "block_ref": f"{s}/{i}",
            "task_ref": s,
            "Y": int(s == STRATA[0] and a == "B"),
            "missing_for_sensitivity": a == "C",
        }
        for s in STRATA
        for i in range(2 if s == STRATA[0] else 1)
        for a in "CAB"
    ]


def test_periods_use_four_equal_weights_and_opposite_unknown_extremes():
    result = describe(sample())
    assert result["by_arm"]["B"] == {
        "assigned": 5,
        "supported": 2,
        "unknown": 0,
        "equal_strata_rate": 0.25,
    }
    assert result["contrasts"]["B-A"]["effect"] == 0.25
    assert result["contrasts"]["C-B"]["sensitivity_bounds"] == [-0.25, 0.75]
    assert result["contrasts"]["C-B"]["paired_signs"] == {-1: 2, 0: 3}


def test_refuse_partial_triples_duplicates_mixed_tasks_and_missing_strata():
    rows = sample()
    for bad in [
        rows[:-1],
        rows + rows[:1],
        rows[:-3],
        [rows[0] | {"task_ref": "other"}, *rows[1:]],
    ]:
        with pytest.raises(ValueError):
            describe(bad)


def test_original_interruption_and_unrun_suffix_required():
    with pytest.raises(ValueError, match="interruption"):
        report({"runs": []}, {"dispositions": []}, {"dispositions": []}, {"runs": []})


def fixture():
    planned, audit, runs, ledger = [], [], [], []
    for i in range(100):
        for arm in "BAC":
            slot = {
                "run_ref": f"{i}/{arm}",
                "arm": arm,
                "stratum": STRATA[i % 4],
                "task_ref": str(i % 12),
                "block_ref": str(i),
            }
            planned.append(slot)
            entry = {"run_ref": slot["run_ref"], "disposition": "no_candidate"}
            ledger.append(entry)
            scored = {
                "Y": int(arm == "B"),
                "Y_reason": "example",
                "missing_for_sensitivity": False,
            }
            runs.append(dict(**slot, actual=entry, **scored))
            audit.append(
                dict(run_ref=slot["run_ref"], both_archives_checked=True, **scored)
            )
    suffix = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in ledger[165:]]
    review = {
        "method": "original_byte_audit_and_semantic_reconciliation",
        "runs": audit,
    }
    estimates = {
        key: {"effect": e, "sensitivity_bounds": [e, e], "classification": "incomplete"}
        for key, e in [("B-A", 1), ("C-B", -1)]
    }
    return (
        {"runs": planned},
        {"dispositions": ledger[:165] + suffix, "study_issues": ["operator_interrupt"]},
        {"dispositions": ledger[165:], "study_issues": []},
        {
            "runs": runs,
            "review_audit": review,
            "contrasts": estimates,
            "study_issues": ["operator_interrupt"],
        },
    )


def test_segmented_report_replays_two_originals():
    results = report(*fixture())
    assert [results[k]["blocks"] for k in ("first", "second", "all_assigned")] == [
        55,
        45,
        100,
    ]
    assert results["second"]["by_arm"]["B"]["supported"] == 45
    assert results["study_issues"] == ["operator_interrupt"]


@pytest.mark.parametrize(
    "change",
    [
        lambda first, second, analysis: first["dispositions"][165].update(
            trace_refs=["unexpected"]
        ),
        lambda first, second, analysis: second["dispositions"].reverse(),
        lambda first, second, analysis: analysis["study_issues"].clear(),
        lambda first, second, analysis: analysis["runs"][167].update(Y=1),
        lambda first, second, analysis: analysis["review_audit"]["runs"][3].update(
            both_archives_checked=False
        ),
        lambda first, second, analysis: analysis["contrasts"]["B-A"].update(
            classification="insufficient"
        ),
    ],
)
def test_reject_changed_inputs_and_unchecked_claims(change):
    assignment, first, second, analysis = fixture()
    change(first, second, analysis)
    with pytest.raises(ValueError):
        report(assignment, first, second, analysis)


@pytest.mark.parametrize(
    "reason", ["review_archive_unverified", "missing_semantic_reconciliation"]
)
def test_keep_unconfirmed_slot_as_unknown(reason):
    assignment, first, second, analysis = fixture()
    # First triple is BAC. Leave C at zero but retain its possible upside.
    row = analysis["runs"][2]
    check = analysis["review_audit"]["runs"][2]
    for item in (row, check):
        item.update(Y_reason=reason, missing_for_sensitivity=True)
    check["both_archives_checked"] = reason != "review_archive_unverified"
    analysis["contrasts"]["C-B"]["sensitivity_bounds"][1] = -0.99
    result = report(assignment, first, second, analysis)
    assert result["first"]["by_arm"]["C"]["unknown"] == 1
    assert result["all_assigned"]["contrasts"]["C-B"]["sensitivity_bounds"] == [
        -1,
        -0.99,
    ]
