"""Synthetic negative controls for the offline evidence projection, no study access."""

import base64
import json

import check_reviews
import pytest
import review
from study import save


@pytest.mark.parametrize("ascii_only", [True, False])
def test_offsets_are_in_response_not_earlier_context(tmp_path, ascii_only):
    quote = '临界点 "32"'
    response = {"action": "conclude_research", "reason": "核实 " + quote}
    data = {"user_prompt": quote + " 题面独有", "response": response}
    raw = json.dumps(data, ensure_ascii=ascii_only, indent=2).encode()
    trace = tmp_path / "trace"
    trace.write_bytes(raw)
    offsets = {"T003": {"path": str(trace), "response_bytes": review.trace_range(raw, response)}}
    ref = check_reviews.anchor(offsets, "T003", quote)
    assert ref["start"] > raw.index(b'"response":')
    assert json.loads(b'"' + raw[ref["start"] : ref["end"]] + b'"') == quote
    with pytest.raises(AssertionError):
        check_reviews.anchor(offsets, "T003", "题面独有")


def test_partial_import_and_substitution(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "old", lambda _: tmp_path)
    raw = "两箱，再核对".encode()
    (tmp_path / "current").write_bytes(raw)
    (tmp_path / "previous").write_bytes(raw)
    entries = {
        "current": {
            "origin_scope": "import-1",
            "bytes": len(raw),
            "kind": "note",
            "reference_origins": [{"ref": "previous"}],
        }
    }
    item = {
        "ref": "current",
        "offset": 3,
        "next_offset": 6,
        "encoding": "base64",
        "data": base64.b64encode(raw[3:6]).decode(),
    }
    got = review.quote_material(tmp_path, item, entries, {}, tmp_path, "partial")
    assert got["imported"] and got["preview"] == "箱" and got["total"] == len(raw)
    assert (tmp_path / got["body"]).read_bytes() == raw[3:6]
    (tmp_path / "previous").write_bytes(raw[:-1] + b"X")
    with pytest.raises(AssertionError):
        review.quote_material(tmp_path, item, entries, {}, tmp_path, "different")


@pytest.mark.parametrize("invalid", ["invented", "reversed", "duplicate"])
def test_review_integrity(tmp_path, monkeypatch, invalid):
    monkeypatch.setattr(check_reviews, "REV", tmp_path)
    monkeypatch.setattr(check_reviews, "PACKET", tmp_path)
    labels = [str(i) for i in range(101, 109)]
    save(tmp_path / "map.json", dict(zip(labels, range(8), strict=True)))
    rows = []
    for label in labels:
        save(
            tmp_path / "offsets" / f"{label}.json",
            {f"T00{i}": {"path": "unused"} for i in range(1, 5)},
        )
        rows.append(
            {
                "id": label,
                "guess": "unknown",
                "guess_reason": "未区分",
                "reason": "无前序",
                "use": "independent",
                "action_kind": "none",
                "quote": None,
                "quote_at": None,
                "action": None,
                "delivery": None,
                "condition_at": None,
                "strict": True,
                "before": "T001",
                "measured": "T002",
                "revision": "T003",
                "next": "T004",
                "strict_reason": "合成时序",
            }
        )
    save(tmp_path / "valid", rows)
    assert len(check_reviews.audit(tmp_path / "valid", "process")) == 8
    rows[0].update(
        {
            "invented": {"next": "T099"},
            "reversed": {"measured": "T004"},
            "duplicate": {"id": labels[-1]},
        }[invalid]
    )
    save(tmp_path / "bad", rows)
    with pytest.raises(AssertionError):
        check_reviews.audit(tmp_path / "bad", "process")
