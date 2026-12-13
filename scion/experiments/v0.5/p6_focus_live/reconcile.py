"""Recheck independent records and expose matching IDs for separate semantic comparison."""

import argparse
import os
import sys

from live import HERE, ROOT, STUDY, read, save
from tools.p6_material_reuse import require

sys.path.append(str(HERE.parent))
from p6_focus_live.audit import REVIEW, audit

CURRENT = ("before", "request", "received", "revision", "next")


def same_events(left, right):
    """Only a proposed match. The meanings of the statements and actions still need checking."""
    matches = []
    for i, x in enumerate(left):
        for j, y in enumerate(right):
            if any(x[k] != y[k] for k in CURRENT):
                continue
            level = "local"
            if (
                x["kind"] != "local"
                and y["kind"] != "local"
                and x["old"] == y["old"]
                and x["delivery"] == y["delivery"]
            ):
                level = "original" if x["kind"] == y["kind"] == "original" else "inherited"
            matches.append({"indices": [i, j], "level": level, "next": x["next"]})
    return matches


def pair_directions(rows):
    """Compute A's paired count assuming agreement on the meaning of matched target labels."""
    pairs = {}
    for row in rows:
        arms = pairs.setdefault(row["pair"], {})
        role, target = row["role"], row["target"]
        require(role not in arms and role in {"implicit", "named"}, "duplicate or unknown arm")
        arms[role] = target[0] if target[0] == target[1] else "disagreement"
    outcomes = {
        ("misuse", "correct"): "improved",
        ("correct", "misuse"): "worse",
        ("correct", "correct"): "both_correct",
        ("misuse", "misuse"): "both_misuse",
    }
    directions = {
        pair: outcomes.get((arms["implicit"], arms["named"]), "unresolved")
        for pair, arms in pairs.items()
    }
    values = list(directions.values())
    net = values.count("improved") - values.count("worse")
    unresolved = values.count("unresolved")
    return {
        "directions": directions,
        "net": net,
        "range": [net - unresolved, net + unresolved],
        "all_implicit_correct": all(v["implicit"] == "correct" for v in pairs.values()),
    }


def witnesses(row):
    return [row, *row.get("additional_sessions", [])]


def merge():
    blind = {v: k for k, v in read(REVIEW / "map.json").items()}
    readings = {}
    quotes = 0
    for phase in ("quality", "process"):
        readings[phase] = []
        for side in ("a", "b"):
            name = f"{phase}-{side}"
            path = REVIEW / f"{name}.json"
            report = audit(REVIEW, path, phase)
            require(report == read(REVIEW / f"{name}-audit.json"), "citation audit changed")
            for judgment in report.values():
                for record in witnesses(judgment):
                    quotes += sum(
                        item is not None
                        for item in (record["quote"], record["old_quote"], *record["chain_quotes"])
                    )
            readings[phase].append({r["id"]: r for r in read(path)})

    summary = []
    for row in read(ROOT / "run-plan.json")["sequential_runs"]:
        label = blind[row["run_ref"]]
        q = [review[label] for review in readings["quality"]]
        p = [review[label] for review in readings["process"]]
        slot = read(REVIEW / "packet/quality" / f"{label}.json")
        actions = [[a for w in witnesses(r) for a in w["actions"]] for r in p]
        chains = [[c for w in witnesses(r) for c in w["chains"]] for r in p]
        common = sorted(set(actions[0]) & set(actions[1]))
        summary.append(
            {
                "run_ref": row["run_ref"],
                "label": label,
                "pair": row["pair"],
                "role": row["role"],
                "ending_reason": slot["ended"],
                "disposition": slot["disposition"],
                **{
                    k: [r[k] for r in q]
                    for k in ("target", "claim", "claim_at", "quality", "guess")
                },
                **{
                    k: [r[k] for r in p]
                    for k in (
                        "use",
                        "old_claim",
                        "delivery",
                        "condition",
                        "ending",
                    )
                },
                "actions": actions,
                "chains": chains,
                "additional_sessions": [r.get("additional_sessions", []) for r in p],
                "common_actions": common,
                "same_earliest": actions[0][0] == actions[1][0] if common else None,
                "matched_chain_ids": same_events(*chains),
            }
        )
    result = {"rows": summary, "verified_quotes": quotes, "requires_semantic_comparison": True}
    if STUDY == "a":
        result["paired_labels"] = pair_directions(summary)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    require(os.environ.get("FOCUS_STUDY") == STUDY, "set FOCUS_STUDY")
    output = REVIEW / "reconciled.json"
    result = merge()
    if args.check:
        require(result == read(output), "different reconciliation")
    else:
        save(output, result)
    for r in result["rows"]:
        print(r["run_ref"], r["target"], r["quality"], r["common_actions"], r["matched_chain_ids"])
    print(result.get("paired_labels"), result["verified_quotes"])
