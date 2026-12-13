"""Check independent reviews against response bytes and each session's chronology.

No text scoring here. Agreement on a mechanism and action still needs a separate reading.
"""

import argparse
import os
from pathlib import Path

from continuation import PRIVATE, read, save

from check_reviews import anchor  # isort: skip

REVIEW = PRIVATE / "review"
POINTS = ("before", "request", "received", "revision", "next")


def quality(row, visible):
    tag = row["claim_at"]
    assert row["quality"] in {"supported", "unsupported", "unknown"}
    assert row["guess"] in {"prior", "empty", "with", "unknown"} and row["guess_reason"].strip()
    evidence = row["evidence"]
    assert isinstance(evidence, list) and set(evidence) <= {v["id"] for v in visible}
    if row["quality"] == "supported":
        assert tag and row["quote"] and row["claim"] and evidence
    if row["quote"]:
        assert any(v["id"] == tag and row["quote"] in v.get("text", "") for v in visible)
    return tag, evidence, []


def chain(value, events, prior, delivery, *, across):
    assert type(value["hit"]) is bool and value["reason"].strip()
    before, request, received, revision, action = (value[k] for k in POINTS)
    current_refs = [request, received, revision, action]
    prior_refs = []
    if across:
        prior_refs.append(before)
    else:
        current_refs.append(before)
    current_refs = [k for k in current_refs if k is not None]
    prior_refs = [k for k in prior_refs if k is not None]
    assert set(current_refs) <= events.keys() and set(prior_refs) <= prior.keys()
    if value["hit"]:
        assert before and request and received and revision and action
        assert request < received <= revision <= action
        if across:
            assert delivery and delivery <= request
            current_refs.append(delivery)
        else:
            assert before < request
        assert len({events[k]["session"] for k in current_refs}) == 1
        assert events[request]["response"]["action"] == "observe"
        for key in (request, action):
            assert events[key]["success"] and events[key]["response"]["action"] not in {
                "conclude_research",
                "abstain",
            }
    return current_refs, prior_refs


def process(row, timeline, previous):
    role = row["role"]
    assert role == timeline["role"] and role in {"prior", "with", "empty"}
    assert row["material"].strip()
    if role == "prior":
        assert row["use"] == "prior"
    elif role == "empty":
        assert row["use"] == "independent"
    else:
        assert row["use"] in {"adopt", "revise", "misuse", "read_only", "not_read", "unproven"}
    tag = row["quote_at"]
    events = {v["id"]: v for v in timeline["events"]}
    preceding = {v["id"]: v for v in previous}
    current_refs, prior_refs = [], []
    for name in ("delivery", "condition", "action"):
        if row[name] is not None:
            current_refs.append(row[name])
    if row["old_claim"] is not None:
        (current_refs if role == "prior" else prior_refs).append(row["old_claim"])
    if row["use"] in {"adopt", "revise"}:
        assert tag and row["quote"] and row["old_claim"]
        assert row["delivery"] and row["condition"] and row["action"]
        assert max(row["delivery"], row["condition"]) <= row["action"]
    for name in ("strict", "across"):
        cur, old = chain(row[name], events, preceding, row["delivery"], across=name == "across")
        current_refs.extend(cur)
        prior_refs.extend(old)
    assert set(current_refs) <= events.keys() and set(prior_refs) <= preceding.keys()
    return tag, current_refs, prior_refs


def audit(base, path, phase):
    labels = read(base / "map.json")
    packet = base / "packet"
    reviews = read(path)
    assert len(reviews) == len(labels) == 6 and {r["id"] for r in reviews} == set(labels)
    result = {}
    for row in reviews:
        label = row["id"]
        assert row["reason"].strip()
        offsets = read(packet / "offsets" / f"{label}.json")
        prior_offsets = {}
        if phase == "quality":
            q = read(packet / "quality" / f"{label}.json")
            tag, refs, old = quality(row, q["events"])
        else:
            t = read(packet / "process" / label / "timeline.json")
            previous = []
            if t["previous"]:
                parent = t["previous"]
                p = read(packet / "process" / parent / "timeline.json")
                assert t["role"] == "with" and p["role"] == "prior"
                assert t["previous_input_if_imported"] == p["instance"]
                previous = p["events"]
                prior_offsets = read(packet / "offsets" / f"{parent}.json")
            tag, refs, old = process(row, t, previous)
        result[label] = {
            "quote": anchor(offsets, tag, row["quote"]),
            "current": {k: offsets[k]["path"] for k in sorted(set(refs))},
            "previous": {k: prior_offsets[k]["path"] for k in sorted(set(old))},
        }
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["quality", "process"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, audit(REVIEW, args.input, args.phase))
