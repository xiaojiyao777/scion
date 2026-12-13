"""The offline matrix tests never invoke a solver or provider."""

import cv_focus as cv
import pytest


def sample():
    return [
        {
            "plan": row,
            "result": {
                "rounds": row["seed"] + (11 if row["arm"] == "B" else 0),
                "distance": 599 if row["arm"] == "A" else 597,
            },
        }
        for row in cv.rows()
    ]


def test_only_consistent_gains_trigger_transfer():
    data = sample()
    extra = cv.next_step(data)
    assert extra["choice"] == "transfer" and len(extra["plan"]) == 8
    assert {r["seed"] for r in extra["plan"]} == {31, 41}
    assert all(r["seconds"] == 0.25 and r["cap"] is None for r in extra["plan"])
    data[2]["result"]["rounds"] = data[3]["result"]["rounds"]
    assert cv.next_step(data)["choice"] == "matched"


@pytest.mark.parametrize("distance", [599, 600])
def test_trigger_measured_horizons(distance):
    data = sample()
    data[2]["result"]["distance"] = distance
    extra = cv.next_step(data)
    assert extra["choice"] == "matched" and len(extra["plan"]) == 16
    for seed in (17, 23):
        assert {r["cap"] for r in extra["plan"] if r["seed"] == seed} == {seed - 1, seed + 10}
    assert all(r["seconds"] == 1.0 for r in extra["plan"])
    assert extra["comparisons"][1]["gain"] == 599 - distance


def test_unpaired_is_not_a_negative():
    data = sample()
    del data[1]["result"]
    assert cv.next_step(data)["choice"] == "incomplete"
    with pytest.raises(ValueError, match="allocation"):
        cv.next_step(data[:-1])


def test_undifferentiated_horizons():
    data = sample()
    for r in data:
        r["result"]["rounds"] = 30
    assert cv.next_step(data)["choice"] == "no_contrast"


def test_controlled_changes():
    original = cv.programs("A", None)
    for arm in "AB":
        for cap in (None, 45):
            changed = cv.programs(arm, cap)
            assert changed.keys() == original.keys()
            expected = {cv.CONFIG} if arm == "B" else set()
            if cap:
                expected.add(cv.ref.SCHEDULER)
            assert {k for k in changed if changed[k] != original[k]} == expected
    with pytest.raises(ValueError):
        cv.programs("B", 9)


def test_prefix_divergence():
    a = [{"elapsed_ms_before": 1, "q": 5}, {"q": 1, "accepted": False}]
    b = [{"elapsed_ms_before": 2, "q": 5}, {"q": 1, "accepted": True}]
    assert cv.divergence(a, b) == 2
    assert cv.divergence(a, b[:1]) is None


def diagnostic():
    return {
        "solver_algorithm_alns_iteration_trace": [
            {"iteration": i, "best_improved": False} for i in range(1, 11)
        ],
        "solver_algorithm_context_records": {"vns_embedded": 10, "alns_iterations": 10},
        "solver_algorithm_search_iterations": 10,
        "solver_algorithm_objective_probes": [
            {"name": "vns_embedded_after", "metadata": {"iteration": i}} for i in range(1, 11)
        ],
        "solver_algorithm_stop_reason": "completed",
        "solver_algorithm_runtime_budget_hit": False,
        "solver_algorithm_best_update_trace": [],
        "solver_algorithm_solution_progress": {"initial_total_distance": 600},
        "solver_algorithm_phase_runtime_ms": {"vns_embedded": 12},
        "solver_algorithm_elapsed_ms": 25,
    }


def test_common_rounds_require_full_work():
    d = diagnostic()
    assert cv.summarize(d, 600, 10)["distance"] == 600
    with pytest.raises(ValueError, match="cap not reached"):
        cv.summarize(d, 600, 11)
    with pytest.raises(ValueError, match="final update"):
        cv.summarize(d, 599, 10)
    d["solver_algorithm_runtime_budget_hit"] = True
    with pytest.raises(ValueError, match="cap not reached"):
        cv.summarize(d, 600, 10)
    d["solver_algorithm_objective_probes"].pop()
    with pytest.raises(ValueError, match="VNS prefix"):
        cv.summarize(d, 600, None)


def test_missing_source_stops_assignments(monkeypatch, tmp_path):
    monkeypatch.setattr(cv, "OUT", tmp_path)

    def missing(*args):
        raise ValueError("missing")

    monkeypatch.setattr(cv, "programs", missing)
    data = cv.execute(None, cv.rows(), {})
    assert "missing" in data[0]["failed"]
    assert all(r["not_run"] == data[0]["failed"] for r in data[1:])
    assert cv.choose(data)["plan"] == []


def test_prefix_checked_by_arm_and_seed(tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "OUT", tmp_path)
    records = sample()[:4]
    for i, row in enumerate(records):
        row["ref"] = f"obs-{i}/record.json"
        folder = tmp_path / "records" / f"obs-{i}"
        folder.mkdir(parents=True)
        trace = [{"q": 1}] * 10 + [{"q": 1 if row["plan"]["arm"] == "A" else 2}, {"q": i}]
        cv.save(
            folder / "subject.result",
            {"diagnostics": {"solver_algorithm_alns_iteration_trace": trace}},
        )
    assert cv.paths(records)["17"]["first_difference"] == 11
    records[1]["plan"]["arm"] = "A"
    with pytest.raises(ValueError, match="inconsistent"):
        cv.paths(records)


def test_early_divergence_blocks_follow_up(tmp_path, monkeypatch):
    monkeypatch.setattr(cv, "OUT", tmp_path)
    records = sample()
    for i, row in enumerate(records):
        row["ref"] = f"obs-{i}/record.json"
        folder = tmp_path / "records" / f"obs-{i}"
        folder.mkdir(parents=True)
        trace = [{"q": 1 if row["plan"]["arm"] == "A" else 2}] * 15
        cv.save(
            folder / "subject.result",
            {"diagnostics": {"solver_algorithm_alns_iteration_trace": trace}},
        )
    decision = cv.choose(records)
    assert decision["choice"] == "inconclusive" and decision["plan"] == []
