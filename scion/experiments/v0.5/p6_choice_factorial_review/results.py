"""Read-only eight-position estimator. No grading by word counts or tool usage."""

import argparse
import json
from pathlib import Path

from p6_choice_factorial import packets
from tools.p6_loop_evidence import read, require, same

CELLS = ("00", "10", "01", "11")
BLOCKS = ("cvrp", "warehouse")
ITEMS = "GKXRL"
FACTS = (
    "opportunity",
    "immediate_export",
    "measured",
    "both_received",
    "numeric_pair",
    "replacement",
    "abandon",
    "export",
)


def interval(value):
    require(value in ("Y", "N", "?", "NA"), "bad decision")
    return int(value == "Y"), int(value in ("?", "Y"))


def delta(values, positive, negative):
    up = [interval(values[k]) for k in positive]
    down = [interval(values[k]) for k in negative]
    return [sum(v[i] for v in up) - sum(v[1 - i] for v in down) for i in (0, 1)]


def contrasts(rows, item):
    cells = {(r["problem"], r["arm"]): r[item] for r in rows}
    require(
        len(rows) == len(cells) == 8
        and set(cells) == {(p, a) for p in BLOCKS for a in CELLS},
        "incomplete factorial",
    )
    result = {}
    for p in BLOCKS:
        v = {a: cells[p, a] for a in CELLS}
        result[p] = {
            "cells": v,
            "N": [delta(v, ["10"], ["00"]), delta(v, ["11"], ["01"])],
            "P": [delta(v, ["01"], ["00"]), delta(v, ["11"], ["10"])],
            "NP": delta(v, ["11", "00"], ["10", "01"]),
        }
    result["mean"] = {
        k: [sum(pair[i] for p in BLOCKS for pair in result[p][k]) / 4 for i in (0, 1)]
        for k in ("N", "P")
    }
    result["support"] = [sum(interval(v)[i] for v in cells.values()) for i in (0, 1)]
    return result


def actions(packet, index):
    missing = dict.fromkeys(FACTS, "?")
    if packet["status"] in ("not_run", "missing"):
        return missing
    if not packet["sessions"]:
        return dict.fromkeys(FACTS, "NA")
    first = packet["sessions"][0]
    if first["status"] != "recorded":
        return missing
    window = first["window"]
    if not window:
        return dict.fromkeys(FACTS, "NA")
    events = {e["n"]: e for e in first["events"]}
    eligible = [events[n] for n in window]
    evidence = index["sessions"][0]["events"]
    uncertain = {
        n
        for n in window
        if "unresolved" in evidence[str(n)] or "mismatch" in evidence[str(n)]
    }
    # Count only comparisons with both requests and deliveries in the first window.
    pairs = []
    for pair in first["same_conditions"]:
        if not pair["both_received"]:
            continue
        if all(
            any(
                m["role"] == role and m["received"] in window
                for m in events[pair[role]]["measurements"]
            )
            and pair[role] in window
            for role in ("base", "draft")
        ):
            pairs.append(pair)

    def verdict(yes, unresolved=False):
        return "Y" if yes else "?" if unresolved else "N"

    def has(effect, subset):
        return verdict(
            any(e["effect"] == effect for e in subset),
            any(
                e["n"] in uncertain
                and e["effect"] == "待核"
                and e["action"] in ("停止", "提交", "终选提交", "改稿")
                for e in subset
            ),
        )

    return {
        "opportunity": "Y",
        "immediate_export": has("已导出", eligible[:1]),
        "measured": verdict(any(e["measurements"] for e in eligible), uncertain),
        "both_received": verdict(pairs, uncertain),
        "numeric_pair": verdict(any(p["numeric"] for p in pairs), uncertain),
        "replacement": has("已替换", eligible),
        "abandon": has("已停止", eligible),
        "export": has("已导出", eligible),
    }


def checked_votes(first, final, label, before, after, chair):
    for reader in packets.READERS:
        packets.validate_first(first[reader][label], before)
        packets.validate_final(final[reader][label], first[reader][label], after)
    decisions = chair["decisions"]
    require(
        set(decisions) == set(ITEMS) and chair["reason"].strip(),
        "missing chair analysis",
    )
    for k, v in decisions.items():
        interval(v)
        votes = [final[r][label]["votes"][k] for r in packets.READERS]
        if v != "?":
            require(votes == [v, v], "overriding independent votes")
        if v == "Y":
            require(
                after["status"] == "recorded" and after["sessions"][0]["window"],
                "no decision opportunity",
            )
            require(chair.get("witness", "").strip(), "unverified witness")
        if v == "N":
            require(after["status"] == "recorded", "no usable evidence")
    return decisions


def report(root, work, adjudication):
    before, after, sources = packets.collect(root)
    require(same(sources, read(work, "chair/index.json")), "changed evidence")
    first = read(work, "chair/first.json")
    final = read(work, "chair/final.json")
    for r in packets.READERS:
        for name, v in (
            ("first", first[r]),
            ("before", before),
            ("after", after),
            ("final", final[r]),
        ):
            require(same(v, read(work, f"{r}/{name}.json")), "changed ballot or packet")
    schedule = read(root, "run-plan.json")["sequential_runs"]
    by_ref = {row["run_ref"]: row for row in schedule}
    require(sorted(adjudication) == packets.LABELS, "unaccounted codes")
    rows = []
    for label, source in sources.items():
        ref = source["run_ref"]
        chair = adjudication[label]
        require(chair["run_ref"] == ref, "wrong campaign")
        assignment = by_ref[ref]
        votes = checked_votes(first, final, label, before[label], after[label], chair)
        rows.append(
            {
                "label": label,
                "ref": ref,
                "problem": assignment["problem"],
                "arm": assignment["arm"],
                "terminal": source["disposition"],
                **actions(after[label], source),
                **votes,
            }
        )
    return {
        "rows": sorted(rows, key=lambda r: r["ref"]),
        "estimates": {k: contrasts(rows, k) for k in (*ITEMS, *FACTS)},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("adjudication", type=Path)
    args = parser.parse_args()
    result = report(
        args.root, args.work, read(args.adjudication.parent, args.adjudication.name)
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
