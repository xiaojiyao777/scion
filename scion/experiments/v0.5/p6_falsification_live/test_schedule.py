"""No live requests. Protect study assignment, reader isolation and partial schedules."""

from pathlib import Path

import pytest
from carrier import UNAVAILABLE, allocation, selected, terminal
from limits.fixtures import PROBE
from stop_policy import BUDGET, CEILING, check_argv, no_run, settle
from study import CHECK, orders, plan
from tools.p7_synthetic_cases import case_key


@pytest.fixture
def rows():
    return plan(CHECK / "test")["sequential_runs"]


def test_tasks_and_budgets(rows):
    data = orders(False)
    cases = [value[role][0] for value in data.values() for role in ("prior", "current")]
    assert len(set(map(case_key, cases))) == 4
    assert data["cv"]["prior"][0]["name"] == "岚台"
    assert data["cv"]["current"][0]["name"] == "桂桥"
    assert [r["pair"] for r in rows[:8]] == [
        "cv-plain",
        "wh-guide",
        "cv-guide",
        "wh-plain",
        "cv-guide",
        "wh-plain",
        "cv-plain",
        "wh-guide",
    ]
    assert [r["visible"] for r in rows[8:]] == [
        True,
        False,
        False,
        True,
        False,
        True,
        True,
        False,
    ]
    assert all(r["budget"] == BUDGET for r in rows)
    assert CEILING["outer_wall_seconds"] == 32400 and CEILING["physical_calls"] == 1792
    for row in rows:
        p = allocation(CHECK / "test", row)
        opts = check_argv(row["argv"])
        assert (
            ("--research-materials" in opts) == row["imported"] == (row["sequence"] > 8)
        )
        assert Path(opts["--protocol"]).parent == p.config
        assert (
            Path(row["environment"]["SCION_PROBLEM_DATA_ROOT"])
            == p.config / "formal-data"
        )
        assert row["question"].count("materials/000001.input") == 1
        assert "SCION_API_KEY" not in row["environment"]
        assert ("岚台" in row["question"]) == (
            row["problem"] == "cvrp" and row["role"] == "prior"
        )
    for first, second in zip(rows[8::2], rows[9::2], strict=True):
        assert first["arm"] == second["arm"] == "plain"
        for key in (
            "question",
            "initial_tree_ref",
            "pair",
            "authors",
            "budget",
            "environment",
        ):
            assert first[key] == second[key]
        assert first["visible"] != second["visible"]
        assert first["previous_library"] != second["previous_library"]


def test_first_eligible_only(rows):
    row = rows[8]
    assert (
        selected(row, {"slot-01": {"eligible": True}, "slot-07": {"eligible": True}})
        == "slot-01"
    )
    assert (
        selected(row, {"slot-01": {"eligible": False}, "slot-07": {"eligible": True}})
        == "slot-07"
    )
    assert (
        selected(row, {"slot-01": {"eligible": False}, "slot-07": {"eligible": False}})
        is None
    )
    with pytest.raises(ValueError):
        selected(row, {"slot-01": {"eligible": True}})


@pytest.mark.parametrize(
    "field,value",
    [
        ("visible", False),
        ("arm", "guide"),
        ("authors", ["slot-03"]),
        ("previous_library", "/tmp/arbitrary"),
    ],
)
def test_assignment_drift_rejected(rows, field, value):
    with pytest.raises(ValueError):
        allocation(CHECK / "test", dict(rows[8], **{field: value}))


def full(rows):
    return [
        {
            "run_ref": r["run_ref"],
            "disposition": "research_concluded",
            "evidence_status": "usable",
            "batch_stop": None,
            "costs": dict(dict.fromkeys(settle.LIMITS, 0), physical_calls=3),
            settle.BOUND: 3,
            settle.STAGES: 0,
        }
        for r in rows
    ]


def test_conditional(rows):
    records = full(rows)
    end = terminal(rows, records, PROBE, 60, None)
    assert end["conditional_schedule_complete"] and end["started"] == 16
    for i in (8, 9, 14, 15):
        records[i] = no_run(rows[i], UNAVAILABLE)
    end = terminal(rows, records, PROBE, 60, None)
    assert (
        end["conditional_schedule_complete"]
        and end["started"] == 12
        and end["generation_upper_bound"] == 37
    )
    assert end["status"] == "incomplete" and end["execution_stop"] is None
    for i in range(8, 16):
        records[i] = no_run(rows[i], UNAVAILABLE)
    end = terminal(rows, records, PROBE, 60, None)
    assert end["conditional_schedule_complete"] and end["started"] == 8


@pytest.mark.parametrize(
    "fault",
    [
        "unpaired",
        "invalid_cost",
        "unknown",
        "cutoff",
        "proxy",
        "start",
        "evidence",
        "excess",
        "budget",
        "wrong_type",
    ],
)
def test_missing_is_not_zero(rows, fault):
    records = full(rows)
    for j in (8, 9):
        records[j] = no_run(rows[j], UNAVAILABLE)
    slot = records[10]
    if fault == "invalid_cost":
        slot["costs"]["physical_calls"] = 220
    if fault == "unknown":
        slot["costs"]["public_storage_bytes"] = None
    if fault == "excess":
        slot["costs"]["started_analyses"] = 49
    if fault == "wrong_type":
        slot["costs"]["started_checkers"] = False
    if fault == "unpaired":
        records[11] = no_run(rows[11], UNAVAILABLE)
    if fault == "start":
        records[-1] = no_run(rows[-1], "proxy")
    if fault == "evidence":
        slot["evidence_status"] = "incomplete"
    if fault == "budget":
        slot[settle.BOUND] += 1
    assert not terminal(
        rows,
        records,
        None if fault == "proxy" else PROBE,
        32400 if fault == "cutoff" else 60,
        None,
    )["conditional_schedule_complete"]


def test_early_skip_rejected(rows):
    records = full(rows)
    records[0] = no_run(rows[0], UNAVAILABLE)
    with pytest.raises(ValueError):
        terminal(rows, records, PROBE, 10, None)


def test_second_arm_rechecks_previous_projection(tmp_path, rows, monkeypatch):
    import carrier
    import pair
    from study import save

    batch = carrier.Batch.__new__(carrier.Batch)
    batch.root = tmp_path
    batch.op = tmp_path / "operator"
    batch.chosen = {"cv-plain": "slot-01"}
    batch.facts = {"chosen": batch.chosen}
    save(batch.op / "selection.json", batch.facts)
    batch.first_import = {"cv-plain": rows[8]}
    seen = []

    def check(source, target, *, visible):
        seen.append((source.name, target.name, visible))

    monkeypatch.setattr(pair, "verify", check)
    assert batch.library_intact(rows[9])
    assert seen == [("slot-01", "slot-09", True), ("slot-01", "slot-10", False)]
    (batch.op / "selection.json").write_text("{}")
    with pytest.raises(ValueError):
        batch.library_intact(rows[9])
