"""Serial, offline rehearsal over synthetic slots. Neither hook has a live implementation."""

import json
import time
from pathlib import Path

from scion.observation.continuity import validate_entry
from scion.problem.public_input import decode_public_json

from .policy import BUDGET, CEILING, check_argv, check_plan, storage_stop
from .settle import _probe_cost, check_slot, no_run, tally

# Same bounds as the frozen public.json and ResearchContinuity.import_directory.
IMPORT_BYTES = 64 * 1024**2


def _regular(path):
    return (
        path.resolve() == path
        and path.is_file()
        and path.stat().st_nlink == 1
        and path.stat().st_size <= IMPORT_BYTES
    )


def _predecessor(path):
    """Read only native publications whose complete dependency chain is verifiable."""
    try:
        index = path / "index.json"
        if not _regular(index):
            return None
        data = decode_public_json(
            index.read_bytes(),
            max_bytes=IMPORT_BYTES,
            max_depth=30,
            max_collection_items=20_000,
        )
        if (
            path.resolve() != path
            or set(data) != {"schema_version", "entries"}
            or type(data["schema_version"]) is not int
            or data["schema_version"] != 1
            or not isinstance(data["entries"], list)
            or (path.parent / "material_failure.json").exists()
        ):
            return None
        for row in data["entries"]:
            validate_entry(row)
        refs = {e["ref"] for e in data["entries"]}
        directory = path / "files"
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            return None
        physical = set()
        for file in directory.rglob("*"):
            if file.is_symlink():
                return None
            if not file.is_dir():
                physical.add(file.relative_to(path).as_posix())
        if len(refs) != len(data["entries"]) or refs != physical:
            return None
        for row in data["entries"]:
            if (
                row.get("availability", "available") != "available"
                or row.get("missing_dependencies")
                or not refs.issuperset(row.get("dependencies", ()))
                or ("supersedes_ref" in row and row["supersedes_ref"] not in refs)
            ):
                return None
            origin = path.parent
            if row["session"] == 0:
                origin = (
                    origin / "retained_sources" / row["origin_scope"] / "projection"
                )
            original, published = origin / row["origin_ref"], path / row["ref"]
            for p in (original, published):
                if not _regular(p) or p.stat().st_size != row["bytes"]:
                    return None
            if original.read_bytes() != published.read_bytes():
                return None
        return data
    except (OSError, TypeError, ValueError, KeyError, RuntimeError):
        return None


def predecessor_available(path):
    """An intact native empty library is legal. Never synthesize missing links."""
    return _predecessor(path) is not None


def rehearse(plan, *, probe, execute, clock=time.monotonic, storage=storage_stop):
    """Call probe() once and execute(row, deadline, poll) -> (exit_code, forced_stop) serially."""
    check_plan(plan)
    rows = plan["sequential_runs"]
    runs = Path(rows[0]["campaign_dir"]).parent
    root = runs.parent
    output = root / "operator/rehearsal.json"
    if (
        runs.exists()
        or output.exists()
        or runs != root / "runs"
        or any(Path(row["campaign_dir"]) != runs / row["run_ref"] for row in rows)
    ):
        raise ValueError("rehearsal needs fresh synthetic paths")
    records, evidence, predecessors = [], {}, {}
    health, stop = None, storage(root, "prelaunch")
    started = clock()
    end = started + CEILING["outer_wall_seconds"]
    if not stop:
        try:
            health = probe() or {}
        except (OSError, ValueError):
            health = {}
        except KeyboardInterrupt:
            health, stop = {}, "operator_interrupt"
        if not stop and not _probe_cost(health)["success"]:
            stop = "generation_route_preflight_failed"

    for row in rows:
        stop = stop or ("batch_wall_cap" if clock() >= end else storage(root, "slot"))
        if stop:
            break
        supplied = check_argv(row["argv"]).get("--research-materials")
        if row["role"] == "with":
            path, published = predecessors.get(row["pair"], (None, None))
            if (
                not path
                or not row["imported"]
                or str(path) != row["previous_library"]
                or str(path) != supplied
                or _predecessor(path) != published
            ):
                stop = "predecessor_unavailable"
                break
        elif supplied or row["imported"] or row["previous_library"]:
            stop = "unexpected_import"
            break
        begin = clock()
        deadline = min(end, begin + BUDGET["outer_wall_seconds"])

        def poll(deadline=deadline):
            nonlocal stop
            now = clock()
            if now >= deadline:
                stop = stop or ("batch_wall_cap" if now >= end else "slot_wall_cap")
            stop = stop or storage(root, "running")
            return stop

        if poll():
            break
        try:
            code, forced = execute(row, deadline, poll)
        except (OSError, ValueError):
            code, forced = None, "executor_failure"
        except KeyboardInterrupt:
            code, forced = None, "operator_interrupt"
        rec, details, _, stop = check_slot(row, code, clock() - begin, poll() or forced)
        records.append(rec)
        evidence[row["run_ref"]] = details
        if not stop and row["role"] == "prior":
            path = Path(row["campaign_dir"]) / "public_research/continuity"
            published = _predecessor(path)
            if published is not None:
                predecessors[row["pair"]] = path, published
            else:
                stop = "predecessor_unavailable"

    stop = stop or storage(root, "running")
    records.extend(no_run(row, stop) for row in rows[len(records) :])
    result = {
        "synthetic": True,
        "terminal": tally(records, health, clock() - started, stop),
        "dispositions": records,
        "evidence": evidence,
    }
    output.parent.mkdir(exist_ok=True)
    with output.open("x") as stream:
        json.dump(result, stream, allow_nan=False, indent=2)
    return result
