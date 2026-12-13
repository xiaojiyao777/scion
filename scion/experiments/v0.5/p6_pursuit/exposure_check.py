"""Evaluator-only inventory. Inspect declared study records, never provider prompts."""

import argparse
import os
from collections import Counter

from pursuit import EXEC, PRIVATE, ROOT, base, cases, fixture, library, read, save
from tools.p7_confirmation_audit import read_exposures

import exposure as history  # isort: skip


def inventory(after):
    history.ROOT = ROOT
    reader = history.sealed_reader()
    panel = reader.evaluator()
    parser = panel.normalize_module()
    groups = {}
    groups["staged"] = set()
    groups["libraries"] = set()
    unknown = []
    for key, c in cases().items():
        path = fixture(key) / "tree" / base.FIXTURES[c["problem"]]
        assert read(path) == c["instance"]
        groups["staged"].add(path)
        for item in read(library(key) / "index.json")["entries"]:
            p = library(key) / item["ref"]
            assert p.is_file() and p.resolve() == p and p.is_relative_to(library(key))
            groups["libraries"].add(p)
            if item["kind"] == "input" and not parser.file_cases(p):
                unknown.append(str(p.relative_to(ROOT)))
    groups["cli"] = set(
        (PRIVATE / "exercise").glob("*/*/public_research/observation-*/input/instance.json")
    )
    assert len(groups["cli"]) == 18
    counters = Counter()
    if after:
        assert (EXEC / "batch-terminal.json").is_file() and not (EXEC / "active-slot.json").exists()
        groups["real_inputs"] = set()
        groups["indexed"] = set()
        for row in read(EXEC / "results.json")["dispositions"]:
            if row["disposition"] == "not_run":
                continue
            public = ROOT / "runs" / row["run_ref"] / "public_research"
            for idx in [
                *sorted(public.glob("session-*-index.json")),
                public / "continuity/index.json",
            ]:
                if not idx.is_file():
                    unknown.append(str(idx.relative_to(ROOT)))
                    continue
                for entry in read(idx)["entries"]:
                    if entry.get("availability") == "unavailable":
                        counters["unavailable"] += 1
                        continue
                    p = idx.parent / entry["ref"]
                    assert (
                        p.resolve(strict=True) == p
                        and p.is_relative_to(public)
                        and p.stat().st_size == entry["bytes"]
                    )
                    groups["indexed"].add(p)
                    if entry["kind"] == "input" and not parser.file_cases(p):
                        unknown.append(str(p.relative_to(ROOT)))
            for p in public.glob("observation-*/record.json"):
                d = p.parent
                rec = read(p)
                if not rec["usage"].get("subject", {}).get("started"):
                    continue
                req = read(d / "public_request.json")
                path = d / "input/instance.json"
                if not path.is_file():
                    unknown.append(str(path.relative_to(ROOT)))
                    continue
                assert (
                    read(path)
                    == read(public / req["input_ref"])
                    == read(d / "input/request.json")["instance"]
                )
                if rec["usage"].get("checker", {}).get("started"):
                    assert read(path) == read(d / "checker_input/request.json")["instance"]
                    counters["checker"] += 1
                groups["real_inputs"].add(path)
                counters["subject"] += 1
    rows = {}
    for group, paths in groups.items():
        for path in paths:
            assert path.is_file() and path.resolve() == path
            values = parser.file_cases(path)
            if group in {"indexed", "libraries"} and path.suffix in (".py", ".script", ".bin"):
                values = (*values, *parser.literal_source_cases(path))
            keys = {k for v in values for k in panel.keys(v, parser)}
            if group not in {"indexed", "libraries"} and not keys:
                unknown.append(str(path.relative_to(ROOT)))
            rows[path] = keys
    refs = {"formal": history.formal_paths()}
    for problem in base.FIXTURES:
        refs.update(history.panel_paths(panel, problem))
    # Natural-predecessor inputs are intentionally exposed. Check other panels separately.
    refs["transfer"] = {p for p in base.ROOT.glob("fixtures/*/*/tree/data/*development.json")}
    assert len(refs["transfer"]) == 8
    refs["transfer"].update(base.ROOT.glob("runs/slot-*/public_research/materials/*.input"))
    gaps_kept = cold_checked = 0
    if not after:
        for name, group in history.historical_groups(reader, panel):
            paths, _, gaps = read_exposures(group, (reader.HOST,))
            if name == "formal_replication":
                cold_checked = history.verify_cold_refs(gaps)
            elif name == "formal_original":
                assert len(gaps) == 268 and all(g["issue"] == "unknown_case_exposure" for g in gaps)
                gaps_kept = len(gaps)
            else:
                assert not gaps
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
        "unrecognized": sorted(unknown),
        "runtime": counters,
        "matches": hits,
        "archived_refs_verified_now": cold_checked,
        "historical_gaps": gaps_kept,
        "p7_independence": "unverified",
        "limitations": "Structured data, known normalizers and static literals only. Unknown historical endpoints, transformed aliases and dynamic synthesis remain possible.",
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
        assert read(out) == result
    else:
        save(out, result)
    print(
        result["groups"],
        {name: len(matches) for name, matches in result["matches"].items()},
        len(result["unrecognized"]),
    )
    assert not any(result["matches"].values()) and not result["unrecognized"]
