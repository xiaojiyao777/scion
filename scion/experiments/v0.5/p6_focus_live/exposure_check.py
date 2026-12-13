"""Account for the public inputs and imported libraries of one allocation, evaluator-only."""

import argparse
import os
from collections import Counter

from live import EXEC, PRIVATE, ROOT, base, cases, fixture, library, plan, read, save
from tools.p6_material_reuse import require
from tools.p7_confirmation_audit import read_exposures

import exposure as history  # isort: skip
from focus import LOCAL, canonical, instance  # isort: skip


def indexed(entries, parent, public, groups, key, unknown, counters, parser):
    """Only public file bodies. Do not execute authored code or resolve private references."""
    for entry in entries:
        if entry.get("availability") == "unavailable":
            counters["unavailable"] += 1
            continue
        path = parent / entry["ref"]
        require(
            path.is_relative_to(public)
            and path.resolve(strict=True) == path
            and path.is_file()
            and path.stat().st_size == entry["bytes"],
            "invalid public exposure",
        )
        groups[key].add(path)
        if entry["kind"] == "input" and not parser.file_cases(path):
            unknown.add(path)


def actual_inputs(public, paths, unknown, counters):
    for path in public.glob("observation-*/record.json"):
        directory = path.parent
        usage = read(path)["usage"]
        if not usage.get("subject", {}).get("started"):
            continue
        counters["subject"] += 1
        req = read(directory / "public_request.json")
        supplied = public / req["input_ref"]
        current = directory / "input/instance.json"
        if not current.is_file():
            unknown.add(current)
            continue
        require(
            supplied.is_relative_to(public)
            and supplied.resolve(strict=True) == supplied
            and canonical(instance(current.read_bytes()))
            == canonical(instance(supplied.read_bytes()))
            == canonical(read(directory / "input/request.json")["instance"]),
            "actual input mismatch",
        )
        if usage.get("checker", {}).get("started"):
            require(
                canonical(read(current))
                == canonical(read(directory / "checker_input/request.json")["instance"]),
                "checker input mismatch",
            )
            counters["checker"] += 1
        paths.add(current)


def allocations(after):
    if not after:
        return plan()["sequential_runs"]
    require(
        (EXEC / "batch-terminal.json").is_file() and not (EXEC / "active-slot.json").exists(),
        "not terminal",
    )
    runs = read(ROOT / "run-plan.json")["sequential_runs"]
    results = read(EXEC / "results.json")["dispositions"]
    require(
        [r["run_ref"] for r in runs] == [r["run_ref"] for r in results],
        "incomplete disposition list",
    )
    return [
        row for row, result in zip(runs, results, strict=True) if result["disposition"] != "not_run"
    ]


def inventory(after):
    history.ROOT = ROOT
    reader = history.sealed_reader()
    panel = reader.evaluator()
    parser = panel.normalize_module()
    groups = {"staged": set(), "libraries": set(), "cli": set()}
    counters = Counter()
    unknown = set()
    fixtures = cases()
    for pair, case in fixtures.items():
        path = fixture(pair) / "tree" / base.FIXTURES[case["problem"]]
        require(
            canonical(instance(path.read_bytes())) == canonical(case["instance"]), "staged input"
        )
        groups["staged"].add(path)
    # A uses the same library twice within a problem.
    for src in {library(key) for key in fixtures}:
        indexed(
            read(src / "index.json")["entries"],
            src,
            src,
            groups,
            "libraries",
            unknown,
            counters,
            parser,
        )
    for row in plan()["sequential_runs"]:
        public = PRIVATE / "exercise" / row["run_ref"] / "campaign/public_research"
        path = public / LOCAL
        require(
            canonical(instance(path.read_bytes())) == canonical(fixtures[row["pair"]]["instance"])
            and not list(public.glob("observation-*")),
            "unexpected exercise",
        )
        groups["cli"].add(path)
    if after:
        groups.update(real_inputs=set(), indexed=set())
        for row in allocations(True):
            public = ROOT / "runs" / row["run_ref"] / "public_research"
            sessions = sorted(public.glob("session-*-index.json"))
            if not sessions:
                unknown.add(public / "session-000001-index.json")
            for idx in [*sessions, public / "continuity/index.json"]:
                if not idx.is_file():
                    unknown.add(idx)
                    continue
                indexed(
                    read(idx)["entries"],
                    idx.parent,
                    public,
                    groups,
                    "indexed",
                    unknown,
                    counters,
                    parser,
                )
            actual_inputs(public, groups["real_inputs"], unknown, counters)
    rows = {}
    for group, paths in groups.items():
        for path in paths:
            require(path.is_file() and path.resolve() == path, "missing public file")
            values = parser.file_cases(path)
            if group in {"indexed", "libraries"} and path.suffix in (".py", ".script", ".bin"):
                values = (*values, *parser.literal_source_cases(path))
            keys = {k for v in values for k in panel.keys(v, parser)}
            if group not in {"indexed", "libraries"} and not keys:
                unknown.add(path)
            rows[path] = keys
    refs = {"formal": history.formal_paths()}
    for problem in base.FIXTURES:
        refs.update(history.panel_paths(panel, problem))
    refs["transfer"] = set(base.ROOT.glob("fixtures/*/*/tree/data/*development.json"))
    require(len(refs["transfer"]) == 8, "missing transfer fixtures")
    refs["transfer"].update(base.ROOT.glob("runs/slot-*/public_research/materials/*.input"))
    gaps_kept = cold_checked = 0
    if not after:
        for name, group in history.historical_groups(reader, panel):
            paths, _, gaps = read_exposures(group, (reader.HOST,))
            if name == "formal_replication":
                cold_checked = history.verify_cold_refs(gaps)
            elif name == "formal_original":
                require(
                    len(gaps) == 268 and all(g["issue"] == "unknown_case_exposure" for g in gaps),
                    "unexpected gap in historical exposures",
                )
                gaps_kept = len(gaps)
            else:
                require(not gaps, "historical exposures changed")
            refs[name] = paths
    else:
        gaps_kept = read(PRIVATE / "preflight-exposure.json")["historical_gaps"]
    hits = {}
    for name, paths in refs.items():
        by_value = {(p.suffix, p.read_bytes()): p for p in sorted(paths)}
        data = {v for _, v in by_value}
        keys = panel.keys_for_paths(by_value.values(), parser)
        hits[name] = sorted(
            str(p.relative_to(ROOT))
            for p, vs in rows.items()
            if p in paths or p.read_bytes() in data or vs & keys
        )
    return {
        "groups": {n: len(ps) for n, ps in groups.items()},
        "reference_paths": {n: len(ps) for n, ps in refs.items()},
        "unrecognized": sorted(str(path.relative_to(ROOT)) for path in unknown),
        "runtime": dict(counters),
        "matches": hits,
        "archived_refs_verified_now": cold_checked,
        "historical_gaps": gaps_kept,
        "p7_independence": "unverified",
        "limitations": "Deliberate reuse of the earlier public cases. Historical ledgers and cold references checked at preflight only. Dynamic inputs, transformed aliases and unresolved historical endpoints remain possible.",
    }


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--after", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = inventory(args.after)
    out = PRIVATE / ("postrun-exposure.json" if args.after else "preflight-exposure.json")
    if args.check:
        require(read(out) == result, "exposure audit drift")
    else:
        save(out, result)
    print(
        result["groups"],
        {n: len(matches) for n, matches in result["matches"].items()},
        len(result["unrecognized"]),
    )
    require(
        not any(result["matches"].values()) and not result["unrecognized"],
        "review matches or unresolved records",
    )
