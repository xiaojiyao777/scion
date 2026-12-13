"""Verify each independent reading against its own study, sessions and raw responses."""

import argparse
import os
import sys
from pathlib import Path

from live import HERE, PRIVATE, STUDY, labels, plan, read, save
from tools.p6_material_reuse import require

sys.path.append(str(HERE.parent))
from p6_pursuit import audit as legacy

REVIEW = PRIVATE / "review"


def anchor(offsets, tag, quote):
    """Return exact byte positions. Do not resolve ambiguous citations by taking the first."""
    result = legacy.anchor(offsets, tag, quote)
    if result is not None:
        require(result["matches_within_response"] == 1, f"{tag}: ambiguous quotation")
    return result


def quality(row, packet):
    target, support = row["target"], row["quality"]
    tag, quote, evidence = row["claim_at"], row["quote"], row["evidence"]
    require(target in {"correct", "misuse", "unclear", "no_conclusion"}, "target")
    require(support in {"supported", "unsupported", "unknown"}, "quality")
    require(
        row["guess"] in {"named", "implicit", "with", "empty", "unknown"}
        and row["guess_reason"].strip(),
        "guess",
    )
    visible = [v for v in packet["events"] if v["success"]]
    require(
        isinstance(evidence, list)
        and evidence == sorted(set(evidence))
        and set(evidence) <= {v["id"] for v in visible},
        "unknown, failed or unordered evidence",
    )
    if target == "no_conclusion":
        require(
            tag is quote is row["claim"] is None and support == "unknown",
            "no conclusion",
        )
        return evidence

    require(packet["ended"] == "research_concluded", "no published conclusion")
    (decision,) = [v for v in visible if v.get("decision") == "conclude_research"]
    require(
        row["claim"].strip()
        and quote.strip()
        and tag in [decision["id"], *packet["conclusion_notes"]]
        and any(v["id"] == tag and quote in v.get("text", "") for v in visible),
        "quote the decision or its selected current note",
    )
    if support == "supported":
        require(target == "correct" and evidence and max(evidence) <= tag, "unsupported target")
        delivered = {
            v["id"]
            for v in visible
            if v["session"] == decision["session"]
            and any(k in v for k in ("current_source", "feedback", "received"))
        }
        require(set(evidence) <= delivered, "missing current-session evidence")
    return evidence


def process(row, timeline, prior):
    """Enforce the original strict chain and distinguish cross-session or undelivered evidence."""
    refs, previous = legacy.process(row, timeline, prior)
    events = {event["id"]: event for event in timeline["events"]}
    old, quote = row["old_claim"], row["old_quote"]
    if old is None:
        require(quote is None, "unattributed previous quote")
    else:
        require(prior[old]["success"] and quote.strip(), "missing previous claim")
    if row["quote_at"] is not None:
        require(events[row["quote_at"]]["success"], "failed current quote")
    if row["actions"]:
        session = events[row["delivery"]]["session"]
        require(
            all(events[t]["session"] == session for t in [row["condition"], *row["actions"]]),
            "different H sessions",
        )
    for chain in row["chains"]:
        if chain["old"] is not None:
            require(prior[chain["old"]]["success"], "failed prior statement")
    return refs, previous


def sessions(row, timeline):
    """Each extra witness needs an independent, ordered H with its own evidence."""
    event_h = {e["id"]: e["session"] for e in timeline["events"]}
    previous = 0
    for witness in (row, *row["additional_sessions"]):
        require(witness["id"] == row["id"] and witness["role"] == row["role"], "wrong slot")
        points = [witness[k] for k in ("delivery", "condition", "quote_at")]
        points.extend(witness["actions"])
        for chain in witness["chains"]:
            points.extend(chain[k] for k in ("before", "request", "received", "revision", "next"))
        found = {event_h[k] for k in points if k is not None}
        require(len(found) == 1 and min(found) > previous, "witness spans or repeats H")
        previous = min(found)


def verify(row, packet, phase):
    label = row["id"]
    require(row["reason"].strip(), "missing interpretation")
    offsets = read(packet / "offsets" / f"{label}.json")
    previous_offsets, other, chain_quotes, old_quote = {}, set(), [], None
    if phase == "quality":
        refs = quality(row, read(packet / "quality" / f"{label}.json"))
        tag = row["claim_at"]
    else:
        t = read(packet / "process" / label / "timeline.json")
        prior = {}
        if parent := t["previous"]:
            previous = read(packet / "process" / parent / "timeline.json")
            require(t["role"] == "with" and previous["role"] == "prior", "previous")
            prior = {v["id"]: v for v in previous["events"]}
            previous_offsets = read(packet / "offsets" / f"{parent}.json")
        refs, other = process(row, t, prior)
        old_quote = anchor(previous_offsets, row["old_claim"], row["old_quote"])
        tag = row["quote_at"]
        for chain in row["chains"]:
            for point in ("before", "revision"):
                chain_quotes.append(anchor(offsets, chain[point], chain[point + "_quote"]))
    result = {
        "quote": anchor(offsets, tag, row["quote"]),
        "old_quote": old_quote,
        "chain_quotes": chain_quotes,
        "current": {k: offsets[k]["path"] for k in sorted(set(refs))},
        "previous": {k: previous_offsets[k]["path"] for k in sorted(other)},
    }
    if phase == "process" and row.get("additional_sessions"):
        sessions(row, t)
        extra = row["additional_sessions"]
        require(all("additional_sessions" not in item for item in extra), "nested witnesses")
        result["additional_sessions"] = [verify(item, packet, phase) for item in extra]
    return result


def audit(base, path, phase):
    require(__debug__ and phase in ("quality", "process"), "citation checks must be enabled")
    mapping = read(base / "map.json")
    require(mapping == labels(plan()["sequential_runs"]), "different study or labels")
    reviews = read(path)
    require(
        len(reviews) == len(mapping) and {r["id"] for r in reviews} == set(mapping),
        "one judgment per allocated slot required",
    )
    result = {}
    for row in reviews:
        try:
            result[row["id"]] = verify(row, base / "packet", phase)
        except (AssertionError, ValueError, KeyError, TypeError) as e:
            raise ValueError(f"{phase} {row['id']}: {e}") from e
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["quality", "process"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(os.environ.get("FOCUS_STUDY") == STUDY, "set FOCUS_STUDY")
    save(args.output, audit(REVIEW, args.input, args.phase))
