"""L12. Check actual handoff bytes, role and turn in the original public requests."""

import json
import sys
from pathlib import Path

from tools.p6_loop_evidence import binary, measure, require, same, timeline

ROOT = Path("/home/clawd/research/scion-experiments/v05-p6-loop-sol62-20261226")


def accepted(log, turn):
    if turn.response.get("action") != "finalize_hypothesis":
        return False
    nxt = log.at(turn.number + 1)
    return nxt.phase == "code" and same(turn.response["hypothesis"], nxt.approved)


def delivered_before(log, first, ref, deadline):
    n = log.receipt(first, ref)
    if n is None or n < first.number or n > deadline:
        return False
    arrived = log.at(n)
    return (
        arrived.session == first.session
        and arrived.phase == first.phase
        and same(first.index[ref], arrived.index[ref])
    )


def check_link(log, origin, recipient, ref):
    copies = [
        e
        for e in recipient.index.values()
        if e.get("origin_ref") == ref and e["ref"].startswith("handoff-")
    ]
    require(len(copies) == 1, "missing or ambiguous handoff")
    entry = copies[0]
    require(
        entry["kind"] == origin.index[ref]["kind"]
        and same(
            entry.get("source_condition"), origin.index[ref].get("source_condition")
        )
        and binary(log.public, ref) == binary(log.public, entry["ref"]),
        "different copy",
    )
    return entry["ref"]


def check_attempt(log, turn):
    first = log.at(turn.number + 1)
    cturns = [t for t in log.turns.values() if t.session == first.session]
    last = cturns[-1]
    require(last.response["action"] in ("ready", "abandon"), "missing C disposition")
    selected = turn.response.get("handoff_refs", [])
    authorized = [
        e["origin_ref"] for e in first.index.values() if e["ref"].startswith("handoff-")
    ]
    require(authorized == selected, "handoff selection")
    delivered = {}
    for ref in selected:
        copy = check_link(log, turn, first, ref)
        delivered[ref] = (
            log.receipt(first, copy)
            if delivered_before(log, first, copy, last.number)
            else None
        )
    measurements = []
    for t in log.turns.values():
        if t.session != turn.session or t.response.get("mode") != "subject_run":
            continue
        measured = measure(log, t.number)
        folder = measured.checker_ref.split("/")[0]
        trio = [
            f"{folder}/{name}"
            for name in ("public_request.json", "public.json", "checker.result")
        ]
        require(
            all(
                same(
                    turn.index[r]["source_condition"],
                    turn.index[measured.checker_ref]["source_condition"],
                )
                for r in trio
            ),
            "mixed observations",
        )
        measurements.append(
            {
                "H": t.number,
                "same_three_selected": all(r in selected for r in trio),
                "same_three_delivered": all(delivered.get(r) is not None for r in trio),
            }
        )
    writes = []
    for t in cturns:
        if (
            t.response.get("action") == "write_research"
            and t.response["kind"] == "note"
        ):
            writes.append(t.number)
    return {
        "H": turn.number,
        "C": first.number,
        "decision": last.number,
        "action": last.response["action"],
        "receipts": delivered,
        "measurements": measurements,
        "C_note_requests": writes,
    }


def audit():
    rows = {}
    for i in range(1, 9):
        ref = f"slot-{i:02}"
        log = timeline(ROOT / "runs" / ref)
        rows[ref] = [
            check_attempt(log, t) for t in log.turns.values() if accepted(log, t)
        ]
    return rows


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit("no arguments")
    print(json.dumps(audit(), indent=2))
