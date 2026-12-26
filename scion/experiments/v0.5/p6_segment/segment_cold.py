"""Cold storage for the 45 independent triplets originally numbered 56–100.

Execution logs and volume numbers are segment-local. Campaign directories and
run references retain their original allocation names. There are no P7 holds.
"""

import argparse
import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(
    "/home/clawd/research/scion-experiments/v05-p6-renewal-segment-sol62-20261219"
)
SOURCE = Path(__file__).resolve().parents[1] / "p6_renewal" / "cold.py"
OFFSET = 165
COUNT = 135


def _load_storage():
    # Keep the renewal module's original root and reservation checks intact.
    spec = importlib.util.spec_from_file_location("segment_storage", SOURCE)
    storage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(storage)
    storage.ROOT = ROOT
    storage.allocation = allocation
    return storage


def allocation(root):
    """Check every segment path before the shared engine can move any tree."""
    require(root == ROOT, "wrong segment root")
    plan = read(root / "run-plan.json")
    rows = plan["sequential_runs"]
    require(plan["study"] == STUDY and len(rows) == COUNT, "wrong segment plan")
    for n, row in enumerate(rows, 1):
        original = OFFSET + n
        group = f"block-{(original - 1) // 3 + 1:04d}"
        block = f"{STUDY}/{group}"
        arm = row["arm"]
        leaf = f"{original:03d}-{group}-{arm}"
        require(
            type(row["sequence"]) is int
            and row["sequence"] == n
            and type(row["original_sequence"]) is int
            and row["original_sequence"] == original
            and row["block_ref"] == block
            and arm in ("A", "B", "C")
            and row["run_ref"] == f"{block}/{arm}"
            and row["campaign_dir"] == str(root / "campaigns" / leaf)
            and row["operator_source_retention_root"]
            == str(root / "private/source-retention" / leaf),
            "unexpected segment sequence, reference or path",
        )
    require(len({row["run_ref"] for row in rows}) == COUNT, "duplicate segment arm")
    # A copy of the preceding study's preallocation must never introduce a
    # reservation in this segment. Do not derive new holds from its open rows.
    held = root / "p7-preallocation.json"
    if os.path.lexists(held):
        reserved = {entry["campaign_ref"] for entry in read(held)["reservations"]}
        require(
            reserved.isdisjoint(row["run_ref"] for row in rows),
            "unexpected segment P7 reservation",
        )
    return rows, set()


_storage = _load_storage()
STUDY, LOG, STORE = _storage.STUDY, _storage.LOG, _storage.STORE
FLOOR, INODES = _storage.FLOOR, _storage.INODES
read, require = _storage.read, _storage.require
restore = _storage.restore


def compact_group(
    root, rows, *, include_retained=False, floor_bytes=FLOOR, floor_inodes=INODES
):
    rows = list(rows)
    require(
        len(rows) == 3 and rows[0]["sequence"] <= COUNT - 3,
        "expected a triplet with a successor",
    )
    require(
        not os.path.lexists(Path(root) / LOG / "batch-terminal.json"),
        "segment already closed",
    )
    return _storage.compact_group(
        root,
        rows,
        include_retained=include_retained,
        floor_bytes=floor_bytes,
        floor_inodes=floor_inodes,
    )


def restore_reviews(root):
    """The renewal reader permits reserved volumes. Every segment volume must exist."""
    root = Path(root)
    require(root == ROOT, "wrong segment root")
    for path in (root / LOG).glob("*.archives.json"):
        number = int(path.name.split(".")[0])
        require(
            number in range(1, COUNT - 2, 3)
            and path.name == f"{number:02d}.archives.json"
            and all(report["status"] == "archived" for report in read(path)),
            "unexpected segment archive report",
        )
    return _storage.restore_reviews(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("sequence", nargs="?", type=int, help="segment slot 1–135")
    target.add_argument("--all-reviews", action="store_true")
    parser.add_argument("--review-only", action="store_true")
    args = parser.parse_args()
    result = (
        restore_reviews(ROOT)
        if args.all_reviews
        else restore(ROOT, args.sequence, review_only=args.review_only)
    )
    print(json.dumps(result))
