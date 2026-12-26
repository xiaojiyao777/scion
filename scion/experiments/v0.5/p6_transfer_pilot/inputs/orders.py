"""Retain all fixed positions before projecting any public inputs."""

import json
from copy import deepcopy
from pathlib import Path

from tools.p7_synthetic_cases import case_key

from . import conditions

GENERATOR = "p6-public-transfer-v1"
BLOCKS = {"cv1": "cvrp", "wh1": "warehouse", "cv2": "cvrp", "wh2": "warehouse"}
ROLES = ("prior", "main", "equivalent", "changed", "bound")


def _plan(sequence):
    if sequence not in ("rehearsal", "pilot"):
        raise ValueError("unknown sequence")
    rows = []
    for block, problem in BLOCKS.items():
        for role in ROLES:
            source = "prior" if role == "prior" else "main"
            rows.append(
                {
                    "position": len(rows) + 1,
                    "block": block,
                    "problem": problem,
                    "role": role,
                    "origin": f"{GENERATOR}/{sequence}/{block}/{source}",
                    "status": "not_run",
                    "instance": None,
                    "groups": None,
                    "error": None,
                }
            )
    return {"generator": GENERATOR, "sequence": sequence, "rows": rows}


def generate(sequence):
    """Draw each independent position once. Return the whole table even on failure."""
    batch = _plan(sequence)
    mains = {}
    for row in batch["rows"]:
        block, role = row["block"], row["role"]
        if role == "main":
            mains[block] = row
        try:
            if role in ("prior", "main"):
                data, groups = conditions.draw(block, role, row["origin"])
            elif mains[block]["status"] == "ok":
                data, groups = conditions.derive(mains[block], role)
            else:
                row["error"] = "main unavailable"
                continue
            row.update(instance=data, groups=groups)
            conditions.verify(row)
            case_key(data)
            row["status"] = "ok"
        except Exception as exc:  # noqa: BLE001 - retain every per-position generation failure
            row.update(status="failed", error=f"{type(exc).__name__}: {exc}")
    return batch


def _raw(value):
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode()


def write_batch(path, batch):
    """Save the original table, including failures, without replacing prior evidence."""
    with Path(path).open("xb") as stream:
        stream.write(_raw(batch))


def read_batch(path):
    raw = Path(path).read_bytes()
    batch = json.loads(raw)
    if raw != _raw(batch):
        raise ValueError("noncanonical or duplicate fields in input record")
    return batch


def _check_equivalence(rows, known):
    seen, raw, origins = {}, set(), set()
    for row in rows:
        body = _raw(row["instance"])
        if body in raw:
            raise ValueError("repeated order bytes")
        raw.add(body)
        origins.add(row["origin"])
        key = case_key(row["instance"])
        if row["role"] == "equivalent":
            if seen.get(key) != (row["block"], "main"):
                raise ValueError("missing declared equivalence")
        elif key in seen:
            raise ValueError("unexpected equivalent case")
        seen[key] = row["block"], row["role"]
    for source in known:
        if not isinstance(source.get("origin"), str) or not source["origin"]:
            raise ValueError("unknown exposure origin")
        if (
            source["origin"] in origins
            or _raw(source["instance"]) in raw
            or case_key(source["instance"]) in seen
        ):
            raise ValueError("known exposure collision")


def validate(batch, sequence, *, known=()):
    """Check the full retained table. Optional known cases never affect the draw."""
    try:
        plan = _plan(sequence)
        if set(batch) != set(plan) or batch["generator"] != GENERATOR or batch["sequence"] != sequence:
            raise ValueError("wrong input sequence")
        rows = batch["rows"]
        for row, expected in zip(rows, plan["rows"], strict=True):
            if set(row) != set(expected) or any(
                row[k] != expected[k] for k in ("position", "block", "problem", "role", "origin")
            ):
                raise ValueError("wrong input position")
            if row["status"] != "ok" or row["error"] is not None:
                raise ValueError("incomplete generation")
            conditions.verify(row)
        _check_equivalence(rows, known)
        if _raw(batch) != _raw(generate(sequence)):
            raise ValueError("input replay mismatch")
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError) as exc:
        raise ValueError("malformed or unknown input record") from exc


def public_inputs(batch, sequence, *, known=()):
    """Only issue detached native input records after whole-table validation."""
    validate(batch, sequence, known=known)
    result = {
        block: {"problem": problem, "prior": [], "current": []} for block, problem in BLOCKS.items()
    }
    for row in batch["rows"]:
        phase = "prior" if row["role"] == "prior" else "current"
        result[row["block"]][phase].append(deepcopy(row["instance"]))
    return result
