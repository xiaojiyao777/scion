"""Preflight checks, including missing-side and stale-solution controls."""

from collections import Counter

import balanced as b
import pytest


def test_preallocated_crossover_by_condition_and_version():
    schedule = b.schedule()
    assert schedule == b.schedule()
    assert len(schedule) == 56
    slots, positions, sequences = Counter(), Counter(), []
    for repeat, ref, key, case, first, second in schedule:
        assert {first, second} == set(b.SIDES)
        assert int(ref.split("-")[1]) % 2 == (key == "cv")
        slots[ref, key, case, first] += 1
        positions[repeat, key, case, first] += 1
        sequences.extend((ref, key, case, side) for side in (first, second))
    assert sequences == sequences[::-1]
    assert len(slots) == 56 and set(slots.values()) == {1}
    assert len(positions) == 28 and set(positions.values()) == {2}


def test_slots_not_pooled_or_dropped_when_failed():
    valid = {
        "valid": True,
        "objective": {"total_distance": 10, "fleet_violation": 0},
        "limits": {},
    }
    error = {"valid": False, "reason": "OUTPUT_LIMIT"}
    assert b.outcome("cv", {}) == "incomplete"
    assert b.outcome("cv", {"base": valid}) == "incomplete"
    assert b.outcome("cv", {"base": valid, "candidate": error}) == "incomplete"
    assert b.outcome("cv", {"base": valid, "candidate": valid}) == "tie"
    worse = dict(valid, objective={"total_distance": 8, "fleet_violation": 1})
    assert b.outcome("cv", {"base": valid, "candidate": worse}) == "loss"
    with pytest.raises(ValueError, match="different process limits"):
        b.outcome(
            "cv", {"base": valid, "candidate": dict(valid, limits={"cpu_seconds": 2})}
        )


def test_transfer_is_not_reoptimization():
    original = {"routes": [[1, 2, 3], [4, 12, 20]]}
    renamed = b.remap("cv", "main", "id", original)
    assert renamed == {"routes": [[20, 19, 18], [17, 9, 1]]}
    assert b.remap("cv", "id", "main", renamed) == original
    assert b.remap("cv", "main", "load", original) == original
    assert b.destinations("wh", "extra") == []
    assert b.destinations("wh", "main") == ["pack", "extra"]
    assert b.destinations("wh", "pack") == ["main"]


def test_equivalence_must_survive_even_if_solver_timed_out_elsewhere():
    objective = {"fleet_violation": 0, "total_distance": 770.0, "routes": 4}
    checked = {
        "recomputed_objective": objective,
        "consistency": "pass",
        "feasibility": "pass",
    }
    b.verify_transfer("cv", "id", objective, checked, {"overload": 0})
    invalid = dict(checked, feasibility="fail")
    b.verify_transfer("cv", "load", objective, invalid, {"overload": 3})
    with pytest.raises(ValueError, match="equivalence violated"):
        b.verify_transfer("cv", "id", objective, invalid, {"overload": 3})
    with pytest.raises(ValueError, match="equivalence violated"):
        b.verify_transfer(
            "cv", "id", dict(objective, total_distance=775.0), checked, {"overload": 0}
        )
    with pytest.raises(ValueError, match="unexpected feasibility"):
        b.verify_transfer("cv", "load", objective, checked, {"overload": 3})


def test_old_solutions_can_violate_new_capacity():
    original = {
        "routes": [
            [5, 17, 9, 18, 4, 2],
            [20, 6, 10, 7, 3, 1],
            [11, 12, 14, 8],
            [15, 19, 13, 16],
        ]
    }
    assert b.loads("cv", b.CASES["cv"]["main"], original)["overload"] == 0
    assert b.loads("cv", b.CASES["cv"]["load"], original)["overload"] == 4
    groups = ((1, 3, 4, 12), (2, 9, 10, 11), (5, 6, 7, 8))
    trucks = {
        i: {"vehicle_type": "HQ40", "order_ids": [f"Qigang-{n:02}" for n in group]}
        for i, group in enumerate(groups)
    }
    for case, overload in (("main", 0), ("pack", 0), ("extra", 1)):
        detail = b.loads("wh", b.CASES["wh"][case], {"vehicles": trucks})
        assert detail["overload"] == overload
        assert detail["cost"] == 9900


def test_private_permissions_and_input_conflicts_stop_comparison(tmp_path):
    (tmp_path / "result.json").write_text(
        '{"reason_code":"ISOLATION_UNAVAILABLE","data":"invalid"}'
    )
    with pytest.raises(ValueError, match="shared fault"):
        b.prior.cell(tmp_path, "cv", {}, None, False)
    (tmp_path / "result.json").write_text(
        '{"reason_code":"WALL_LIMIT","data":"invalid"}'
    )
    assert b.prior.cell(tmp_path, "cv", {}, None, False) == {
        "reason": "WALL_LIMIT",
        "valid": False,
    }
