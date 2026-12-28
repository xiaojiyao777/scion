"""Pilot guard rails use the operator's available space, with no directory creation."""

from types import SimpleNamespace

import pytest
from p6_decision_pilot import storage


@pytest.fixture
def volume(monkeypatch):
    space = SimpleNamespace(
        f_bavail=12 * storage.GIB,
        f_frsize=1,
        f_favail=300_000,
        f_flag=0,
    )
    monkeypatch.setattr(storage.os, "statvfs", lambda _: space)
    return space


@pytest.mark.parametrize(
    "phase,public,needed_mib",
    [
        ("preflight", None, 9984),
        ("before", 0, 5120),
        ("before", 512, 5632),
        ("before", 2048, 7168),
        ("running", None, 4608),
        ("after", None, 4608),
        ("review", None, 4608),
        ("reviewing", None, 3072),
    ],
)
def test_boundary(tmp_path, volume, phase, public, needed_mib):
    row = (
        None
        if public is None
        else {"budget": {"public_storage_bytes": public * storage.MIB}}
    )
    volume.f_bavail = needed_mib * storage.MIB
    result = storage.check(tmp_path, phase, row)
    assert result["ok"] and result["warning"]
    assert result["required_bytes"] == result["free_bytes"] == volume.f_bavail
    volume.f_bavail -= 1
    low = storage.check(tmp_path, phase, row)
    assert not low["ok"] and low["reason"] == "storage_floor"


def test_warnings_and_inodes(tmp_path, volume):
    volume.f_frsize = 4096
    volume.f_bavail = (storage.START + 256 * storage.MIB) // 4096
    volume.f_favail = 250_000
    assert not storage.check(tmp_path, "preflight")["warning"]
    volume.f_bavail -= 1
    assert storage.check(tmp_path, "preflight")["warning"]
    volume.f_bavail += 1
    volume.f_favail -= 1
    assert storage.check(tmp_path, "preflight")["warning"]
    volume.f_favail = 200_000
    assert storage.check(tmp_path, "preflight")["ok"]
    volume.f_favail -= 1
    result = storage.check(tmp_path, "preflight")
    assert not result["ok"] and result["reason"] == "storage_inode_floor"


@pytest.mark.parametrize("invalid", [None, False, -1, 0.0, "0", storage.GIB])
def test_unknown_budget_fails_closed(tmp_path, invalid):
    result = storage.check(
        tmp_path, "before", {"budget": {"public_storage_bytes": invalid}}
    )
    assert not result["ok"] and result["reason"] == "storage_unavailable"


def test_prepared_root_and_future_slot_paths(tmp_path, volume):
    root = tmp_path / "pilot"
    root.mkdir()
    (root / "tmp").mkdir()
    row = {
        "budget": {"public_storage_bytes": 0},
        "campaign_dir": str(root / "runs/slot-01"),
        "operator_source_retention_root": str(
            root / "operator/source-retention/slot-01"
        ),
    }
    assert storage.check(root, "preflight")["ok"]
    assert storage.check(root, "before", row)["ok"]
    assert list(root.iterdir()) == [root / "tmp"]
    outside = str(tmp_path / "slot-01")
    for key in ("campaign_dir", "operator_source_retention_root"):
        assert not storage.check(root, "before", {**row, key: outside})["ok"]
    (root / "operator/observed-workspaces").mkdir(parents=True)
    (root / "operator/observed-workspaces/slot-01").symlink_to(root)
    assert not storage.check(root, "running", row)["ok"]


def test_missing_or_invalid_outputs(tmp_path, volume, monkeypatch):
    root = tmp_path / "pilot"
    assert not storage.check(root, "preflight")["ok"]
    root.mkdir()
    link = tmp_path / "link"
    link.symlink_to(root)
    assert not storage.check(link, "preflight")["ok"]
    (root / "runs").symlink_to(tmp_path / "future")
    assert not storage.check(root, "preflight")["ok"]
    (tmp_path / "tmp").touch()
    assert not storage.check(tmp_path, "preflight")["ok"]
    monkeypatch.setattr(storage.os, "access", lambda *_: False)
    assert not storage.check(tmp_path, "preflight")["ok"]


def test_readonly_or_unmeasured_volume(tmp_path, volume, monkeypatch):
    volume.f_flag = storage.os.ST_RDONLY
    assert not storage.check(tmp_path, "running")["ok"]

    def unavailable(_):
        raise OSError

    monkeypatch.setattr(storage.os, "statvfs", unavailable)
    result = storage.check(tmp_path, "after")
    assert not result["ok"] and result["reason"] == "storage_unavailable"


def test_split_output_volume(tmp_path, volume, monkeypatch):
    folder = tmp_path / "operator"
    folder.mkdir()
    original = storage.Path.lstat

    def fake_device(path):
        info = original(path)
        if path == folder:
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev + 1)
        return info

    monkeypatch.setattr(storage.Path, "lstat", fake_device)
    assert not storage.check(tmp_path, "preflight")["ok"]
