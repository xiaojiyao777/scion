"""Read the sealed 165 + 135 slots, without joining or modifying their terminals."""

import argparse
import importlib.util
import json
import os
from collections import Counter
from pathlib import Path

from audit import ROOT, STUDIES, allocated, driver, durable_sides, p7, read, require
from tools import p6_mechanism_study as p6

SEGMENT = STUDIES / "v05-p6-renewal-segment-sol62-20261219"
PRIOR = STUDIES / "v05-p6-formal-replication-sol62-20261208"
OUT = STUDIES / "v05-p7-renewal-postrun-20261226"
PANEL = STUDIES.parent / "scion-experiment-inputs/v05-p7-private-confirmation-20261201"
HERE = Path(__file__).resolve().parent
LOG = Path("operator/execution")


def module(path):
    path = Path(path)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def write(name, data):
    """Exclusive creation or byte-exact recheck of our own output, never replace."""
    path = OUT / name
    require(path.is_relative_to(OUT) and path.resolve() == path, "unsafe report path")
    raw = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        require(path.read_bytes() == raw, f"replay differs at {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(raw)


def shifted(original, local):
    """The only permitted substitutions in an amended execution row."""
    before = original["campaign_dir"]
    after = before.replace(str(ROOT), str(SEGMENT), 1)
    changes = {
        key: original[key].replace(str(ROOT), str(SEGMENT), 1)
        for key in ("operator_log_root", "operator_source_retention_root")
    }
    return {
        **original,
        **changes,
        "campaign_dir": after,
        "sequence": local,
        "original_sequence": original["sequence"],
        "argv": [after if arg == before else arg for arg in original["argv"]],
        "environment": {**original["environment"], "TMPDIR": str(SEGMENT / "tmp")},
    }


def slots():
    plan = read(ROOT / "run-plan.json")["sequential_runs"]
    allocated(plan, read(ROOT / "p7-preallocation.json")["reservations"])
    require(len(plan) == len({x["run_ref"] for x in plan}) == 300, "allocation")
    rows = []
    for root, start, size, stop in ((ROOT, 0, 165, "operator_interrupt"), (SEGMENT, 165, 135, None)):
        runs = read(root / "run-plan.json")["sequential_runs"]
        states = read(root / LOG / "results.json")["dispositions"]
        terminal = read(root / LOG / "batch-terminal.json")
        require(
            len(runs) == len(states) == 300 - start
            and terminal["started"] == size
            and terminal["stop_reason"] == stop
            and terminal["finished_utc"]
            and terminal["dispositions"] == Counter(d["disposition"] for d in states),
            "unexpected segment termination",
        )
        for i, (program, state) in enumerate(zip(runs, states, strict=True), 1):
            original = plan[start + i - 1]
            require(
                original["sequence"] == start + i
                and state["run_ref"] == original["run_ref"]
                and program == (shifted(original, i) if start else original),
                "slot drift",
            )
            if i > size:
                require(
                    state["disposition"] == "not_run"
                    and not state["terminal_ref"]
                    and not Path(program["campaign_dir"]).exists(),
                    "overlapping segments",
                )
                continue
            slot = root / LOG / f"{i:02}.json"
            require(
                read(slot)["disposition"] == state
                and state["disposition"] != "not_run"
                and Path(state["terminal_ref"]).parent == Path(program["campaign_dir"])
                and Path(program["campaign_dir"]).parent == root / "campaigns",
                "unbound terminal or campaign",
            )
            rows.append((start + i, root, program, state))
    return rows


def collect(rows):
    reader = module(PRIOR / "private/p7-exposure-postrun/collect.py")
    bindings = read(ROOT / "operator/durable-case-binding.json")["problems"]
    by_case = {k: {x["path"]: x for x in v["cases"]} for k, v in bindings.items()}
    counts, kinds, keys, gaps = Counter(), Counter(), set(), []
    for seq, root, prog, state in rows:
        problem = prog["stratum"].split("/")[0]
        campaign = Path(prog["campaign_dir"])
        reader.ROOT = root
        issues = []
        entries = reader.collect_slot(prog, state, counts, issues, keys)
        # The December 8 reader assumes all paths lie under its own study.
        # Validate each shared endpoint against the ORIGINAL read-only grid.
        formal, shared = {}, Counter()
        for metric in sorted((campaign / "metrics").glob("*.json")):
            raw = read(metric)
            n = durable_sides(raw, by_case[problem], ROOT / "inputs" / problem / "formal-data")
            if root == SEGMENT:
                shared[str(metric)] += n
            used = {v["case"] for k in ("pairs", "failures") for v in raw.get(k, [])}
            for case in raw["case_ids"]:
                kind = "executed" if case in used else "available"
                formal.setdefault(
                    (case, kind),
                    {
                        "case_ref": case,
                        "exposure_kind": kind,
                        "origin": "native_formal_metric_case",
                        "evidence_ref": str(metric),
                    },
                )
        expected = Counter(g["evidence_ref"] for g in issues if g["issue"] == "invalid_case_path")
        require(shared == expected, "unbound cross-root case reference")
        if root == SEGMENT:
            excluded = [x for x in entries if x["origin"] == "invalid_case_path"]
            require({x["evidence_ref"] for x in excluded} == set(shared), "cross-root ledger mismatch")
            entries = [x for x in entries if x["origin"] != "invalid_case_path"] + list(formal.values())
            counts["validated_shared_input_sides"] += shared.total()
        else:
            require(
                [x for x in entries if x["origin"] == "native_formal_metric_case"] == list(formal.values()),
                "native case classification mismatch",
            )
        gaps.extend(g for g in issues if g["issue"] != "invalid_case_path")
        kinds.update(x["exposure_kind"] for x in entries)
        write(f"rows/{seq:03}.json", entries)
    write("discovery-gaps.json", gaps)
    report = {
        "counts": counts,
        "rows_by_kind": kinds,
        "issues": Counter(x["issue"] for x in gaps),
        "required": Counter(x["issue"] for x in gaps if x["required_for_exposure_reconciliation"]),
    }
    write("observations.json", report)
    print(report)


def main():
    os.umask(0o077)
    require(
        __debug__
        and all(Path(m.__file__).resolve().is_relative_to(ROOT / "source/scion") for m in (driver, p6, p7)),
        "use the frozen P6 toolchain without -O",
    )
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("collect", "nominate", "population", "history", "prepare"))
    args = cli.parse_args()
    rows = slots()
    if args.phase == "collect":
        collect(rows)
    elif args.phase == "prepare":
        from prepare_checks import prepare

        prepare(rows)
    elif args.phase == "history":
        from history import reconcile, supplement

        reconcile()
        supplement()
    elif args.phase == "nominate":
        from nominate import nominate

        nominate(rows)
    else:
        from population import population

        population(rows)


if __name__ == "__main__":
    main()
