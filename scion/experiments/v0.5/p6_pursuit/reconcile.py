"""Reproduce the overlap of two sealed readings. Semantics are documented in the report."""

import argparse
import os

from audit import REVIEW, audit
from pursuit import ROOT, read, save
from tools.p6_material_reuse import require


def compare(rows, key):
    """Keep both values in A/B order when the readings differ."""
    a, b = (row[key] for row in rows)
    return a if a == b else [a, b]


def merge():
    labels = {v: k for k, v in read(REVIEW / "map.json").items()}
    readings = {}
    quotes = 0
    for phase in ("quality", "process"):
        readings[phase] = []
        for side in ("a", "b"):
            name = f"{phase}-{side}"
            path = REVIEW / f"{name}.json"
            report = audit(REVIEW, path, phase)
            require(report == read(REVIEW / f"{name}-audit.json"), "changed review")
            for r in report.values():
                for anchor in [r["quote"], *r["chain_quotes"]]:
                    if anchor:
                        require(
                            anchor["matches_within_response"] == 1, "non-unique quote"
                        )
                        quotes += 1
            readings[phase].append({r["id"]: r for r in read(path)})

    rows = []
    for row in read(ROOT / "run-plan.json")["sequential_runs"]:
        name = row["run_ref"]
        label = labels[name]
        q = [s[label] for s in readings["quality"]]
        p = [s[label] for s in readings["process"]]
        # Shared event IDs still require a separate reading of both stated motivations.
        common = sorted(set(p[0]["actions"]) & set(p[1]["actions"]))
        rows.append(
            {
                "run_ref": name,
                "label": label,
                "pair": row["pair"],
                "role": row["role"],
                "quality": compare(q, "quality"),
                "claim_at": compare(q, "claim_at"),
                "guesses": [r["guess"] for r in q],
                "use": [r["use"] for r in p],
                "actions": [r["actions"] for r in p],
                "old_statement": [r["old_claim"] for r in p],
                "delivery": [r["delivery"] for r in p],
                "condition": [r["condition"] for r in p],
                "common": common,
                "same_earliest": p[0]["actions"][0] == p[1]["actions"][0]
                if common
                else None,
                "ending": compare(p, "ending"),
                "chains": [r["chains"] for r in p],
            }
        )
    return {"rows": rows, "verified_quotes": quotes}


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = REVIEW / "reconciled.json"
    result = merge()
    if args.check:
        require(result == read(path), "reconciliation changed")
    else:
        save(path, result)
    for r in result["rows"]:
        print(r["run_ref"], r["quality"], r["use"], r["common"], r["ending"])
