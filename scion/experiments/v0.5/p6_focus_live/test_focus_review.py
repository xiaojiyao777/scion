"""Synthetic counterexamples for the two-stage, independent P6 readings."""

import json
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1]))
from p6_focus_live import audit, packet, reconcile


@pytest.mark.parametrize("role", ["named", "implicit", "with", "empty"])
def test_unstarted_hidden_allocation_and_question(tmp_path, role):
    (tmp_path / "quality").mkdir()
    text = "decide for these orders"
    question = text if role == "implicit" else text + "\n" + packet.REFERENCE
    imported = role != "empty"
    previous = "prior-cv" if imported else None
    row = {
        "role": role,
        "question": question,
        "run_ref": "slot-01",
        "campaign_dir": str(tmp_path / "unused"),
        "previous_library": "library" if imported else None,
        "imported": imported,
    }
    case = {"question": text if role in ("implicit", "named") else question, "instance": {}}
    status = {"run_ref": row["run_ref"], "terminal_reason": "blocked", "disposition": "not_run"}
    packet.export(tmp_path, "104", row, status, case, previous)
    q = packet.read(tmp_path / "quality/104.json")
    t = packet.read(tmp_path / "process/104/timeline.json")
    assert q["question"] == t["question"] == text
    assert q["events"] == t["events"] == [] and q["conclusion_notes"] == []
    assert not {"previous", "role", "imported", "standard"}.intersection(q)
    assert t["role"] == ("with" if imported else "empty") and t["previous"] == previous
    reading = {
        "quality": "unknown",
        "target": "no_conclusion",
        "claim_at": None,
        "claim": None,
        "quote": None,
        "guess": "unknown",
        "guess_reason": "not run",
        "evidence": [],
    }
    assert audit.quality(reading, q) == []
    with pytest.raises(ValueError):
        audit.quality(dict(reading, target="correct"), q)


def test_ending_selects_only_successful_notes_in_the_current_h():
    write = {"action": "write_research", "kind": "note"}
    ok = dict(write, ok=True, ref="note")
    events = [
        {"session": 1, "success": True, "response": write, "id": "T001"},
        {"session": 2, "success": True, "response": write, "arrived": [ok], "id": "T002"},
        {
            "session": 2,
            "success": True,
            "response": write,
            "arrived": [dict(ok, ok=False)],
            "id": "T003",
        },
        {
            "session": 2,
            "success": True,
            "arrived": [ok],
            "response": {"action": "conclude_research", "note_refs": ["note"]},
            "id": "T004",
        },
    ]
    timeline = {"events": events, "ended": "research_concluded"}
    assert packet.published_notes(timeline) == ["T003"]
    events[-1]["response"]["note_refs"] = ["unselected"]
    assert not packet.published_notes(timeline)
    assert not packet.published_notes(dict(timeline, ended="unavailable"))


@pytest.mark.parametrize(
    "fault", ["different_h", "failed", "text", "unselected", "future", "object", "quote"]
)
def test_claim_citation_and_object_are_separate(fault):
    evidence = {"id": "T001", "success": True, "session": 1, "received": "document-1"}
    packet = {
        "ended": "research_concluded",
        "events": [
            evidence,
            {"id": "T002", "success": True, "session": 1, "text": "new observation"},
            {
                "id": "T003",
                "success": True,
                "session": 1,
                "text": "final",
                "decision": "conclude_research",
            },
        ],
        "conclusion_notes": ["T002"],
    }
    row = {
        "quality": "supported",
        "target": "correct",
        "claim_at": "T002",
        "claim": "new claim",
        "quote": "new observation",
        "guess": "unknown",
        "guess_reason": "no clue",
        "evidence": ["T001"],
    }
    assert audit.quality(row, packet) == ["T001"]
    audit.quality(dict(row, target="misuse", quality="unsupported"), packet)
    audit.quality(dict(row, target="correct", quality="unsupported"), packet)
    if fault == "different_h":
        evidence["session"] = 2
    elif fault == "failed":
        evidence["success"] = False
    elif fault == "text":
        del evidence["received"]
        evidence["text"] = "proposed"
    elif fault == "unselected":
        packet["conclusion_notes"] = []
    elif fault == "future":
        row["evidence"] = ["T003"]
    elif fault == "object":
        row["target"] = "misuse"
    else:
        row["quote"] = "invented"
    with pytest.raises(ValueError):
        audit.quality(row, packet)


