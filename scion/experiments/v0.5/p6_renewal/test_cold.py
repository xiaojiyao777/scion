"""Only synthetic allocations under pytest temporary directories."""

import json
import os
import subprocess
import sys
from pathlib import Path

import cold
import pytest


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def build(root, row):
    n = row["sequence"]
    log = root / cold.LOG
    campaign = Path(row["campaign_dir"])
    copies = Path(row["operator_source_retention_root"])
    result = {"status": "completed", "stop_reason": "requested_rounds_completed"}
    for f in ("campaign_summary.json", "status.json"):
        write(campaign / f, {"campaign_id": campaign.name, "run_result": result})
    for name in (
        "llm_traces/1.json",
        "metrics/1.json",
        "public_research/session-00001-index.json",
        "public_research/continuity/index.json",
        "workspaces/keep.py",
        "archive/evidence",
    ):
        write(campaign / name, "keep")
    capture = []
    for role in ("initial_champion", "terminal_champion"):
        capture.append({"role": role, "retained_ref": str(copies / role)})
    write(copies / "capture.json", {"copied": capture, "missing": []})
    dirs = [copies / r["role"] for r in capture] + [campaign / "champions/champion_v1"]
    if n % 2:
        dirs.append(campaign / "candidate_workspaces/candidate-1234")
    if row["arm"] != "A":
        retained = campaign / "public_research/retained_sources/retained-000001"
        write(retained / "source.json", {"original_path": str(dirs[-1])})
        write(retained / "projection/demo.py", "visible")
        dirs.append(retained / "tree")
    for folder in dirs:
        (folder / "empty").mkdir(parents=True)
        f = folder / "模块 1.py"
        f.write_bytes(b"\x00\xff" + bytes([n]) + b"\x01" * 2048)
        f.chmod(0o550)
        os.utime(f, ns=(1630000000000000007, 1630000000000000007))
        if "champions" in folder.parts:
            (folder / "empty").chmod(0o500)
            folder.chmod(0o555)
    d = {
        "run_ref": row["run_ref"],
        "disposition": "no_candidate",
        "terminal_reason": result["stop_reason"],
        "terminal_ref": str(campaign / "campaign_summary.json"),
    }
    write(
        log / f"{n:02d}.json",
        {
            "disposition": d,
            "evidence": {
                "terminal_projection_matches": True,
                "native_stop_reason": result["stop_reason"],
                "updated_available_floor_bytes": cold.FLOOR,
            },
            "ended_utc": "2026-12-15",
            "exit_status": 0,
        },
    )
    write(
        log / f"{n:02d}.source.json",
        {"retention_status": "recorded", "source_capture_ref": str(copies / "capture.json")},
    )
    return d


@pytest.fixture
def allocation(tmp_path, monkeypatch):
    root = tmp_path / "renewal"
    monkeypatch.setattr(cold, "ROOT", root)
    monkeypatch.setattr(cold, "FLOOR", 0)
    monkeypatch.setattr(cold, "INODES", 0)
    rows, held = [], []
    for i in range(1, 301):
        block = (i - 1) // 3 + 1
        arm = "BCA"[(i - 1) % 3]
        slot = f"{i:03d}-block-{block:04d}-{arm}"
        ref = f"{cold.STUDY}/block-{block:04d}"
        tier = {2: "cvrp/open", 3: "warehouse/open"}.get(block, "cvrp/diagnostic")
        rows.append(
            {
                "sequence": i,
                "block_ref": ref,
                "arm": arm,
                "stratum": tier,
                "run_ref": f"{ref}/{arm}",
                "campaign_dir": str(root / "campaigns" / slot),
                "operator_source_retention_root": str(root / "private/source-retention" / slot),
            }
        )
        if 4 <= i <= 9:
            held.append({"campaign_ref": rows[-1]["run_ref"]})
    write(root / "run-plan.json", {"study": cold.STUDY, "sequential_runs": rows})
    write(root / "p7-preallocation.json", {"reservations": held})
    progress = [build(root, row) for row in rows[:6]]
    write(
        root / cold.LOG / "dispositions-progress.json",
        {"dispositions": progress, "study_issues": []},
    )
    return root, rows


