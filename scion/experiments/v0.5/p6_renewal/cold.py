"""Prospective, opt-in, local cold storage for one serial P6 allocation only."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path("/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214")
STUDY = "v05-p6-formal-renewal-plan-20261214"
STORE = Path("private/source-volumes")
LOG = Path("operator/execution")
FLOOR = 18 << 30
INODES = 200_000
ZSTD = "/usr/bin/zstd"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ordinary(path, *, directory=False):
    info = path.lstat()
    kind = (
        stat.S_ISDIR(info.st_mode)
        if directory
        else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    require(kind and path.resolve(strict=True) == path, f"unsafe path {path}")
    return path


def read(path):
    return json.loads(ordinary(path).read_bytes())


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def exclusive(root):
    require(root == ROOT and root.is_absolute(), "wrong study root")
    fd = os.open(ordinary(root / "private", directory=True), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def allocation(root):
    plan = read(root / "run-plan.json")
    rows = plan["sequential_runs"]
    require(plan["study"] == STUDY and len(rows) == 300, "wrong plan")
    first, expected = {}, set()
    for i, row in enumerate(rows, 1):
        problem, tier = row["stratum"].split("/")
        block, arm = row["block_ref"], row["arm"]
        slot = f"{i:03d}-{block.split('/')[-1]}-{arm}"
        require(
            row["sequence"] == i
            and re.fullmatch(STUDY + r"/block-\d{4}", block)
            and arm in ("A", "B", "C")
            and row["run_ref"] == f"{block}/{arm}"
            and row["campaign_dir"] == str(root / "campaigns" / slot)
            and row["operator_source_retention_root"]
            == str(root / "private/source-retention" / slot),
            "unexpected formal row or paths",
        )
        if tier == "open" and first.setdefault(problem, block) == block:
            expected.add(row["run_ref"])
    held = read(root / "p7-preallocation.json")["reservations"]
    require(
        len(held) == len(expected) == 6
        and {r["campaign_ref"] for r in held} == expected
        and len({r["run_ref"] for r in rows}) == len(rows),
        "P7 reservations differ",
    )
    return rows, expected


def idle(root, next_row=None):
    # The serial carrier announces its NEXT row before calling launch().
    active = root / LOG / "active-slot.json"
    if os.path.lexists(active):
        require(
            next_row
            and read(active)["run_ref"] == next_row["run_ref"]
            and not os.path.lexists(next_row["campaign_dir"])
            and not os.path.lexists(root / LOG / f"{next_row['sequence']:02d}.log"),
            "active slot",
        )
    # Native workers run as this user, with absolute campaign argv and cwd in source.
    prefixes = tuple(
        bytes(root / part) + b"/" for part in ("campaigns", "private/source-retention")
    )
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal() or proc.name == str(os.getpid()):
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            args = (proc / "cmdline").read_bytes().split(b"\0")
            require(not any(arg.startswith(prefixes) for arg in args), "live campaign argv")
            # Some unrelated system sessions hide cwd and file descriptors.
            try:
                links = [proc / "cwd", *(proc / "fd").iterdir()]
            except PermissionError:
                continue
            for link in links:
                try:
                    target = os.readlink(bytes(link))
                except (FileNotFoundError, PermissionError):
                    continue
                require(
                    not target.startswith(prefixes)
                    and not (link.name == "cwd" and target == bytes(root / "source")),
                    "live campaign file or working directory",
                )
        except (FileNotFoundError, ProcessLookupError):
            continue


def terminal(root, row, progress):
    n = row["sequence"]
    campaign = Path(row["campaign_dir"])
    copied = Path(row["operator_source_retention_root"])
    record = read(root / LOG / f"{n:02d}.json")
    disposition = record["disposition"]
    evidence = record["evidence"]
    require(
        disposition == progress[n - 1]
        and disposition["run_ref"] == row["run_ref"]
        and disposition["disposition"]
        in {"completed", "no_candidate", "resource_stop", "infra_failure", "local_failure"}
        and disposition["terminal_ref"] == str(campaign / "campaign_summary.json")
        and record["ended_utc"]
        and type(record["exit_status"]) is int
        and evidence["terminal_projection_matches"] is True,
        "unsettled disposition",
    )
    status, summary = [read(campaign / name) for name in ("status.json", "campaign_summary.json")]
    result = status["run_result"]
    require(
        status["campaign_id"] == summary["campaign_id"] == campaign.name
        and result == summary["run_result"]
        and result["status"] in {"completed", "stopped"}
        and result["stop_reason"]
        and result["stop_reason"] == evidence["native_stop_reason"],
        "native terminal mismatch",
    )
    capture = copied / "capture.json"
    source = read(root / LOG / f"{n:02d}.source.json")
    require(
        source["retention_status"] == "recorded" and source["source_capture_ref"] == str(capture),
        "unsettled source retention",
    )
    report = read(capture)
    roles = {item["role"] for item in report["copied"]}
    require(
        {"initial_champion", "terminal_champion"} <= roles
        and not any(m.get("reason") for m in report["missing"]),
        "retained comparator unavailable",
    )
    return evidence["updated_available_floor_bytes"]


def allowed(root, row, name):
    campaign = Path(row["campaign_dir"]).relative_to(root)
    copied = Path(row["operator_source_retention_root"]).relative_to(root)
    path = Path(name)
    if path.parent == copied:
        return re.fullmatch(r"(initial_champion|terminal_champion|candidate-[\w-]+)", path.name)
    if path.parent == campaign / "champions":
        return re.fullmatch(r"champion_v\d+", path.name)
    if path.parent == campaign / "candidate_workspaces":
        return re.fullmatch(r"candidate-[\w-]+", path.name)
    return (
        path.parent.parent == campaign / "public_research/retained_sources"
        and path.name == "tree"
        and re.fullmatch(r"retained-\d{6,}", path.parent.name)
    )


def targets(root, row, include_retained):
    campaign = Path(row["campaign_dir"])
    copied = Path(row["operator_source_retention_root"])
    roots = []
    for item in read(copied / "capture.json")["copied"]:
        path = Path(item["retained_ref"])
        require(path.parent == copied and path.name == item["role"], "invalid retained source")
        roots.append(path)
    for name in ("champions", "candidate_workspaces"):
        directory = campaign / name
        if name == "champions" or os.path.lexists(directory):
            roots.extend(ordinary(directory, directory=True).iterdir())
    require(campaign / "champions/champion_v1" in roots, "missing initial champion")
    public = campaign / "public_research/retained_sources"
    if include_retained and os.path.lexists(public):
        for retained in ordinary(public, directory=True).iterdir():
            ordinary(retained / "source.json")
            ordinary(retained / "projection", directory=True)
            roots.append(retained / "tree")
    names = sorted(str(path.relative_to(root)) for path in roots)
    require(
        len(names) == len(set(names)) and all(allowed(root, row, n) for n in names),
        "unexpected source scope",
    )
    return names


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def inventory(root, names):
    """Record every directory, including empty ones. Never follow links."""
    entries = []
    allocated = 0
    device = root.stat().st_dev

    def visit(path):
        nonlocal allocated
        info = path.lstat()
        directory = stat.S_ISDIR(info.st_mode)
        require(
            info.st_dev == device
            and (directory or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1))
            and info.st_uid == os.getuid()
            and info.st_gid == os.getgid()
            and not os.listxattr(path, follow_symlinks=False),
            "unexpected link, owner, device or metadata",
        )
        allocated += info.st_blocks * 512
        entries.append(
            [
                str(path.relative_to(root)),
                stat.S_IMODE(info.st_mode),
                info.st_mtime_ns,
                None if directory else info.st_size,
                None if directory else digest(path),
            ]
        )
        if directory:
            for child in sorted(path.iterdir()):
                visit(child)

    for name in names:
        visit(ordinary(root / name, directory=True))
    return entries, allocated


def budget(entries):
    # Conservative allowance for block rounding, directories and staging parents.
    return sum((e[3] or 0) + 8192 for e in entries) + (2 << 20)


def space(root, floor, inodes, extra, count):
    fs = os.statvfs(root)
    require(
        fs.f_bavail * fs.f_frsize >= floor + extra and fs.f_favail >= inodes + count + 100,
        "cold storage floor",
    )


def compress(root, volume, entries):
    with (
        volume.open("xb") as output,
        subprocess.Popen([ZSTD, "-q", "-3", "-c"], stdin=subprocess.PIPE, stdout=output) as proc,
    ):
        with proc.stdin, tarfile.open(mode="w|", fileobj=proc.stdin) as archive:
            for name, *_ in entries:
                archive.add(root / name, arcname=name, recursive=False)
        require(proc.wait() == 0, "compression failed")
        os.fsync(output.fileno())


def extract(volume, manifest, temp, names):
    """Read the complete compressed stream. Only materialize authorized regular files."""
    require(digest(ordinary(volume)) == manifest["volume_sha256"], "compressed volume changed")
    entries = manifest["entries"]
    selected = []
    with subprocess.Popen([ZSTD, "-q", "-d", "-c", str(volume)], stdout=subprocess.PIPE) as proc:
        with (
            proc.stdout,
            tarfile.open(mode="r|", fileobj=proc.stdout, ignore_zeros=True) as archive,
        ):
            for member, entry in zip(archive, entries, strict=True):
                name, mode, _, size, _ = entry
                require(
                    member.name == name
                    and member.mode == mode
                    and (member.uid, member.gid) == (os.getuid(), os.getgid())
                    and member.type == (tarfile.DIRTYPE if size is None else tarfile.REGTYPE)
                    and member.size == (size or 0),
                    "archive member mismatch",
                )
                if not any(name == ref or name.startswith(ref + "/") for ref in names):
                    continue
                selected.append(entry)
                path = temp / name
                if size is None:
                    path.mkdir(mode=0o700, parents=True)
                else:
                    with archive.extractfile(member) as source, path.open("xb") as output:
                        shutil.copyfileobj(source, output)
        require(proc.wait() == 0, "decompression failed")
    for name, mode, stamp, *_ in reversed(selected):
        path = temp / name
        path.chmod(mode)
        os.utime(path, ns=(stamp, stamp))
        sync(path)
    require(inventory(temp, names)[0] == selected, "restored content, modes or paths differ")


def slot_name(row):
    return f"{row['sequence']:03d}"


def group_path(root, row):
    return root / STORE / row["block_ref"].split("/")[-1]


def make_volume(root, row, folder, include_retained, floor, inodes):
    names = targets(root, row, include_retained)
    entries, allocated = inventory(root, names)
    review = [n for n in names if Path(n).name == "tree"]
    review_entries = [
        e for e in entries if any(e[0] == n or e[0].startswith(n + "/") for n in review)
    ]
    volume = folder / (slot_name(row) + ".tar.zst")
    index = folder / (slot_name(row) + ".json")
    need = budget(entries)
    space(root, floor, inodes, 2 * need, len(entries))
    compress(root, volume, entries)
    record = {
        "sequence": row["sequence"],
        "run_ref": row["run_ref"],
        "status": "archived",
        "manifest": str(group_path(root, row) / index.name),
        "archive_bytes": volume.stat().st_size,
        "raw_bytes": sum(e[3] or 0 for e in entries),
        "allocated_bytes": allocated,
        "inodes": len(entries),
        "restore_bytes": need,
        "review_inodes": len(review_entries),
        "review_restore_bytes": budget(review_entries) if review_entries else 0,
    }
    data = dict(
        **record,
        roots=names,
        review_roots=review,
        entries=entries,
        volume_sha256=digest(volume),
        root=str(root),
    )
    index.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    sync(index)
    require(read(index) == data, "manifest write mismatch")
    space(root, floor, inodes, need, len(entries))
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        extract(volume, data, Path(scratch), names)
    record["manifest_bytes"] = index.stat().st_size
    return record, data


@contextmanager
def movable(path):
    # Linux requires write permission to update '..' on a cross-parent rename.
    # Keep the descriptor across the rename so even a failed move resets the mode.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mode = stat.S_IMODE(os.fstat(fd).st_mode)
        try:
            if not mode & stat.S_IWUSR:
                os.fchmod(fd, mode | stat.S_IWUSR)
            yield
        finally:
            if not mode & stat.S_IWUSR:
                os.fchmod(fd, mode)
                os.fsync(fd)
    finally:
        os.close(fd)


def move(source, destination, names, check):
    """Rename only into absent destinations. Roll the whole set back on failure."""
    moved = []
    try:
        for name in names:
            src, dst = source / name, destination / name
            require(not os.path.lexists(dst), "destination exists")
            ordinary(dst.parent, directory=True)
            with movable(src):
                src.rename(dst)
                moved.append((src, dst))
            sync(src.parent)
            sync(dst.parent)
        check()
    except BaseException:
        for src, dst in reversed(moved):
            require(not os.path.lexists(src), "rollback conflict, copies preserved")
            with movable(dst):
                dst.rename(src)
            sync(src.parent)
        raise


def release(root, folder, manifests, next_row):
    # Publish complete volumes first. Never put originals in an auto-cleaned tempdir.
    holding = folder / ".holding"
    verified = folder / ".verified"
    names = [n for m in manifests for n in m["roots"]]
    for name in names:
        (holding / name).parent.mkdir(parents=True, exist_ok=True)

    def verify():
        for m in manifests:
            require(inventory(holding, m["roots"])[0] == m["entries"], "source changed during move")
            index = Path(m["manifest"])
            require(
                read(index) == m
                and digest(ordinary(index.with_suffix(".tar.zst"))) == m["volume_sha256"],
                "volume changed before release",
            )
        idle(root, next_row)
        holding.rename(verified)

    move(root, holding, names, verify)
    sync(folder)
    # Published native champions have read-only directories. Only relax them
    # inside the disposable, verified copy, never in the online originals.
    for m in manifests:
        for name, mode, _, size, _ in m["entries"]:
            if size is None and mode & 0o700 != 0o700:
                (verified / name).chmod(0o700)
    shutil.rmtree(verified)
    sync(folder)


def compact_group(root, rows, *, include_retained=False, floor_bytes=FLOOR, floor_inodes=INODES):
    """Call once after a settled triplet and before the next spawn. Fail closed."""
    root, rows = Path(root), list(rows)
    with exclusive(root):
        plan, protected = allocation(root)
        require(len(rows) == 3, "missing triplet")
        start = rows[0]["sequence"] - 1
        require(
            start % 3 == 0
            and rows == plan[start : start + 3]
            and len({r["block_ref"] for r in rows}) == 1
            and {r["arm"] for r in rows} == set("ABC"),
            "not a complete planned triplet",
        )
        next_row = plan[start + 3] if start + 3 < len(plan) else None
        idle(root, next_row)
        progress = read(root / LOG / "dispositions-progress.json")
        require(not progress["study_issues"], "shared stop recorded")
        floors = [terminal(root, row, progress["dispositions"]) for row in rows]
        floor = max(FLOOR, floor_bytes, *floors)
        inodes = max(INODES, floor_inodes)
        if any(row["run_ref"] in protected for row in rows):
            return [
                {"sequence": r["sequence"], "run_ref": r["run_ref"], "status": "reserved"}
                for r in rows
            ]
        folder = group_path(root, rows[0])
        folder.parent.mkdir(mode=0o700, exist_ok=True)
        require(
            ordinary(folder.parent, directory=True).stat().st_dev == root.stat().st_dev
            and not os.path.lexists(folder),
            "volume exists or storage device changed",
        )
        records, manifests = [], []
        with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
            ready = Path(temp) / "ready"
            ready.mkdir(mode=0o700)
            for row in rows:
                record, manifest = make_volume(root, row, ready, include_retained, floor, inodes)
                records.append(record)
                manifests.append(manifest)
            sync(ready)
            idle(root, next_row)
            space(root, floor, inodes, 2 << 20, 0)
            ready.rename(folder)
            sync(folder.parent)
            sync(folder.parent.parent)
        release(root, folder, manifests, next_row)
        return records


def check_manifest(root, row, data):
    names = data["roots"]
    require(
        data["root"] == str(root)
        and data["run_ref"] == row["run_ref"]
        and data["sequence"] == row["sequence"]
        and names == sorted(set(names))
        and names
        and all(allowed(root, row, n) for n in names)
        and data["review_roots"] == [n for n in names if Path(n).name == "tree"],
        "wrong restore scope",
    )
    seen = set()
    for name, _, _, size, _ in data["entries"]:
        p = Path(name)
        require(
            str(p) == name
            and not p.is_absolute()
            and ".." not in p.parts
            and name not in seen
            and (name in names and size is None or str(p.parent) in seen),
            "unsafe manifest entry",
        )
        seen.add(name)
    require(set(names) <= seen, "missing archive root")


def restore_floor(root):
    # Keep any growth in the blind packet reserve, including after a stopped batch.
    for n in range(300, 0, -1):
        path = root / LOG / f"{n:02d}.json"
        if os.path.lexists(path):
            current = read(path)["evidence"].get("updated_available_floor_bytes")
            if current is not None:
                return max(FLOOR, current)
    return FLOOR


def restore(root, sequence, *, review_only=False):
    """Restore a settled slot without overwriting existing material. Retain the volume."""
    root = Path(root)
    with exclusive(root):
        rows, protected = allocation(root)
        require(type(sequence) is int and 1 <= sequence <= len(rows), "invalid sequence")
        row = rows[sequence - 1]
        idle(root)
        if row["run_ref"] in protected:
            return {"sequence": sequence, "status": "reserved"}
        index = group_path(root, row) / (slot_name(row) + ".json")
        data = read(index)
        check_manifest(root, row, data)
        names = data["review_roots" if review_only else "roots"]
        missing = []
        for name in names:
            ordinary((root / name).parent, directory=True)
            if not os.path.lexists(root / name):
                missing.append(name)
        selected = [
            e for e in data["entries"] if any(e[0] == n or e[0].startswith(n + "/") for n in names)
        ]

        def verify():
            require(inventory(root, names)[0] == selected, "online source differs from manifest")

        if missing:
            space(root, restore_floor(root), INODES, budget(selected), len(selected))
            with tempfile.TemporaryDirectory(dir=index.parent) as temp:
                extract(index.with_suffix(".tar.zst"), data, Path(temp), missing)
                idle(root)
                move(Path(temp), root, missing, verify)
        else:
            verify()
        return {
            "sequence": sequence,
            "status": "restored" if missing else "online",
            "restored_roots": missing,
        }


def restore_reviews(root):
    """Before blind extraction, reconcile the settled volume list and restore public trees."""
    root = Path(root)
    with exclusive(root):
        plan, _ = allocation(root)
        idle(root)
        started = read(root / LOG / "batch-terminal.json")["started"]
        require(0 <= started <= len(plan), "invalid terminal count")
        indices = {}
        for start in range(1, 301, 3):
            path = root / LOG / f"{start:02d}.archives.json"
            if not os.path.lexists(path):
                continue
            for n, report in zip(range(start, start + 3), read(path), strict=True):
                row = plan[n - 1]
                require(
                    n <= started
                    and report["sequence"] == n
                    and report["run_ref"] == row["run_ref"],
                    "archive report mismatch",
                )
                if report["status"] == "reserved":
                    continue
                index = group_path(root, row) / (slot_name(row) + ".json")
                require(
                    report["status"] == "archived" and report["manifest"] == str(index),
                    "unknown archive disposition",
                )
                indices[n] = index
        folder = root / STORE
        require(
            set(folder.glob("block-*/*.json")) == set(indices.values())
            and set(folder.glob("block-*/*.tar.zst"))
            == {p.with_suffix(".tar.zst") for p in indices.values()},
            "unreconciled source volumes",
        )
    restored = [restore(root, n, review_only=True) for n in indices]
    for row in plan[:started]:
        directory = Path(row["campaign_dir"]) / "public_research/retained_sources"
        for retained in directory.glob("retained-*"):
            ordinary(retained / "source.json")
            ordinary(retained / "projection", directory=True)
            ordinary(retained / "tree", directory=True)
    return restored


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Restore one P6 renewal slot from verified cold storage."
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("sequence", nargs="?", type=int)
    target.add_argument("--all-reviews", action="store_true")
    parser.add_argument("--review-only", action="store_true")
    args = parser.parse_args()
    result = (
        restore_reviews(ROOT)
        if args.all_reviews
        else restore(ROOT, args.sequence, review_only=args.review_only)
    )
    print(json.dumps(result))
