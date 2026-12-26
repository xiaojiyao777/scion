"""Check actual same-slot panel resolution against the entire registered exposure set."""

from collections import Counter
from pathlib import Path

from audit import OLD, RESERVED
from postrun import (
    LOG,
    OUT,
    PANEL,
    PRIOR,
    ROOT,
    STUDIES,
    module,
    p6,
    p7,
    read,
    require,
    write,
)


def ledger(path):
    rows = read(path)
    indexed = {r["campaign_ref"]: r for r in rows}
    require(len(indexed) == len(rows) == 300, "partial or duplicate historical ledger")
    return indexed


def exposure():
    prep = module(PRIOR / "private/audit-p7-planned-exposure.py")
    prep.ROOT, prep.PRIVATE = ROOT, ROOT / "private"
    _, _, configs, index, _ = prep.planned_exposure()
    archive = read(PANEL / "exposure-audit.json")
    refs = set(index["historical_case_ledger_refs"])
    for value in archive.values():
        refs.update(value["known_case_ledger_paths"])
    first = OLD / "private/p7-exposure-postrun"
    current = read(OUT / "handoff.json")["research_rows"]
    research = {r["campaign_ref"]: r for r in current}
    require(
        len(research) == 300
        and all(r["exposure_record_ref"] and r["planned_exposure_record_ref"] for r in current),
        "incomplete actual or planned ledger",
    )
    sources = {
        "registered_history": {
            f"prior-{i}": {"exposure_record_ref": f} for i, f in enumerate(sorted(refs))
        },
        "first": ledger(first / "reconciled-slot-exposure-refs.json"),
        "second": ledger(OUT / "historical-second-refs.json"),
        "diagnostics": read(OUT / "diagnostics.json"),
        "third": research,
    }
    paths, payloads, unknown, inventory = {}, {}, [], {}
    for section, records in sources.items():
        known, raw, gaps = p7.read_exposures(records, (STUDIES.parent,))
        paths.update(known)
        payloads.update(raw)
        unknown.extend(gaps)
        inventory[section] = {
            "records": len(records),
            "paths": len(known),
            "gaps": Counter(g["issue"] for g in gaps),
        }
        write(f"reader/{section}.json", gaps)
    old_paths = {g["case_ref"] for g in read(first / "unresolved-endpoint-proof-audit.json")["endpoints"]}
    require(
        {x["case_ref"] for x in read(OUT / "reader/first.json")} == old_paths and len(old_paths) == 268,
        "changed unresolved first-batch references",
    )
    manifest = read(ROOT / "private/candidate-source-and-inputs.json")
    source = {ROOT / "source" / f for f in manifest["source"]["files"]}
    inputs = {ROOT / f for f in manifest["inputs"]} | set(configs)
    reserved = {slot["campaign_ref"] for slot in read(ROOT / "p7-preallocation.json")["reservations"]}
    actual = {
        Path(r[key])
        for r in current
        if r["campaign_ref"] in reserved
        for key in ("initial_tree_ref", "terminal_champion_tree_ref")
    }
    trees = {p for tree in actual for p in tree.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    require(
        len(actual) == 12 and len(source) == 1054 and len(inputs) == 101, "unexpected preflight closure"
    )
    for p in sorted(source | inputs | trees):
        require(p.resolve() == p and p.is_file(), "frozen file unavailable")
        evidence = {
            "case_ref": str(p),
            "origin": "reserved_solver" if p in trees else "frozen_input_closure",
            "exposure_kind": "available",
            "evidence_ref": str(p),
        }
        paths.setdefault(p, evidence)
        payloads.setdefault(p.read_bytes(), evidence)
    inventory["extra"] = {
        "frozen_source": len(source),
        "inputs": len(inputs),
        "reserved_trees": len(actual),
        "reserved_files": len(trees),
        "total_paths": len(paths),
    }
    panel = prep.evaluator()
    normalized = panel.keys_for_paths((p for p in paths if p.is_file()), panel.normalize_module())
    inventory["extra"]["normalization_keys"] = len(normalized)
    write("population-input-summary.json", inventory)
    return (paths, payloads, unknown), normalized, inventory


def check_comparisons(exposures, keys, plans):
    reader = module(PRIOR / "private/p7-exposure-postrun/collect.py")
    checks = {}
    for plan in plans:
        n = plan["sequence"]
        args = plan["problem"], Path(plan["candidate_source"]), Path(plan["comparator_source"])
        inventory = reader.check_panel(*args, exposures, keys)
        mechanical = reader.check_panel(*args, (*exposures[:2], []), keys)
        grids, _ = p7.planned_budget(plan)
        native = p7.population_audit(plan, grids, exposures, (STUDIES.parent,))
        require(
            inventory["native_status"] == native["status"]
            and len(native["evidence_gaps"]) == inventory["evidence_gaps"]
            and inventory["paired_case_paths_checked"] == native["cases_checked"],
            "frozen grid differs from actual resolution",
        )
        write(f"reader/panel-{n:03}.json", native)
        checks[str(n)] = {"global": inventory, "readable_only_not_for_admission": mechanical}
    return checks


def dispositions(plans, nominations):
    by_row = {p["sequence"]: p for p in plans}
    require(
        len(by_row) == len(plans)
        and set(by_row)
        == {n["sequence"] for n in nominations if n["reserved"] and n["nomination_status"] == "nominated"},
        "substitute or missing nomination",
    )
    records = []
    for i, n in enumerate(nominations, 1):
        require(i == n["sequence"] and n["reserved"] == (i in RESERVED), "reservation order")
        if i not in by_row:
            records.append(
                {
                    "sequence": i,
                    "campaign_ref": n["campaign_ref"],
                    "nomination_status": n["nomination_status"],
                    "confirmation_status": "not_allocated"
                    if n["nomination_status"] == "nominated"
                    else n["nomination_status"],
                }
            )
            continue
        p = by_row[i]
        require(
            n["campaign_ref"] == p["campaign_ref"] and n["candidate_source"] == p["candidate_source"],
            "candidate differs from original slot",
        )
        grids, budget = p7.planned_budget(p)
        pending = {
            "comparison_ref": p["comparison_ref"],
            "launch_disposition": "not_run",
            "reason_codes": ["historical_case_exposure_unverified", "reviews_pending_at_preflight"],
        }
        outcome = p7.read_confirmation(p, pending, grids, budget, (STUDIES.parent,))
        records.append(
            {
                "sequence": i,
                "campaign_ref": n["campaign_ref"],
                "nomination_status": "nominated",
                "confirmation_status": "not_run",
                "confirmation": outcome,
            }
        )
    return records


def population(rows):
    original = p6.handoff(
        read(ROOT / "declaration.json"),
        read(ROOT / "assignment.json"),
        read(ROOT / LOG / "results.json"),
        read(OUT / "handoff-evidence.json")[:165],
    )
    require(
        all(x["terminal_class"] == "not_run" for x in original["research_rows"][165:])
        and original["research_rows"][:165] == read(OUT / "handoff.json")["research_rows"][:165],
        "changed first terminal",
    )
    write("original-interrupted-handoff.json", original)
    exposures, keys, counts = exposure()
    plans = read(OUT / "checked-comparisons.json")["comparison_plans"]
    checks = check_comparisons(exposures, keys, plans)
    write("panel-summary.json", checks)
    require(len(rows) == len(read(OUT / "nominations.json")) == 300, "missing row")
    results = dispositions(plans, read(OUT / "nominations.json"))
    write("confirmation-dispositions.json", results)
    budget = Counter()
    for plan in plans:
        budget.update(p7.planned_budget(plan)[1])
        budget["outer_hardwall_sec"] += plan["outer_hardwall_sec"]
    require(
        all(
            r["global"]["native_status"] == "unverified"
            and r["global"]["normalized_panel_conflicts"] == 0
            and r["global"]["normalization_unavailable"] == 0
            for r in checks.values()
        ),
        "recheck population before issuing a disposition",
    )
    summary = {
        "scope": "Amended 165 + 135 settlement. Entries from both terminals kept separately.",
        "inventory": counts,
        "nomination": read(OUT / "nomination-summary.json"),
        "observations": read(OUT / "observations.json"),
        "panels": checks,
        "worst_case": budget,
        "confirmation_status": Counter(r["confirmation_status"] for r in results),
        "actual_confirmations": 0,
        "solver_launches": 0,
        "provider_calls": 0,
        "admission": False,
        "independence": "unverified",
        "effect": "untested",
    }
    write("summary.json", summary)
    print(summary)