def compact(root, rows, **kwargs):
    return cold.compact_group(root, rows[:3], floor_bytes=0, floor_inodes=0, **kwargs)


def snapshot(root):
    return {
        str(p.relative_to(root)): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
        for folder in (root / "campaigns", root / "private/source-retention")
        for p in folder.rglob("*")
    }


def test_round_trip_review_then_full(allocation):
    root, rows = allocation
    before = snapshot(root)
    reports = compact(root, rows, include_retained=True)
    assert len(reports) == 3
    for i, report in enumerate(reports, 1):
        assert report["sequence"] == i and report["status"] == "archived"
        index = Path(report["manifest"])
        assert index.with_suffix(".tar.zst").stat().st_size == report["archive_bytes"] > 0
        manifest = cold.read(index)
        assert len(manifest["entries"]) == report["inodes"] > 0
        assert report["restore_bytes"] >= report["raw_bytes"] > 0
        assert all(not (root / path).exists() for path in manifest["roots"])
        assert (report["review_restore_bytes"] > 0) == (i != 3)
        review = cold.restore(root, i, review_only=True)
        assert review["restored_roots"] == manifest["review_roots"]
        assert all(
            (root / path).is_dir() == (path in manifest["review_roots"])
            for path in manifest["roots"]
        )
        assert cold.restore(root, i)["status"] == "restored"
        assert cold.restore(root, i)["status"] == "online"
        assert cold.inventory(root, manifest["roots"])[0] == manifest["entries"]
        assert index.with_suffix(".tar.zst").exists()
    assert snapshot(root) == before


def test_default_online_and_reserved(allocation):
    root, rows = allocation
    assert all(item["status"] == "reserved" for item in compact(root, rows[3:]))
    assert not (root / cold.STORE).exists()
    before = snapshot(root)
    reports = compact(root, rows)
    assert all(not cold.read(Path(r["manifest"]))["review_roots"] for r in reports)
    after = snapshot(root)
    for name, record in before.items():
        if any(
            label in name
            for label in (
                "public_research",
                "capture.json",
                "metrics",
                "llm_traces",
                "status.json",
                "campaign_summary",
                "workspaces/keep",
                "archive",
                "block-0002",
            )
        ):
            assert after[name] == record
    assert cold.restore(root, 4)["status"] == "reserved"


def test_review_restore_reconciles_reports_and_preserves_floor(allocation):
    root, rows = allocation
    logs = root / cold.LOG
    records = compact(root, rows, include_retained=True)
    write(logs / "batch-terminal.json", {"started": 6})
    with pytest.raises(ValueError, match="unreconciled"):
        cold.restore_reviews(root)
    write(logs / "01.archives.json", records)
    write(logs / "04.archives.json", compact(root, rows[3:]))
    last = cold.read(logs / "06.json")
    last["evidence"]["updated_available_floor_bytes"] = 10**18
    write(logs / "06.json", last)
    with pytest.raises(ValueError, match="floor"):
        cold.restore_reviews(root)
    last["evidence"]["updated_available_floor_bytes"] = 0
    write(logs / "06.json", last)
    assert [r["status"] for r in cold.restore_reviews(root)] == ["restored", "restored", "online"]
    assert all(r["status"] == "online" for r in cold.restore_reviews(root))
    assert not (Path(rows[0]["campaign_dir"]) / "champions/champion_v1").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "incomplete",
        "foreign",
        "p7",
        "capture",
        "progress",
        "source",
        "running",
        "disagreement",
        "active",
        "symlink",
        "hardlink",
        "inodes",
        "space",
        "wrong_arm",
    ],
)
def test_refusal_before_mutation(allocation, fault):
    root, rows = allocation
    logs = root / cold.LOG
    target = Path(rows[2]["campaign_dir"])
    source = target / "champions/champion_v1"
    source.chmod(0o755)
    kwargs = {}
    if fault == "incomplete":
        rows = rows[:2]
    if fault == "foreign":
        rows[2]["campaign_dir"] = str(root.parent)
    if fault == "p7":
        write(root / "p7-preallocation.json", {"reservations": []})
    if fault == "capture":
        (Path(rows[2]["operator_source_retention_root"]) / "capture.json").unlink()
    if fault == "progress":
        write(logs / "dispositions-progress.json", {"study_issues": ["stop"], "dispositions": []})
    if fault == "source":
        (logs / "03.source.json").unlink()
    if fault == "active":
        write(logs / "active-slot.json", {"run_ref": rows[2]["run_ref"]})
    if fault == "symlink":
        (source / "link").symlink_to(target / "status.json")
    if fault == "hardlink":
        os.link(target / "status.json", source / "link")
    if fault == "inodes":
        kwargs["floor_inodes"] = 10**15
    if fault == "space":
        kwargs["floor_bytes"] = 10**18
    if fault == "wrong_arm":
        rows[0]["arm"] = "C"
    if fault in ("running", "disagreement"):
        current = cold.read(target / "status.json")
        current["run_result"]["status"] = "running"
        write(target / "status.json", current)
        if fault == "running":
            write(target / "campaign_summary.json", current)
    before = snapshot(root)
    with pytest.raises((ValueError, FileNotFoundError)):
        cold.compact_group(root, rows[:3], **kwargs)
    assert snapshot(root) == before


