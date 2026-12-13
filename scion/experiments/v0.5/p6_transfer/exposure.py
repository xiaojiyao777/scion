"""Evaluator-only overlap check for the four transfer pairs.

Use only the sealed inventories. Read cold index references from their volumes
without reconstructing the original campaign or replaying its trace collector.
No private example, normalized value or expected answer goes into the report.
"""

import argparse
import importlib.util
import json
import os
import subprocess
import tarfile
from collections import Counter
from pathlib import Path

import study
from scion.config.split_manifest import SplitManifest
from scion.protocol.experiment.selection import resolve_case_path_details
from tools.p7_confirmation_audit import read_exposures

P6 = study.P6
ROOT = study.ROOT
PRIVATE = P6 / "private"
OUTPUT = ROOT / "private/exposure"
POSTRUN = PRIVATE / "p7-exposure-postrun"
COLD = PRIVATE / "incident-archives"


def require(condition, issue):
    if not condition:
        raise ValueError(issue)


def sealed_reader():
    spec = importlib.util.spec_from_file_location(
        "planned", PRIVATE / "audit-p7-planned-exposure.py"
    )
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return reader


def verify_cold_refs(gaps):
    pending = {}
    for gap in gaps:
        require(
            gap["issue"] == "exposure_evidence_unavailable"
            and gap["origin"] == "native_public_material_index",
            "Unexpected gap in replication inventory",
        )
        path = Path(gap["evidence_ref"])
        key = str(path.relative_to(P6))
        case = Path(gap["case_ref"])
        require(key not in pending and case.is_file(), "Missing archive inventory source")
        pending[key] = case
    if not pending:
        return 0
    count = 0
    for slot in (197, 206, 215, 222):
        members = set((COLD / f"{slot}.txt").read_text().splitlines())
        if not members.intersection(pending):
            continue
        with subprocess.Popen(
            ["zstd", "-dcq", "--", str(COLD / f"{slot}.tar.zst")], stdout=subprocess.PIPE
        ) as proc:
            with tarfile.open(fileobj=proc.stdout, mode="r|", bufsize=2**20) as volume:
                for item in volume:
                    require(item.isreg() and item.name in members, "Unexpected archive member")
                    members.remove(item.name)
                    if item.name not in pending:
                        continue
                    case = pending.pop(item.name)
                    base = (P6 / item.name).parent
                    entries = json.load(volume.extractfile(item))["entries"]
                    require(
                        any(
                            e["kind"] == "input"
                            and e.get("availability") == "available"
                            and base / e["ref"] == case
                            and e["bytes"] == case.stat().st_size
                            for e in entries
                        ),
                        "Cold index does not support the recorded input",
                    )
                    count += 1
            proc.stdout.read()
            require(proc.wait() == 0 and not members, "Incomplete archive")
    require(not pending, "Unverified archived evidence")
    return count


def historical_groups(reader, panel):
    ledger_paths = set(study.read(PRIVATE / "exposure-index.json")["historical_case_ledger_refs"])
    for record in study.read(panel.FREEZE / "exposure-audit.json").values():
        ledger_paths.update(record["known_case_ledger_paths"])
    prior = {i: {"exposure_record_ref": p} for i, p in enumerate(sorted(ledger_paths))}
    yield "known_earlier_exposure", prior
    for name, ref in (
        ("formal_original", reader.HISTORICAL / "reconciled-slot-exposure-refs.json"),
        ("formal_replication", POSTRUN / "slot-exposure-refs.json"),
    ):
        records = {r["campaign_ref"]: r for r in study.read(ref)}
        require(len(records) == 300, "Missing historical assignment")
        yield name, records


def formal_paths():
    selected = set()
    for problem, count in (("cvrp", 25), ("warehouse", 47)):
        src = P6 / "inputs" / problem
        dst = ROOT / "inputs" / problem
        for name in ("split.yaml", "open-protocol.yaml", "seeds.yaml"):
            require(
                (src / name).read_bytes().replace(bytes(P6), bytes(ROOT))
                == (dst / name).read_bytes(),
                "Formal configuration drift",
            )
        split = SplitManifest.from_yaml(dst / "split.yaml")
        paths = {
            Path(ref)
            for refs in (split.canary, split.screening, split.validation, split.frozen)
            for ref in refs
        }
        require(len(paths) == count, "Unexpected formal split size")
        for path in paths:
            require(
                path.resolve(strict=True) == path
                and path.is_relative_to(dst / "formal-data")
                and path.read_bytes() == (src / path.relative_to(dst)).read_bytes(),
                "Formal instance substitution",
            )
        selected.update(paths)
    return selected


