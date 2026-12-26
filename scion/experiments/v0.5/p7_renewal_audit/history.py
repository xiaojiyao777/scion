"""Reconcile archived index references and the seven intervening diagnostic studies."""

import json
from collections import Counter
from pathlib import Path, PosixPath

from nominate import archive
from postrun import LOG, OUT, PRIOR, STUDIES, module, p7, read, require, write

SUPPLEMENTS = {
    "continuation": (13, 6),
    "pursuit": (13, 6),
    "transfer": (13, 8),
    "focus-a": (13, 8),
    "focus-b": (13, 4),
    "handoff": (14, 4),
    "choice": (14, 4),
}


class DiagnosticRoot(PosixPath):
    """The same collector can read these studies, whose campaign parent is runs."""

    def __truediv__(self, other):
        return super().__truediv__("runs" if other == "campaigns" else other)


def supplement():
    collector = module(PRIOR / "private/p7-exposure-postrun/collect.py")
    keys, counts, gaps, rows = set(), Counter(), [], {}
    for name, (day, n) in SUPPLEMENTS.items():
        root = STUDIES / f"v05-p6-{name}-sol62-202612{day}"
        collector.ROOT = DiagnosticRoot(root)
        plan = read(root / "run-plan.json")["sequential_runs"]
        require(len(plan) == n, "diagnostic plan")
        for i, program in enumerate(plan, 1):
            ref = f"{name}-{i:02}"
            campaign = Path(program["campaign_dir"])
            state = read(root / LOG / f"{i:02}.json")["disposition"]
            require(
                program["run_ref"] == state["run_ref"]
                and program["sequence"] == i
                and campaign.parent == root / "runs"
                and campaign == Path(state["terminal_ref"]).parent,
                "diagnostic campaign mismatch",
            )
            items = collector.collect_slot(program, state, counts, gaps, keys)
            file = f"diagnostics/{ref}.json"
            write(file, items)
            rows[ref] = {
                "campaign_ref": program["run_ref"],
                "study_root": str(root),
                "exposure_record_ref": str(OUT / file),
            }
    write("diagnostics.json", rows)
    write("diagnostic-discovery.json", {"gaps": gaps, "counts": counts})
    print("diagnostics", len(rows), counts, Counter(g["issue"] for g in gaps))


def check_index(index, case, items):
    require(
        case.is_file()
        and case.resolve() == case
        and case.is_relative_to(index.parent)
        and any(x.get("ref") == str(case.relative_to(index.parent)) for x in items["entries"]),
        "archived index does not name this case",
    )


def reconcile():
    folder = PRIOR / "private/incident-archives"
    refs = read(PRIOR / "private/p7-exposure-postrun/slot-exposure-refs.json")
    rows = {x["campaign_ref"]: x for x in refs}
    original = p7.read_exposures(rows, (STUDIES.parent,))[2]
    gaps = {Path(g["evidence_ref"]): g for g in original}
    require(
        len(rows) == 300
        and len(gaps) == len(original) == 749
        and all(
            g["issue"] == "exposure_evidence_unavailable" and g["origin"] == "native_public_material_index"
            for g in original
        ),
        "second batch evidence changed",
    )
    mapping = {}
    for row in read(folder / "rehearsal.json")["rows"]:
        i = row["slot"]
        volume = folder / f"{i}.tar.zst"
        names = (folder / f"{i}.txt").read_text().splitlines()
        require(
            i in {197, 206, 215, 222}
            and row["byte_and_mode_comparison_to_original"]
            and len(names) == row["isolated_restore_members_checked"]
            and volume.stat().st_size == row["volume_bytes"],
            "incident roster",
        )
        with archive(volume) as stream:
            for member, name in zip(stream, names, strict=True):
                require(member.isreg() and member.name == name, "incident member")
                index = PRIOR / name
                if index not in gaps:
                    continue
                g = gaps[index]
                require(
                    index.parent.name == "public_research"
                    and index.parent.parent.name.startswith(f"{i}-")
                    and not index.exists()
                    and index not in mapping,
                    "wrong incident slot",
                )
                with stream.extractfile(member) as f:
                    check_index(index, Path(g["case_ref"]), json.load(f))
                mapping[index] = dict(**g, member=name, volume=str(volume), member_bytes=member.size)
    require(mapping.keys() == gaps.keys(), "unreconciled incident indexes")
    write("historical-archived-index-map.json", list(mapping.values()))
    fixed = []
    for entry in refs:
        row = dict(entry)
        if entry["exposure_record_ref"]:
            items = read(Path(entry["exposure_record_ref"]))
            changed = False
            for x in items:
                index = Path(x["evidence_ref"])
                if index in mapping:
                    item = mapping[index]
                    require(
                        item["campaign_ref"] == row["campaign_ref"] and item["case_ref"] == x["case_ref"],
                        "different archived exposure",
                    )
                    x.update(
                        original_evidence_ref=str(index),
                        archive_member=item["member"],
                        evidence_ref=item["volume"],
                    )
                    changed = True
            if changed:
                file = f"incident/{Path(entry['exposure_record_ref']).name}"
                write(file, items)
                row["exposure_record_ref"] = str(OUT / file)
        fixed.append(row)
    require(
        not p7.read_exposures({r["campaign_ref"]: r for r in fixed}, (STUDIES.parent,))[2],
        "reconciled second batch still missing cases",
    )
    write("historical-second-refs.json", fixed)
    print("second batch archive links", len(mapping), "remaining", 0)