def test_raw_quote_unique_and_inside_response_only(tmp_path):
    p = tmp_path / "trace.json"
    raw = json.dumps(
        {"prompt": "unseen", "response": {"reason": "订单甲，订单乙"}}, ensure_ascii=False
    ).encode()
    p.write_bytes(raw)
    offsets = {"T001": {"path": str(p), "response_bytes": [raw.index(b'{"reason"'), len(raw) - 1]}}
    match = audit.anchor(offsets, "T001", "订单甲")
    assert raw[match["start"] : match["end"]].decode() == "订单甲"
    with pytest.raises(ValueError):
        audit.anchor(offsets, "T001", "订单")
    with pytest.raises(AssertionError):
        audit.anchor(offsets, "T001", "unseen")


def test_two_admitted_readings_cannot_bridge_an_h_change():
    events = [
        {
            "id": "T001",
            "success": True,
            "session": 1,
            "arrived": [{"action": "read_research", "ok": True}],
        },
        {"id": "T002", "success": True, "session": 1, "response": {"action": "conclude_research"}},
    ]
    prior = {"T018": {"success": True}}
    t = {"role": "with", "ended": "research_concluded", "events": events}
    row = {
        "role": "with",
        "use": "adopt",
        "material": "claim",
        "ending": "sound",
        "old_claim": "T018",
        "old_quote": "claim",
        "condition": "T001",
        "delivery": "T001",
        "actions": ["T002"],
        "quote_at": "T002",
        "quote": "agreed",
        "chains": [],
    }
    audit.process(row, t, prior)
    with pytest.raises(ValueError):
        audit.process(dict(row, old_quote=""), t, prior)
    with pytest.raises(ValueError):
        audit.process(row, t, {"T018": {"success": False}})
    events[1]["session"] = 2
    with pytest.raises(ValueError):
        audit.process(row, t, prior)


def test_match_all_five_steps_and_bound_shared_level():
    chain = {
        "kind": "original",
        "old": "T030",
        "delivery": "T003",
        "before": "T004",
        "request": "T005",
        "received": "T007",
        "revision": "T008",
        "next": "T009",
    }

    def level(other):
        return [v["level"] for v in reconcile.same_events([chain], [other])]

    assert level(chain) == ["original"]
    assert level(dict(chain, kind="inherited")) == ["inherited"]
    assert level(dict(chain, kind="local", old=None, delivery=None)) == ["local"]
    assert level(dict(chain, old="T031")) == ["local"]
    for key in reconcile.CURRENT:
        assert not level(dict(chain, **{key: "T100"}))


def test_pair_direction_ignores_execution_order_and_preserves_uncertainty():
    def pair(key, before, after):
        return [
            {"pair": key, "role": "named", "target": [after, after]},
            {"pair": key, "role": "implicit", "target": [before, before]},
        ]

    rows = (
        pair("A", "misuse", "correct")
        + pair("B", "correct", "misuse")
        + pair("C", "correct", "correct")
        + pair("D", "correct", "no_conclusion")
    )
    result = reconcile.pair_directions(rows)
    assert result["net"] == 0 and result["range"] == [-1, 1]
    assert result["directions"] == {
        "A": "improved",
        "B": "worse",
        "C": "both_correct",
        "D": "unresolved",
    }
    rows[0]["target"][0] = "misuse"
    assert reconcile.pair_directions(rows)["range"] == [-3, 1]


def test_additional_witness_requires_its_own_session():
    timeline = {"events": [{"id": f"T{i:03}", "session": 1 if i < 4 else 2} for i in range(1, 7)]}
    first = {
        "id": "999",
        "role": "with",
        "delivery": "T001",
        "condition": "T001",
        "quote_at": "T002",
        "actions": ["T003"],
        "chains": [],
    }
    second = dict(first, delivery="T004", condition="T004", quote_at="T005", actions=["T006"])

    def check(extra):
        audit.sessions(dict(first, additional_sessions=[extra]), timeline)

    check(second)
    for bad in (
        first,
        dict(second, id="222"),
        dict(second, delivery="T001"),
        dict(second, quote_at="T003"),
        dict(second, actions=["T003"]),
    ):
        with pytest.raises(ValueError):
            check(bad)
