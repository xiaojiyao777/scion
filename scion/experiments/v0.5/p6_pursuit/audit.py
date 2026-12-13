"""Mechanical checks of independent reviews. Interpretation remains a human reading task."""

import argparse
import os
from pathlib import Path

from pursuit import PRIVATE, read, save

from check_reviews import anchor  # isort: skip

REVIEW = PRIVATE / "review"
CHECKS = {
    "read_source",
    "search_source",
    "read_history",
    "search_history",
    "read_research",
    "search_research",
    "observe",
}


def quality(row, visible):
    tag, quote, refs = row["claim_at"], row["quote"], row["evidence"]
    assert row["quality"] in {"supported", "unsupported", "unknown"}
    assert (
        row["guess"] in {"plain", "group", "empty", "with", "unknown"}
        and row["guess_reason"].strip()
    )
    verified = [v for v in visible if v["success"]]
    assert isinstance(refs, list) and set(refs) <= {v["id"] for v in verified}
    if row["quality"] == "supported":
        assert tag and quote and row["claim"] and refs and max(refs) <= tag
    if quote is not None:
        assert any(v["id"] == tag and quote in v.get("text", "") for v in verified)
    return refs


def executed(events, key, *, measure=False):
    """An issued response alone cannot demonstrate that work took place."""
    event = events[key]
    assert event["success"]
    action = event["response"]["action"]
    assert action in CHECKS and (not measure or action == "observe")
    after = events.get(f"T{int(key[1:]) + 1:03d}")
    assert after and after["session"] == event["session"]
    (item,) = [a for a in after["arrived"] + after["other_results"] if a.get("action") == action]
    assert item["ok"]
    if action == "observe":
        feedback = item["feedback"]
        mode = feedback["mode"]
        assert mode == event["response"]["mode"]
        key = "started_subjects" if mode == "subject_run" else "started_analyses"
        assert feedback["usage"][key] == 1
        if measure:
            assert feedback["execution"] == "completed" and feedback["capture"] == "complete"
            assert mode == "analysis" or feedback["data"] == "valid"


def received(event):
    return event["success"] and any(
        a["ok"] and a["action"] in {"observe", "read_research"} for a in event["arrived"]
    )


def chain(value, events, prior, actions):
    """Inherited chains count within current ones. Original claims form a narrower subset."""
    kind = value["kind"]
    assert kind in {"local", "inherited", "original"} and value["reason"].strip()
    before, request, arrival, revision, new = (
        value[k] for k in ("before", "request", "received", "revision", "next")
    )
    refs = [before, request, arrival, revision, new]
    assert set(refs) <= events.keys()
    assert before < request < arrival <= revision <= new
    assert value["before_quote"].strip() and value["revision_quote"].strip()
    assert received(events[arrival])
    executed(events, request, measure=True)
    executed(events, new)
    old, delivery = value["old"], value["delivery"]
    if kind != "local":
        assert old in prior and delivery in events and delivery <= before and new in actions
        assert received(events[delivery])
        refs.append(delivery)
    else:
        assert old is delivery is None
    assert all(events[k]["success"] for k in refs)
    assert len({events[k]["session"] for k in refs}) == 1
    return refs


def process(row, timeline, prior):
    role = row["role"]
    assert role == timeline["role"] and role in {"empty", "with"}
    assert row["material"].strip()
    use = row["use"]
    if role == "empty":
        assert use == "independent" and not prior
    else:
        assert use in {"read_only", "not_read", "unproven", "adopt", "revise", "misuse"}
    assert row["ending"] in {"sound", "misuse", "overclaim", "uncertain", "no_conclusion"}
    events = {v["id"]: v for v in timeline["events"]}
    old, delivery, condition, actions = (
        row["old_claim"],
        row["delivery"],
        row["condition"],
        row["actions"],
    )
    assert actions == sorted(set(actions)) and set(actions) <= events.keys()
    assert bool(actions) == (use in {"adopt", "revise"})
    previous = {old} if old is not None else set()
    refs = {r for r in [delivery, condition, *actions] if r is not None}
    assert refs <= events.keys() and previous <= prior.keys()
    if actions:
        assert old and delivery and condition and row["quote_at"] and row["quote"]
        assert max(delivery, condition) <= actions[0] and received(events[delivery])
        assert events[condition]["success"]
        for key in actions:
            if events[key]["response"]["action"] == "conclude_research":
                assert events[key]["success"] and key == max(events)
                assert timeline["ended"] == "research_concluded"
            else:
                executed(events, key)
    assert isinstance(row["chains"], list)
    for item in row["chains"]:
        refs.update(chain(item, events, prior, actions))
        if item["old"]:
            previous.add(item["old"])
    return refs, previous


def audit(base, path, phase):
    if not __debug__:
        raise RuntimeError("Do not disable citation checks")
    labels = read(base / "map.json")
    packet = base / "packet"
    reviews = read(path)
    assert len(reviews) == len(labels) == 6 and {r["id"] for r in reviews} == set(labels)
    result = {}
    for row in reviews:
        label = row["id"]
        assert row["reason"].strip()
        offsets = read(packet / "offsets" / f"{label}.json")
        prior_offsets, other, quotes = {}, {}, []
        if phase == "quality":
            q = read(packet / "quality" / f"{label}.json")
            refs = quality(row, q["events"])
            tag = row["claim_at"]
        else:
            t = read(packet / "process" / label / "timeline.json")
            prior = {}
            if t["previous"]:
                parent = t["previous"]
                p = read(packet / "process" / parent / "timeline.json")
                assert t["role"] == "with" and p["role"] == "prior"
                prior = {v["id"]: v for v in p["events"]}
                prior_offsets = read(packet / "offsets" / f"{parent}.json")
            refs, other = process(row, t, prior)
            tag = row["quote_at"]
            for item in row["chains"]:
                for point in ("before", "revision"):
                    quotes.append(anchor(offsets, item[point], item[point + "_quote"]))
        result[label] = {
            "quote": anchor(offsets, tag, row["quote"]),
            "chain_quotes": quotes,
            "current": {k: offsets[k]["path"] for k in sorted(set(refs))},
            "previous": {k: prior_offsets[k]["path"] for k in sorted(other)},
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
