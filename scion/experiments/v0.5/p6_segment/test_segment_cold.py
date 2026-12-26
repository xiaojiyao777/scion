"""Exercise real archive and restore on synthetic temporary segment trees."""

import importlib.util
import json
from pathlib import Path

import pytest
import segment_cold as cold


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def segment(tmp_path, monkeypatch):
    root = tmp_path / "segment"
    monkeypatch.setattr(cold, "ROOT", root)
    monkeypatch.setattr(cold._storage, "ROOT", root)
    monkeypatch.setattr(cold._storage, "FLOOR", 0)
    monkeypatch.setattr(cold._storage, "INODES", 0)
    rows = []
    for n in range(1, 136):
        name = f"block-{56 + (n - 1) // 3:04d}"
        ref = f"{cold.STUDY}/{name}"
        arm = "BAC"[(n - 1) % 3]
        slot = f"{165 + n}-{name}-{arm}"
        rows.append(
            {
                "sequence": n,
                "original_sequence": 165 + n,
                "arm": arm,
                "block_ref": ref,
                "run_ref": f"{ref}/{arm}",
                "stratum": "warehouse/open",
                "campaign_dir": str(root / "campaigns" / slot),
                "operator_source_retention_root": str(
                    root / "private/source-retention" / slot
                ),
            }
        )
    write(root / "run-plan.json", {"study": cold.STUDY, "sequential_runs": rows})
    (root / "private").mkdir()
    return root, rows


def settle(root, rows, start):
    log = root / cold.LOG
    result = {"status": "completed", "stop_reason": "requested_rounds_completed"}
    states = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in rows]
    for row in rows[start - 1 : start + 2]:
        n = row["sequence"]
        campaign = Path(row["campaign_dir"])
        retained = Path(row["operator_source_retention_root"])
        for name in ("status.json", "campaign_summary.json"):
            write(campaign / name, {"campaign_id": campaign.name, "run_result": result})
        write(campaign / "champions/champion_v1/main.py", "champion")
        if row["arm"] != "A":
            public = campaign / "public_research/retained_sources/retained-000001"
            write(public / "source.json", {})
            write(public / "projection/main.py", "projection")
            write(public / "tree/main.py", "original")
        copies = []
        for role in ("initial_champion", "terminal_champion"):
            write(retained / role / "main.py", role)
            copies.append({"role": role, "retained_ref": str(retained / role)})
        write(retained / "capture.json", {"copied": copies, "missing": []})
        write(
            log / f"{n:02d}.source.json",
            {
                "retention_status": "recorded",
                "source_capture_ref": str(retained / "capture.json"),
            },
        )
        states[n - 1].update(
            disposition="completed",
            terminal_ref=str(campaign / "campaign_summary.json"),
        )
        write(
            log / f"{n:02d}.json",
            {
                "disposition": states[n - 1],
                "ended_utc": "2026-12-20T03:00:00Z",
                "exit_status": 0,
                "evidence": {
                    "terminal_projection_matches": True,
                    "native_stop_reason": result["stop_reason"],
                    "updated_available_floor_bytes": 0,
                },
            },
        )
    write(
        log / "dispositions-progress.json", {"dispositions": states, "study_issues": []}
    )


def test_separate_engine_and_numbering(segment):
    root, rows = segment
    spec = importlib.util.spec_from_file_location("renewal_test_only", cold.SOURCE)
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    assert original.ROOT != root and original.allocation is not cold.allocation
    assert cold._storage.allocation(root) == (rows, set())
    with pytest.raises(ValueError, match="wrong plan"):
        original.allocation(root)
    with pytest.raises(ValueError, match="wrong study root"):
        cold.restore(root.parent, 1)


@pytest.mark.parametrize("start", [1, 130])
def test_review_and_full_roundtrip(segment, start):
    root, rows = segment
    settle(root, rows, start)
    logs = root / cold.LOG
    active = logs / "active-slot.json"
    write(active, {"run_ref": rows[start + 2]["run_ref"]})
    group = rows[start - 1 : start + 2]
    reports = cold.compact_group(
        root, group, include_retained=True, floor_bytes=0, floor_inodes=0
    )
    active.unlink()
    for report, row in zip(reports, group, strict=True):
        n = row["sequence"]
        index = Path(report["manifest"])
        assert report["sequence"] == n and report["run_ref"] == row["run_ref"]
        assert index.name == f"{n:03d}.json"
        assert index.parent.name == row["block_ref"].split("/")[-1]
        assert all(f"/{n + 165}-block-" in name for name in cold.read(index)["roots"])
    write(logs / "batch-terminal.json", {"started": start + 2})
    with pytest.raises(ValueError, match="unreconciled"):
        cold.restore_reviews(root)
    write(logs / f"{start:02d}.archives.json", reports)
    assert [r["status"] for r in cold.restore_reviews(root)] == [
        "restored",
        "online",
        "restored",
    ]
    for row in group:
        campaign = Path(row["campaign_dir"])
        assert not (campaign / "champions/champion_v1").exists()
        if row["arm"] != "A":
            assert (
                cold.read(
                    campaign
                    / "public_research/retained_sources/retained-000001/tree/main.py"
                )
                == "original"
            )
        assert cold.restore(root, row["sequence"])["status"] == "restored"
        assert cold.read(campaign / "champions/champion_v1/main.py") == "champion"


@pytest.mark.parametrize(
    "fault",
    ["count", "sequence", "original", "block", "arm", "campaign", "retention", "p7"],
)
def test_reject_plan_drift_before_storage(segment, fault):
    root, rows = segment
    if fault == "count":
        rows.pop()
    elif fault == "sequence":
        rows[0]["sequence"] = True
    elif fault == "original":
        rows[-1]["original_sequence"] = 165
    elif fault == "block":
        rows[-1]["block_ref"] = rows[0]["block_ref"]
    elif fault == "arm":
        rows[1] = dict(rows[0], sequence=2, original_sequence=167)
        for field in ("campaign_dir", "operator_source_retention_root"):
            rows[1][field] = rows[1][field].replace("/166-block", "/167-block")
    elif fault == "campaign":
        rows[0]["campaign_dir"] = str(root.parent / "campaigns/166-block-0056-B")
    elif fault == "retention":
        rows[0]["operator_source_retention_root"] = str(
            root / "private/source-retention/001-block-0056-B"
        )
    else:
        write(
            root / "p7-preallocation.json",
            {"reservations": [{"campaign_ref": rows[0]["run_ref"]}]},
        )
    write(root / "run-plan.json", {"study": cold.STUDY, "sequential_runs": rows})
    with pytest.raises(ValueError):
        cold.compact_group(root, rows[:3])
    assert not (root / cold.STORE).exists()


def test_no_final_triplet_or_foreign_reports(segment):
    root, rows = segment
    with pytest.raises(ValueError, match="successor"):
        cold.compact_group(root, rows[-3:])
    for n, status in ((166, "archived"), (133, "archived"), (1, "reserved")):
        path = root / cold.LOG / f"{n:02d}.archives.json"
        write(path, [{"status": status}])
        with pytest.raises(ValueError, match="unexpected segment archive report"):
            cold.restore_reviews(root)
        path.unlink()