def panel_paths(panel, problem):
    directory = panel.FREEZE / problem
    workspace = study.read(panel.FREEZE / f"{problem}-fixed-funnel-preflight.json")[
        "baseline_source"
    ]
    split = SplitManifest.from_yaml(directory / "split.yaml")
    retained = SplitManifest.from_yaml(directory / "retained-split.yaml")
    for label, manifest, refs in (
        ("development", split, [*split.canary, *split.screening, *split.validation]),
        ("frozen", split, split.frozen),
        ("retained", retained, retained.frozen),
    ):
        paths = set()
        for ref in refs:
            item = resolve_case_path_details(
                ref, workspace=workspace, safe_data_roots=manifest.safe_data_roots
            )
            require(item.safe and Path(item.resolved).is_file(), "Unresolved panel input")
            paths.add(Path(item.resolved))
        if label != "development":
            require(
                len(paths) == 12 and all(p.is_relative_to(directory) for p in paths),
                "Unexpected independent panel scope",
            )
        yield f"p7_{problem}_{label}", paths


def new_rows(panel, parser):
    rows = {}
    for case in study.cases().values():
        for role in ("prior", "current"):
            directory = study.fixture(case, role)
            path = directory / "tree" / study.FIXTURES[case["problem"]]
            require(
                path.resolve(strict=True) == path and study.read(path) == case[role],
                "Staged public instance mismatch",
            )
            if role == "current":
                require(
                    study.read(directory / "question.json")
                    == {"current_question": case["question"], "observations": []},
                    "Question drift",
                )
            keys = set(panel.keys(case[role], parser))
            require(
                keys and not any(keys & old for old in rows.values()),
                "Unsupported or duplicate prior/current input",
            )
            rows[path] = keys
    require(len(rows) == 8, "Missing transfer fixtures")
    return rows


def main(check):
    reader = sealed_reader()
    panel = reader.evaluator()
    parser = panel.normalize_module()
    rows = new_rows(panel, parser)
    results = {}
    matches = {str(p.relative_to(ROOT)): [] for p in rows}

    def compare(name, paths, strict=False):
        observed = {}
        for p in sorted(paths):
            require(p.is_file(), "Missing exposure evidence")
            observed.setdefault((p.suffix, p.read_bytes()), p)
        if strict:
            require(
                all(len(parser.file_cases(p)) == 1 for p in paths),
                "Unsupported formal or panel instance",
            )
        keys = panel.keys_for_paths(observed.values(), parser)
        data = {b for _, b in observed}
        results[name] = {
            "paths": len(paths),
            "distinct_contents": len(data),
            "normalized_keys": dict(sorted(Counter(k[0] for k in keys).items())),
        }
        for p, own_keys in rows.items():
            if p in paths or p.read_bytes() in data or own_keys & keys:
                matches[str(p.relative_to(ROOT))].append(name)

    gaps_kept = cold_checked = 0
    for name, group in historical_groups(reader, panel):
        paths, _, gaps = read_exposures(group, (reader.HOST,))
        if name == "formal_replication":
            cold_checked = verify_cold_refs(gaps)
        elif name == "formal_original":
            require(
                len(gaps) == 268
                and all(
                    g["origin"] == "missing_native_formal_endpoint"
                    and g["issue"] == "unknown_case_exposure"
                    for g in gaps
                ),
                "Historical gap drift",
            )
            gaps_kept = len(gaps)
        else:
            require(not gaps, "Earlier inventory gaps")
        compare(name, paths)
        results[name]["records"] = len(group)
    compare("relocated_formal", formal_paths(), strict=True)
    for problem in study.FIXTURES:
        for name, paths in panel_paths(panel, problem):
            compare(name, paths, strict=True)
    report = {
        "scope": "Only the eight public prior/current inputs. No provider calls, solver runs or P7 decisions.",
        "origin": "Problem-specific synthetic paired cases constructed in cvrp.py and warehouse.py",
        "comparison": "Recorded paths, exact file bytes, existing structured/TSPLIB/literal normalizer including CVRP relative coordinates and Warehouse lock-label equivalence",
        "inventory": results,
        "archived_evidence_refs_verified": cold_checked,
        "unknown_historical_endpoints": gaps_kept,
        "p7_independence": "unverified",
        "limits": "Unknown endpoints, arbitrary encodings, semantic aliases and dynamic generation remain outside this check. Fresh runtime exposures must be counted separately.",
        "matches_by_public_input": matches,
    }
    path = OUTPUT / "preflight.json"
    if check:
        require(study.read(path) == report, "Exposure audit drift")
    else:
        study.save(path, report)
    require(not any(matches.values()), "Known instance overlap")
    print("Verified eight staged inputs against recorded populations. No known conflicts.")


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    main(cli.parse_args().check)
