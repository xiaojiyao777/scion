"""Prepare/check never presents a partial or edited record as an unused allocation."""

import json

import freeze
import pytest
from evidence import counts


def test_inventory_does_not_sum_peaks_or_discard_zeros():
    slots = [
        {"issues": [], "counts": {"zero": 0, "started": 5, "peak_memory_bytes": i}}
        for i in range(12)
    ]
    report = {"issues": [], "slots": slots, "custody": "unverified", "admission": False}
    assert counts(report) == {"zero": 0, "started": 60, "peak_memory_bytes": 11}
    slots[-1]["issues"].append("unreadable")
    with pytest.raises(ValueError):
        counts(report)


@pytest.mark.parametrize(
    "fault",
    [
        "status",
        "started",
        "confirmed",
        "custody",
        "revision",
        "traces",
        "missing",
        "storage",
        "altered",
        "operator",
        "runs",
    ],
)
def test_fails_closed(tmp_path, monkeypatch, fault):
    root = tmp_path / "sample"
    revision = "0" * 40
    snapshot = root / "private/design/code"
    status = root / "private/preparation.json"
    snapshot.parent.mkdir(parents=True)
    snapshot.write_bytes(b"original")
    data = {
        "runtime": freeze.REV,
        "study_commit": revision,
        "stage": "prepared",
        "dispatches": 0,
        "study": {"slots": 12},
        "rehearsal": {"n": 12},
        "formal_rehearsal": {"n": 2},
        "pilot_started": False,
        "p7_admission": False,
        "custody": "unverified",
    }
    status.write_text(json.dumps(data))
    monkeypatch.setattr(freeze, "ROOT", root)
    monkeypatch.setattr(freeze, "storage_stop", lambda *args: None)
    monkeypatch.setattr(freeze, "designs", lambda: {"code": b"original"})
    monkeypatch.setattr(freeze, "projected", lambda *args: {"slots": 12})
    monkeypatch.setattr(freeze, "rehearsals", lambda: ({"n": 12}, {"n": 2}))
    monkeypatch.setattr(
        freeze.subprocess,
        "check_output",
        lambda args, **kw: (
            b"original" if args == ["git", "show", revision + ":code"] else b"changed"
        ),
    )
    assert freeze.check_preparation(root) == data
    with pytest.raises(ValueError, match="never replace"):
        freeze.freeze()
    if fault in {"runs", "operator"}:
        (root / fault).mkdir()
    elif fault == "missing":
        snapshot.unlink()
    elif fault == "altered":
        snapshot.write_bytes(b"altered")
    elif fault == "storage":
        monkeypatch.setattr(freeze, "storage_stop", lambda *args: "storage_floor")
    else:
        data.update(
            {
                "status": {"dispatches": False},
                "started": {"pilot_started": True},
                "confirmed": {"p7_admission": True},
                "custody": {"custody": "verified"},
                "revision": {"study_commit": "1" * 40},
                "traces": {"formal_rehearsal": {"n": 0}},
            }[fault]
        )
        status.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        freeze.check_preparation(root)
