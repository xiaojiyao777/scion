"""Post-review accounting. Same-witness decisions come from the chair's manual comparison."""

import json
from collections import Counter
from pathlib import Path

from packets import REVIEW, allocation
from seal import KEYS, RECORDS, SIDES, verify
from tools.p6_loop_evidence import binary, read, require, same


def joint(a, b, shared):
    if a == b and a in ("N", "-"):
        return a
    if a == b == "Y" and shared:
        return "Y"
    return "?"


def first(rows, n):
    attempts = [r for r in rows if r.get("main")]
    result = []
    for i in range(1, n + 1):
        local = [r for r in attempts if i in r["positions"]]
        valid = [r for r in local if r.get("receipt")]
        result.append(
            [
                local[0]["turn"] if local else None,
                local[0].get("receipt") if local else None,
                valid[0]["turn"] if valid else None,
                valid[0]["receipt"] if valid else None,
            ]
        )
    return result


def compare_receipts(rows):
    """Do not pool sessions. Different budget reservations are different conditions."""
    pairs = []
    for r in rows:
        if r.get("role") != "draft" or not r.get("receipt"):
            continue
        others = [
            s
            for s in rows
            if s.get("receipt")
            and s["positions"] == r["positions"]
            and (
                (s["role"] == "current" and s["session"] + 1 == r["session"])
                or (s["role"] == "base" and s["session"] == r["session"])
            )
        ]
        for b in others:
            pairs.append(
                {
                    "baseline": b["turn"],
                    "draft": r["turn"],
                    "role": b["role"],
                    "comparable_reservations": all(
                        same(b[f], r[f]) for f in ("limits", "settings", "seed")
                    ),
                }
            )
    return pairs


def counts(votes):
    out = {}
    for key in KEYS:
        c = Counter(v[key] for v in votes)
        out[key] = {
            "support": c["Y"],
            "upper": c["Y"] + c["?"],
            "unresolved": c["?"],
            "n": len(votes) - c["-"],
        }
    return out


def reconcile():
    for final in (False, True):
        stage = "final" if final else "initial"
        closed = read(RECORDS, stage + "-closed.json")
        for s in SIDES:
            require(same(verify(s, final), closed["checks"][s]), "review changed")
            name = "final.json" if final else "first.json"
            require(
                binary(REVIEW / s, name) == binary(RECORDS, stage + "/" + s + ".json"),
                "closed copy",
            )
    ballots = [read(RECORDS, "final/" + s + ".json") for s in SIDES]
    aligned = read(Path(__file__).resolve().parent, "aligned.json")
    assigned = allocation()
    require(set(aligned) == set(assigned), "missing decision")
    table = {}
    for k, (row, d) in assigned.items():
        a, b = (v[k] for v in ballots)
        trace = read(REVIEW, "source/" + k + ".json")
        events = trace["events"]
        observations = trace["verified_records"]["observations"]
        for col, turns in aligned[k].items():
            require(a["votes"][col] == b["votes"][col] == "Y", "not jointly positive")
            for t in turns:
                require(
                    t in a["anchors"][col]
                    and t in b["anchors"][col]
                    and 1 <= t <= len(events),
                    "reference outside common anchors",
                )
        votes = {
            c: joint(a["votes"][c], b["votes"][c], aligned[k].get(c)) for c in KEYS
        }
        table[k] = {
            "run": row["run_ref"],
            "pair": row["pair"],
            "role": row["role"],
            "calls": d["costs"]["physical_calls"],
            "votes": votes,
            "first_by_position": first(observations, len(trace["orders"])),
            "actual_comparisons": compare_receipts(observations),
        }
    require(len(table) == 12, "denominator")
    groups = {
        name: counts([r["votes"] for r in table.values() if r["role"] == name])
        for name in sorted({r["role"] for r in table.values()})
    }
    return {
        "all": counts([r["votes"] for r in table.values()]),
        "groups": groups,
        "rows": table,
    }


if __name__ == "__main__":
    print(json.dumps(reconcile(), indent=2))