def test_active_process_and_unstarted_next_row(allocation):
    root, rows = allocation
    active = root / cold.LOG / "active-slot.json"
    # Simulate the first announcement before the next group's actual spawn.
    next_row = rows[3]
    Path(next_row["campaign_dir"]).rename(root / "simulated-later")
    write(active, {"run_ref": next_row["run_ref"]})
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(10)", rows[1]["campaign_dir"]]
    )
    try:
        with pytest.raises(ValueError, match="live campaign"):
            compact(root, rows)
    finally:
        child.terminate()
        child.wait()
    assert len(compact(root, rows)) == 3


@pytest.mark.parametrize("fault", ["moved", "extract", "archive", "volume"])
def test_group_rollback(allocation, monkeypatch, fault):
    root, rows = allocation
    before = snapshot(root)
    if fault == "moved":
        rename = Path.rename

        def fail(path, new):
            if path == Path(rows[2]["campaign_dir"]) / "champions/champion_v1":
                raise OSError("injected move error")
            return rename(path, new)

        monkeypatch.setattr(Path, "rename", fail)
    elif fault == "extract":
        monkeypatch.setattr(
            cold, "extract", lambda *args: (_ for _ in ()).throw(OSError("injected extract error"))
        )
    elif fault == "volume":
        monkeypatch.setattr(cold, "ZSTD", "/usr/bin/false")
    else:
        compress = cold.compress

        def incomplete(root, volume, entries):
            compress(root, volume, entries[:-1])

        monkeypatch.setattr(cold, "compress", incomplete)
    with pytest.raises((ValueError, OSError)):
        compact(root, rows, include_retained=True)
    assert snapshot(root) == before


@pytest.mark.parametrize("fault", ["volume", "conflict", "escape", "mode"])
def test_restore_refuses_corruption_and_conflict(allocation, fault):
    root, rows = allocation
    index = Path(compact(root, rows)[0]["manifest"])
    manifest = cold.read(index)
    if fault == "volume":
        index.with_suffix(".tar.zst").write_bytes(b"bad")
    if fault == "conflict":
        write(root / manifest["roots"][-1] / "do-not-remove.json", "conflict")
    if fault == "escape":
        manifest["entries"][1][0] = "../escape"
        write(index, manifest)
    if fault == "mode":
        manifest["entries"][1][1] = 0o777
        write(index, manifest)
    before = snapshot(root)
    with pytest.raises(ValueError):
        cold.restore(root, 1)
    assert snapshot(root) == before
    assert not (root.parent / "escape").exists()
