"""Check assignment, permissions and planning extremes without empirical votes."""

from collections import Counter
from pathlib import Path

from p6_decision_offline.matrix import prepare
from scion.tests.test_p6_mechanism_study import constant_outcome, results_for
from tools import p6_mechanism_study as study


def test_matrix():
    plan, ledger, settings = prepare()
    assert study.verify(plan, ledger) == ledger
    assert plan["require_semantic_reconciliation"]
    assert len(plan["tasks"]) == 6
    for task in plan["tasks"]:
        for key in (
            "question_ref",
            "reference_ref",
            "initial_tree_ref",
            "configuration_ref",
            "exposure_record_ref",
        ):
            assert Path(task[key].split("#")[0]).exists()
    assert Counter(block["stratum"] for block in ledger["blocks"]) == dict.fromkeys(
        study.STRATA, 2
    )
    assert len(ledger["runs"]) == 24
    for block in ledger["blocks"]:
        rows = {
            r["arm"]: r for r in ledger["runs"] if r["block_ref"] == block["block_ref"]
        }
        assert set(rows) == {"A", "B", "C"}
        a, b, c = (settings[rows[k]["run_ref"]] for k in "ABC")
        assert not any(a.values())
        assert b == {**c, "research_materials_enabled": False}
        assert {k for k, v in c.items() if v} == {
            "public_observation_enabled",
            "research_materials_enabled",
            "budget",
            "matched_observations",
            "checker_readback",
            "note_readback",
            "handoff_readback",
        }
        for row in rows.values():
            assert row["run_intent"] == "formal_target"
            assert row["budget"]["formal_evaluated_rounds"] == 4
            for k in ("physical_calls", "outer_wall_seconds", "per_solve_seconds"):
                assert row["budget"][k] == rows["A"]["budget"][k]
    for name in (
        "physical_calls",
        "outer_wall_seconds",
        "formal_evaluated_rounds",
        "public_storage_bytes",
        "public_wall_seconds",
        "public_cpu_seconds",
        *study.PUBLIC_RUN_BUDGETS.values(),
    ):
        assert sum(r["budget"][name] for r in ledger["runs"]) == ledger["ceiling"][name]


def test_planning():
    plan, ledger, _ = prepare()
    # The real plan rejects synthetic votes without checked independent originals.
    raw = results_for(ledger, constant_outcome(0, 0, 0))
    strict = study.pilot(plan, ledger, raw, synthetic=True)
    assert all(
        cell["unknown"] == 2
        for group in strict["contrasts"].values()
        for cell in group.values()
    )
    assert strict["repetitions_per_stratum"] == 35
    # Only the arithmetic fixture can use the historical summary-only test API.
    fixture = {
        **plan,
        "study_ref": "arithmetic-only",
        "require_semantic_reconciliation": False,
    }
    rows = study.assign(fixture)
    for b, expected in ((0, 19), (1, 35)):
        votes = results_for(rows, constant_outcome(0, b, 0))
        stats = study.pilot(fixture, rows, votes, synthetic=True)
        assert stats["planning_scope"] == "synthetic_fixture"
        assert stats["repetitions_per_stratum"] == expected
        assert stats["formal_ceiling"]["campaigns"] == 12 * expected
        assert max(stats["planned_halfwidths"].values()) <= 0.20
