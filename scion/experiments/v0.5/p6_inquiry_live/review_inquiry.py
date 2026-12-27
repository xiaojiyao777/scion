"""Offline two-stage review. Read terminal records only. Keep the study tree untouched."""

import argparse
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from random import Random

from inquiry_plan import plan
from review_packets import packet
from review_votes import EXTERNAL, KEYS, affected, analysis, joint
from tools.p6_loop_evidence import binary, path, read, require, same

SIDES = ("east", "west")
HERE = Path(__file__).resolve().parent


def allocation(root):
    log = path(root, "operator/execution")
    require(not path(log, "active-slot.json").exists(), "active slot")
    terminal = read(log, "batch-terminal.json")
    schedule = read(root, "run-plan.json")
    require(same(schedule, plan(root)), "allocation drift")
    rows = schedule["sequential_runs"]
    ds = read(log, "results.json")["dispositions"]
    order = read(root, "private/mapping.json")["review_order"]
    counts = Counter(d["disposition"] for d in ds)
    n = terminal["started"]
    refs = [r["run_ref"] for r in rows]
    expected = refs.copy()
    Random(f"review/{schedule['review_seed']}").shuffle(expected)
    require(
        len(rows) == len(set(refs)) == 16
        and order == expected
        and [d["run_ref"] for d in ds] == refs
        and same(dict(counts), terminal["dispositions"])
        and type(n) is int
        and n == len(rows) - counts["not_run"]
        and all((i >= n) == (d["disposition"] == "not_run") for i, d in enumerate(ds)),
        "incomplete or inconsistent allocation",
    )
    complete = terminal["status"] == "complete"
    require(
        terminal["status"] in ("complete", "incomplete")
        and (not terminal["stop_reason"]) == complete
        and (not complete or n == len(rows)),
        "terminal",
    )
    for r, d in zip(rows[:n], ds[:n], strict=True):
        saved = read(log, f"{r['sequence']:02}.json")
        require(same(saved["disposition"], d), "changed disposition")
        if complete:
            require(
                d["evidence_status"] == "usable"
                and not d["batch_stop"]
                and not saved["retention"]["issues"]
                and not saved["observed_workspaces"]["issues"],
                "unresolved source issue",
            )
    by_ref = dict(zip(refs, zip(rows, ds, strict=True), strict=True))
    return terminal, {f"{i:03}": by_ref[ref] for i, ref in enumerate(order, 1)}


