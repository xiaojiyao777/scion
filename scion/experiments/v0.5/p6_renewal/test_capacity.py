"""Synthetic checks only. No historical campaign required."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "p6_capacity", Path(__file__).with_name("capacity.py")
)
capacity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capacity)
G = capacity.GIB


def triplet(block=1, tier="open"):
    budget = 2 * G if tier == "open" else G // 2
    return [
        {
            "arm": a,
            "run_ref": f"{block}/{a}",
            "block_ref": block,
            "stratum": f"warehouse/{tier}",
            "budget": {"public_storage_bytes": 0 if a == "A" else budget},
        }
        for a in "ABC"
    ]


def simulated(rows, **sizes):
    item = {"raw": G, "blind": 0}
    item.update(sizes)
    return {capacity.cell(r): [dict(item)] for r in rows}


def test_original_group_and_active_guard():
    assert capacity.allowance(triplet()) == 7 * G
    assert capacity.allowance(triplet(tier="diagnostic")) == 4 * G
    assert capacity.floor(9 * G) == capacity.floor(10 * G) == 18 * G
    assert capacity.floor(10 * G + 1) == 18 * G + 1
    slots = triplet() + triplet(2)
    out = capacity.forecast(slots, simulated(slots, blind=4 * G), set(), max, {})
    assert out["peak_slot"] == 6
    assert out["admission"] == (5 + 18 + 10 + 3) * G
    assert out["native_packet_closeout"] == (6 + 18 + 14) * G


def test_cold_after_group_only_and_p7_stays_warm():
    slots = triplet() + triplet(2) + triplet(3)
    samples = simulated(slots, copies=G)
    keep = {r["run_ref"] for r in slots[3:6]}
    out = capacity.forecast(slots, samples, keep, max, {"copies": 25})
    assert out["admission"] == 18 * G + 7 * G + 3 * G + 3 * G // 4
    # The P7 group and the last group both stay warm at closeout.
    assert out["settled"] == 6 * G + 3 * G // 4
    assert out["verification"] == 18 * G + 6 * G + 3 * G // 4
    assert out["full_restore"] == out["packet_restore"] == 0
    assert out["one_group_scratch"] == 3 * G


def test_native_packet_needs_public_originals_only():
    slots = triplet() + triplet(2)
    samples = simulated(slots, copies=G // 4, trees=G // 4, retained_sources=G // 4)
    out = capacity.forecast(
        slots, samples, set(), max, {"copies": 25, "trees": 25, "retained_sources": 25}
    )
    assert out["full_restore"] == 3 * G // 2
    assert out["packet_restore"] == 3 * G // 4
    assert (
        out["native_packet_closeout"] == 18 * G + out["settled"] + out["packet_restore"]
    )


def test_peak_recomputed_after_archiving_each_observed_slot():
    slots = triplet() + triplet(2)
    samples = simulated(slots, copies=0)
    for pool in samples.values():
        pool.append({"raw": 2 * G, "blind": 0, "copies": 2 * G})
    out = capacity.forecast(slots, samples, set(), max, {"copies": 25})
    assert out["raw"] == 12 * G
    # The warmest observation has the smaller cold footprint.
    assert out["settled"] == 3 * G + 6 * G


def test_unknown_usage_is_not_zero():
    slots = triplet()
    costs = {
        "physical_calls": 1,
        "outer_wall_seconds": 0.5,
        "input_tokens": 15,
        "output_tokens": 1,
    }
    samples = simulated(slots, costs=costs)
    samples[capacity.cell(slots[1])][0]["costs"] = dict(costs, input_tokens=None)
    out = capacity.demand(samples, slots, max)
    assert out["physical_calls"]["estimate_among_known"] == 3
    assert out["input_tokens"] == {
        "known_rows": 2,
        "observed_sum": 30,
        "estimate_among_known": None,
    }


def test_missing_reservations_or_triplet_rejected():
    rows = [r for i in range(100) for r in triplet(i)]
    with pytest.raises(ValueError, match="missing P7"):
        capacity.check_plan(rows, set())
    rows[1]["arm"] = "A"
    with pytest.raises(ValueError, match="invalid triplet"):
        capacity.check_plan(rows, {r["run_ref"] for r in rows[3:9]})


def test_calibration_counts_all_twelve_cells_and_charges_metadata():
    rows = [
        {"arm": a, "stratum": f"{p}/{t}", "sequence": i + 1}
        for i, (p, t, a) in enumerate(
            (p, t, a)
            for p in ("cvrp", "warehouse")
            for t in ("open", "diagnostic")
            for a in "ABC"
        )
    ]
    sample = [
        {
            "sequence": r["sequence"],
            "cell": " ".join(capacity.cell(r)),
            "charged_bytes": 9,
            "historical_allocation": 100,
            "measured_allocation": 100,
            "restore": 240,
        }
        for r in rows
    ]
    assert capacity.calibration(sample, rows)["total_ratio"] == 0.09
    sample[2]["measured_allocation"] = 101
    with pytest.raises(ValueError, match="invalid sampling frame"):
        capacity.calibration(sample, rows)
    with pytest.raises(ValueError, match="one archived example"):
        capacity.calibration(sample[:-1], rows)
