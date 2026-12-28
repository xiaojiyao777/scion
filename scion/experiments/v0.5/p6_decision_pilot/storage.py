"""Read-only capacity checks for this serial 24-run pilot. No archival operations."""

import os
import stat
from datetime import datetime, timezone
from pathlib import Path

MIB = 1 << 20
GIB = 1 << 30
HOST = 3 * GIB
REVIEW = 1536 * MIB
PRIVATE_SLOT = 512 * MIB
RUN_FLOOR = HOST + REVIEW
START = RUN_FLOOR + PRIVATE_SLOT + 2 * GIB + 2816 * MIB
INODES = 200_000
PHASE_FLOORS = {
    "preflight": START,
    "running": RUN_FLOOR,
    "after": RUN_FLOOR,
    "review": RUN_FLOOR,
    "reviewing": HOST,
}


def _required(phase, row):
    if phase != "before":
        return PHASE_FLOORS[phase]
    public = row["budget"]["public_storage_bytes"]
    if type(public) is not int or public not in (0, 512 * MIB, 2 * GIB):
        raise ValueError("invalid pilot storage cap")
    return RUN_FLOOR + PRIVATE_SLOT + public


def _volume(root, row):
    """Do not silently count free space on a parent, symlink or another volume."""
    if root.resolve(strict=True) != root:
        raise ValueError("noncanonical root")
    device = root.stat().st_dev
    folders = [
        root,
        root / "tmp",
        root / "runs",
        root / "operator",
        root / "operator/execution",
        root / "operator/observed-workspaces",
        root / "operator/source-retention",
    ]
    for key, parent in (
        ("campaign_dir", "runs"),
        ("operator_source_retention_root", "operator/source-retention"),
    ):
        if row and key in row:
            path = Path(row[key])
            if path.parent != root / parent or path.name == "..":
                raise ValueError("output outside pilot")
            folders.append(path)
            if key == "campaign_dir":
                folders.append(root / "operator/observed-workspaces" / path.name)
    for folder in folders:
        try:
            info = folder.lstat()
        except FileNotFoundError:
            if folder == root:
                raise
            continue  # Future slot directories are created by the carrier.
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_dev != device
            or not os.access(folder, os.W_OK | os.X_OK)
        ):
            raise ValueError("invalid output directory")
    space = os.statvfs(root)
    if space.f_flag & os.ST_RDONLY or space.f_frsize <= 0:
        raise ValueError("unavailable output volume")
    return device, space.f_bavail * space.f_frsize, space.f_favail


def check(root: Path, phase: str, row: dict | None = None) -> dict:
    """Return a JSON record. A caller must stop on an unsuccessful check."""
    result = {
        "sample_utc": datetime.now(timezone.utc).isoformat(),
        "phase": phase,
        "required_bytes": None,
        "required_inodes": INODES,
        "free_bytes": None,
        "free_inodes": None,
        "device": None,
        "ok": False,
        "warning": True,
        "reason": None,
    }
    try:
        required = result["required_bytes"] = _required(phase, row)
        device, free, inodes = _volume(Path(root).absolute(), row)
        result.update(device=device, free_bytes=free, free_inodes=inodes)
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        result.update(reason="storage_unavailable", error=type(error).__name__)
        return result
    if free < required:
        result["reason"] = "storage_floor"
    elif inodes < INODES:
        result["reason"] = "storage_inode_floor"
    else:
        result.update(
            ok=True, warning=free < required + 256 * MIB or inodes < INODES + 50_000
        )
    return result
