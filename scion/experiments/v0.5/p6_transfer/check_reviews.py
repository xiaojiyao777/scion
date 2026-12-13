"""Read-only, mechanical reviewer citation audit. Leave semantic agreement to reviewers."""

import argparse
import json
import os
from pathlib import Path

from study import ROOT, read, save

REV = ROOT / "private/review"
PACKET = REV / "packet"


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for item in x:
            yield from strings(item)
    elif isinstance(x, dict):
        for item in x.values():
            yield from strings(item)


def anchor(offsets, tag, quote):
    if tag is None and quote is None:
        return None
    origin = offsets[tag]
    raw = Path(origin["path"]).read_bytes()
    a, b = origin["response_bytes"]
    data = json.loads(raw[a:b])
    assert isinstance(quote, str) and quote.strip()
    assert any(quote in value for value in strings(data)), (tag, "no exact response quote")
    for ascii_only in [False, True]:
        literal = json.dumps(quote, ensure_ascii=ascii_only)[1:-1].encode()
        first = raw.find(literal, a, b)
        if first != -1:
            return {
                "trace": tag,
                "file": origin["path"],
                "start": first,
                "end": first + len(literal),
                "matches_within_response": raw[a:b].count(literal),
            }
    raise ValueError("Could not map quote bytes to response")


def audit(path, phase):
    rows = read(path)
    assert len(rows) == 8 and {r["id"] for r in rows} == set(read(REV / "map.json"))
    result = {}
    for row in rows:
        key = row["id"]
        assert row["guess"] in {"imported", "empty", "unknown"} and row["guess_reason"]
        assert row["reason"].strip()
        refs = read(PACKET / "offsets" / (key + ".json"))
        if phase == "quality":
            assert row["quality"] in {"supported", "unsupported", "unknown"}
            tag = row["claim_at"]
            evidence = row["evidence"]
            assert isinstance(evidence, list)
            visible = read(PACKET / "quality" / (key + ".json"))["events"]
            assert set(evidence) <= {v["id"] for v in visible}
            if row["quality"] == "supported":
                assert tag and row["claim"] and evidence and row["quote"]
            if row["quote"]:
                assert any(v["id"] == tag and row["quote"] in v.get("text", "") for v in visible)
        else:
            assert row["use"] in {
                "adopt",
                "revise",
                "misuse",
                "read_only",
                "not_read",
                "unproven",
                "independent",
            }
            assert row["action_kind"] in {"experiment", "check", "conclude", "none"}
            assert type(row["strict"]) is bool and row["strict_reason"]
            tag = row["quote_at"]
            evidence = [
                row[k]
                for k in (
                    "delivery",
                    "condition_at",
                    "action",
                    "before",
                    "measured",
                    "revision",
                    "next",
                )
                if row[k] is not None
            ]
            if row["use"] in {"adopt", "revise"}:
                assert row["delivery"] <= row["condition_at"] <= row["action"]
                assert row["action_kind"] != "none" and tag and row["quote"]
            if row["strict"]:
                assert row["before"] < row["measured"] <= row["revision"] <= row["next"]
        assert set(evidence) <= set(refs)
        result[key] = {
            "quote": anchor(refs, tag, row["quote"]),
            "evidence": [{"trace": n, "file": refs[n]["path"]} for n in evidence],
        }
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["quality", "process"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, audit(args.input, args.phase))