def write(root, name, value):
    dest = path(root, name)
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = (
        value
        if isinstance(value, bytes)
        else (json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n").encode()
    )
    with dest.open("xb") as stream:
        stream.write(data)
    dest.chmod(0o400)


def rules():
    return binary(HERE, "rubric.md").split(b"<!-- chair -->")[0]


def publish(work, assigned, stage):
    if stage == "initial":
        work.mkdir(mode=0o700)
        write(
            work,
            "records/map.json",
            {k: r["run_ref"] for k, (r, _) in assigned.items()},
        )
        for s in SIDES:
            write(work, f"{s}/rules.md", rules())
    for k, (r, d) in assigned.items():
        data = packet(r, d, stage == "source")
        for s in ("records", *SIDES):
            write(work, f"{s}/{stage}/{k}.json", data)


def literal(quote, value):
    if isinstance(value, dict):
        return any(literal(quote, v) for v in value.values())
    if isinstance(value, list):
        return any(literal(quote, v) for v in value)
    return isinstance(value, str) and quote in value


def ballot(item, primary, source=None):
    if primary["not_run"]:
        require(item is None, "unrun ballot must be null")
        return
    votes, anchors = item["votes"], item["anchors"]
    require(
        set(votes) == set(KEYS)
        and set(votes.values()) <= set("YN?")
        and set(anchors) == {k for k, v in votes.items() if v == "Y"},
        "votes or anchors",
    )
    fields = ["plan", "reason", "breaks", "guess"] + (["change"] if source else [])
    require(
        all(isinstance(item[k], str) and item[k].strip() for k in fields),
        "review notes",
    )
    views = [primary] + ([source] if source else [])
    events = {e["turn"]: e for e in primary["events"]}
    require(
        all(
            isinstance(ts, list)
            and ts
            and all(type(t) is int and t in events for t in ts)
            for ts in anchors.values()
        ),
        "missing or invalid turn",
    )
    if any(e.get("response") for e in events.values()):
        require(item["quotes"], "no quotation")
    for t, quote in item["quotes"]:
        require(
            type(t) is int
            and t in events
            and isinstance(quote, str)
            and len(quote.strip()) >= 2
            and any(literal(quote, v["events"][t - 1]) for v in views),
            "invalid literal quotation",
        )


def verify(work, assigned, final=False, close=False):
    records = work / "records"
    require(
        same(
            read(records, "map.json"),
            {k: r["run_ref"] for k, (r, _) in assigned.items()},
        ),
        "mapping changed",
    )
    stage, file = ("final", "final.json") if final else ("initial", "first.json")
    ballots = {s: read(work, f"{s}/{file}") for s in SIDES}
    for s, answers in ballots.items():
        require(
            answers.keys() == assigned.keys()
            and binary(work, f"{s}/rules.md") == rules(),
            "coverage or rules",
        )
    views = {}
    for k, (r, d) in assigned.items():
        packets = {}
        for name in ("initial", "source") if final else ("initial",):
            rel = f"{name}/{k}.json"
            packets[name] = read(records, rel)
            require(
                all(binary(work, f"{s}/{rel}") == binary(records, rel) for s in SIDES),
                "different packets",
            )
        require(
            same(packets["source" if final else "initial"], packet(r, d, final)),
            "source drift",
        )
        for answers in ballots.values():
            ballot(answers[k], packets["initial"], packets.get("source"))
        views[k] = packets
    for s in SIDES:
        data = binary(work, f"{s}/{file}")
        dest = f"{stage}/{s}.json"
        if close:
            write(records, dest, data)
        require(binary(records, dest) == data, "changed closed copy")
    marker = stage + "-closed.json"
    if close:
        write(
            records,
            marker,
            {"utc": datetime.now(timezone.utc).isoformat(), "sides": SIDES},
        )
    require(
        read(records, marker)["sides"] == list(SIDES), "both reviews must be closed"
    )
    return ballots, views


def opportunities(s):
    if "missing" in s:
        return {"missing": s["missing"]}
    events = [e for e in s["events"] if "response" in e]
    docs = [doc for e in events for doc in e.get("complete_before_response", [])]
    runs = s["executions"]
    return {
        "H": sorted({e["session"] for e in events if e["phase"] == "hypothesis"}),
        "C": sorted({e["session"] for e in events if e["phase"] == "code"}),
        "abandon": [
            e["turn"] for e in events if e.get("confirmed_action") == "abandon"
        ],
        "published": s.get("code_notes"),
        "old_visible": [e["prior_visible"] for e in events if e.get("prior_visible")],
        "code_notes_visible": [
            e["visible_code_notes"] for e in events if e.get("visible_code_notes")
        ],
        "received": [[d["origin"], d["ref"]] for d in docs if d.get("origin")],
        "read_abandoned": [
            [d["origin"], d["ref"]] for d in docs if d.get("abandoned_by")
        ],
        "revisions": [
            e["turn"] for e in events if e.get("confirmed_action") == "revise"
        ],
        "matches_requested": [
            e["turn"] for e in events if "match_ref" in e["response"]
        ],
        "inputs_written_or_attempted": [
            e["turn"] for e in events if e["response"].get("kind") == "input"
        ],
        "runs": [
            {
                k: m[k]
                for k in (
                    "turn",
                    "session",
                    "role",
                    "revision",
                    "current",
                    "main_settings",
                    "receipt",
                    "unverified",
                    "unknown_condition",
                    "own_input",
                    "controlled_against",
                )
                if k in m
            }
            for m in runs
        ],
        "pairs": s["pairs"],
    }


def report(work, terminal, assigned, ballots, views):
    aligned = read(work, "records/alignment.json")
    require(aligned.keys() == assigned.keys(), "alignment coverage")
    table = {}
    for k, (r, d) in assigned.items():
        source = views[k]["source"]
        if source["not_run"]:
            require(aligned[k] is None, "unrun alignment")
            votes = dict.fromkeys(KEYS, "not_run")
        else:
            votes = joint(ballots["east"][k], ballots["west"][k], aligned[k], source)
        if r["role"] == "prior":
            for key in EXTERNAL:
                require(votes[key] != "Y", "external material on a prior")
                votes[key] = "-"
        table[k] = {
            "run": r["run_ref"],
            "pair": r["pair"],
            "arm": r["arm"],
            "role": r["role"],
            "disposition": d["disposition"],
            "votes": votes,
            "gaps_blocking_negatives": sorted(affected(source))
            if not source["not_run"]
            else [],
            "opportunities": None if source["not_run"] else opportunities(source),
        }
    return dict(
        status=terminal["status"],
        stop_reason=terminal["stop_reason"],
        **analysis(table),
    )


def process(command, root, work):
    require(
        root.resolve() == root
        and work.resolve() == work
        and not work.is_relative_to(root)
        and not root.is_relative_to(work),
        "separate review directory required",
    )
    terminal, assigned = allocation(root)
    if command == "initial":
        return publish(work, assigned, "initial")
    require(not work.stat().st_mode & 0o077, "exposed review directory")
    verify(work, assigned, close=command == "seal-initial")
    if command == "source":
        return publish(work, assigned, "source")
    if command == "seal-initial":
        return
    votes, views = verify(work, assigned, final=True, close=command == "seal-final")
    if command == "report":
        return report(work, terminal, assigned, votes, views)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("initial", "seal-initial", "source", "seal-final", "report")
    )
    parser.add_argument("study", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    out = process(args.command, args.study.absolute(), args.review.absolute())
    if out is not None:
        print(json.dumps(out, ensure_ascii=False, indent=2))
