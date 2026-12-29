"""DA01 uses only explicitly identified frozen files. Public solver inputs not needed."""

import os
from pathlib import Path

import pytest

from p6_decision_assessment.pilot import read, reconcile


def test_sealed_pilot():
    root = os.environ.get("SCION_DECISION_PILOT")
    work = os.environ.get("SCION_DECISION_REVIEW")
    if not (root and work):
        pytest.skip(
            "Set SCION_DECISION_PILOT and SCION_DECISION_REVIEW for this archived check"
        )
    allocation = read(Path(root), "assignment.json")
    result = reconcile(allocation, Path(work), Path(root))
    assert result["primary"] == {"A": 7, "B": 8, "C": 8}
    assert result["unknown"] == {"A": 1, "B": 0, "C": 0}
    assert result["correct_arm_guesses"] == {"first": 24, "second": 24}
    assert result["joint_primary_in_first_h"] == 22
    assert result["strict"] == {"jointly_not_supported": 24}
    assert result["contrasts"] == {
        "B-A": {"paired_ones": 7, "unknown": 1, "headroom_on_observed_scale": 0.125},
        "C-B": {"paired_ones": 8, "unknown": 0, "headroom_on_observed_scale": 0},
    }
    runs = allocation["runs"]
    for wrong in (runs[1:], runs + [runs[0]], [dict(runs[0], arm="A"), *runs[1:]]):
        with pytest.raises(ValueError):
            reconcile(dict(allocation, runs=wrong), Path(work), Path(root))
