"""Evaluator-only comparison to named research inputs. Never opens a P7 panel."""

import json
from collections import Counter
from pathlib import Path
from random import Random

import yaml
from inputs import orders
from scion.problems.cvrp.cvrplib import load_cvrplib_instance
from tools.p7_synthetic_cases import case_key

STUDIES = Path("/home/clawd/research/scion-experiments")
LOOP = "loop-sol62-20261226"
HISTORY = {
    "transfer-sol62-20261213": (8, 17),
    "continuation-sol62-20261213": (6, 11),
    "pursuit-sol62-20261213": (6, 6),
    "focus-a-sol62-20261213": (8, 8),
    "focus-b-sol62-20261213": (4, 4),
    "handoff-sol62-20261214": (4, 4),
    "choice-sol62-20261214": (4, 4),
    "segment-review-20261226": (300, 205),
    LOOP: (8, 8),
}
SUPPORT = {
    "cvrp": ["tiny_development", "tiny_canary"],
    "warehouse": [
        "instance_" + name
        for name in ("development", "small_1", "small_2", "small_3", "medium_1", "medium_2")
    ],
}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _bytes(path):
    _require(path.resolve(strict=True) == path and path.is_file(), "missing or aliased input")
    return path.read_bytes()


def _unique(items):
    obj = dict(items)
    _require(len(items) == len(obj), "ambiguous JSON input")
    return obj


def _read(path):
    return json.loads(_bytes(path), object_pairs_hook=_unique)


def _public(root):
    for name, (slots, count) in HISTORY.items():
        study = root / ("v05-p6-" + name)
        logs = study / "operator/execution"
        _read(logs / "batch-terminal.json")
        runs = _read(logs / "results.json")["dispositions"]
        _require(len(runs) == slots, "historical disposition count")
        allowed = {study}
        if name == "segment-review-20261226":
            allowed = {
                root / "v05-p6-formal-renewal-sol62-20261214",
                root / "v05-p6-renewal-segment-sol62-20261219",
            }
        folders = set()
        for row in runs:
            path = Path(row["terminal_ref"])
            _require(
                row["disposition"] != "not_run"
                and path.name == "campaign_summary.json"
                and path.resolve() == path
                and path.is_file()
                and any(path.is_relative_to(p) for p in allowed),
                "unknown terminal input",
            )
            folders.add(path.parent / "public_research/materials")
        _require(len(folders) == slots, "duplicate terminal path")
        paths = sorted(p for d in folders for p in d.glob("*.input"))
        _require(len(paths) == count, "historical input count")
        for path in paths:
            yield name, path
    loop = root / ("v05-p6-" + LOOP)
    record = _read(loop / "private/preflight-exposure.json")
    _require(
        record["historical_gaps"] == 268
        and record["p7_independence"] == "unverified"
        and record["recent_inputs"] == 29
        and record["groups"]["cli"] == 8
        and record["reference_paths"]["transfer"] == 25
        and record["additional_public_inputs"]
        == {
            k: HISTORY[k][1]
            for k in ("handoff-sol62-20261214", "choice-sol62-20261214", "segment-review-20261226")
        },
        "unexpected previous preflight",
    )
    for i in range(1, 9):
        yield (
            "loop_preflight",
            loop / f"private/exercise/slot-{i:02d}/campaign/public_research/materials/000001.input",
        )
    transfer = root / "v05-p6-transfer-sol62-20261213"
    prior = sorted(transfer.glob("fixtures/*/*/tree/data/*development.json"))
    _require(len(prior) == 8, "transfer fixture count")
    for path in prior:
        yield "transfer_fixtures", path


def _balanced(root):
    folder = root / "v05-p6-transfer-checks-20261226/balanced"
    data = _read(folder / "plan.json")["inputs"]
    statuses = _read(folder / "positions.json")
    expected = set()
    for n in range(1, 9):
        problem = "cv" if n % 2 else "wh"
        variants = ("main", "id", "load") if n % 2 else ("main", "pack", "extra", "tiny")
        _require(set(data[problem]) == set(variants), "transfer condition set")
        for variant in variants:
            for run in (1, 2):
                for side in ("base", "candidate"):
                    key = f"{run}-slot-{n:02d}-{variant}-{side}"
                    expected.add(key)
                    case = _read(folder / key / "records/observation-000001/input/instance.json")
                    _require(case == data[problem][variant], "transfer order mismatch")
                    yield case
    _require(statuses == dict.fromkeys(expected, "COMPLETED"), "transfer position set")


def _formal(root, cases):
    for problem, count in (("cvrp", 25), ("warehouse", 47)):
        loc = root / "inputs" / problem
        split = yaml.safe_load(_bytes(loc / "split.yaml"))
        paths = [Path(p) for s in ("screening", "validation", "frozen", "canary") for p in split[s]]
        found = {p for p in (loc / "formal-data").rglob("*") if not p.is_dir()}
        _require(len(paths) == len(found) == count and found == set(paths), "formal split mismatch")
        for path in paths:
            if problem == "warehouse":
                yield problem, _read(path)
            else:
                _bytes(path)
                _require(
                    path.suffix == ".vrp" and not path.with_suffix(".sol").exists(),
                    "unexpected formal format",
                )
                instance = load_cvrplib_instance(path)
                # The staged VRP files have no fleet limits. Conservatively compare
                # the actual metrics at every compatible size/capacity, ignoring fleet.
                for case in cases:
                    if (
                        "nodes" in case
                        and len(case["nodes"]) == len(instance.nodes)
                        and case["capacity"] == instance.capacity
                    ):
                        features = []
                        for a in instance.nodes:
                            distances = sorted(
                                (b.id == instance.depot, b.demand, instance.distance(a.id, b.id))
                                for b in instance.nodes
                            )
                            features.append((a.id == instance.depot, a.demand, tuple(distances)))
                        _require(
                            tuple(sorted(features)) != case_key(case)[1][2], "formal CVRP collision"
                        )
                yield problem, None


def _fixtures(root, public):
    for block, info in public.items():
        for phase in ("prior", "current"):
            folder = root / "fixtures" / block / phase / "tree/data"
            spec = yaml.safe_load(_bytes(folder.parent.parent / "problem-v1.yaml"))
            support = {f"data/{name}.json" for name in SUPPORT[info["problem"]]}
            configured = {spec["canary_case_path"], *spec["development_regression_test_support_paths"]}
            _require(configured <= support, "unaccounted development input")
            cases = list(info[phase])
            if phase == "current":
                Random("presentation/2026122619/" + block).shuffle(cases)
            paths = [folder / "research" / f"{n:02d}.json" for n in range(1, len(cases) + 1)]
            _require(set((folder / "research").iterdir()) == set(paths), "unexpected staged file")
            for path, value in zip(paths, cases, strict=True):
                _require(_bytes(path) == orders._raw(value), "staged order or presentation mismatch")
            for name in SUPPORT[info["problem"]]:
                yield _read(folder / (name + ".json"))


def audit(root: Path, batch: dict) -> dict:
    """Fail closed on absent or unrecognized planned records. Return counts only."""
    public = orders.public_inputs(batch, batch["sequence"])
    cases = [row["instance"] for row in batch["rows"]]
    keys = {case_key(v) for v in cases}
    counts = Counter()

    def check(group, data):
        _require(case_key(data) not in keys, "known input collision")
        counts[group] += 1

    if batch["sequence"] == "pilot":
        rehearsal = orders.read_batch(
            STUDIES / "v05-p6-transfer-pilot-check-20261226/dry01/private/batch.json"
        )
        orders.validate(rehearsal, "rehearsal")
        for item in rehearsal["rows"]:
            check("rehearsal", item["instance"])
    for data in _fixtures(root, public):
        check("test_support", data)
    for problem, value in _formal(root, cases):
        if value is None:
            counts["formal_cvrp"] += 1
        else:
            check("formal_warehouse", value)
    for group, path in _public(STUDIES):
        check(group, _read(path))
    for data in _balanced(STUDIES):
        check("transfer_checks", data)
    return {
        "positions": len(cases),
        "distinct_keys": len(keys),
        "checked": dict(counts),
        "historical_gaps": 268,
        "global_history": "unverified",
        "p7_independence": "unverified",
        "matches": 0,
        "p7_panels_read": 0,
        "scope": "Named public inputs, staged support files and 72 research cases. Static comparison only.",
    }
