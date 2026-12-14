"""Evidence ordering and delivery are independent of any improvement."""

import base64

import pytest
from evidence import changed, quality
from measurements import pairs, primary_settings, read_range


def row(tag, role, revision=None, session="s1", eligible=True, outer=5):
    return {
        "id": tag,
        "eligible": eligible,
        "condition": {"role": role, "source_ref": f"{session}/{role}", "draft_revision": revision},
        "resources": {"subject": {"limits": {"wall_seconds": outer}}, "checker": {"limits": {}}},
    }


def test_earliest_match_uses_latest_counterpart_even_if_worse():
    obs = [
        row("b0", "base"),
        row("b1", "base"),
        row("d1", "draft", 1),
        row("b2", "base"),
        row("d2", "draft", 2),
    ]
    data = pairs(obs)
    assert [(x["base"], x["draft"]) for x in data] == [
        ("b1", "d1"),
        ("b0", "d1"),
        ("b2", "d1"),
        ("b2", "d2"),
        ("b1", "d2"),
        ("b0", "d2"),
    ]


def test_not_across_attempts_or_unsuccessful_results():
    obs = [
        row("old", "draft", 1, "s0"),
        row("d", "draft", 2, eligible=False),
        row("h", "current"),
        row("b", "base"),
    ]
    assert not pairs(obs)


def test_outer_limits_reported_separately():
    data = pairs([row("d", "draft", 1), row("b", "base", outer=8)])
    assert data == [{"base": "b", "draft": "d", "revision": 1, "same_outer_limits": False}]


@pytest.mark.parametrize(
    "args",
    [
        {"time_limit_sec": 2},
        {"time_limit_sec": 2.0},
        {"time_limit_sec": True},
        {"time_limit_sec": 3},
        {"other": 2},
    ],
)
def test_primary_budget_numeric(args):
    case = {"seed": 29, "public_args": {"time_limit_sec": 2}}
    assert primary_settings({"seed": 29, "public_args": args}, case) == (
        args == case["public_args"]
    )
    assert not primary_settings({"seed": 41, "public_args": args}, case)


def test_partial_delivery_not_backfilled():
    data = b"some0123"
    item = {
        "offset": 4,
        "next_offset": 7,
        "encoding": "base64",
        "complete": False,
        "data": base64.b64encode(b"012").decode(),
        "total_bytes": 8,
    }
    assert read_range(data, item) == b"012"
    for edit in ({"offset": 3}, {"complete": True}, {"total_bytes": 7}, {"data": "AAAA"}):
        with pytest.raises(ValueError):
            read_range(data, item | edit)


def test_feedback_timing():
    history = [{"failed": "x"}]
    assert changed(history, history + [{"ok": True}]) == [{"ok": True}]
    with pytest.raises(ValueError):
        changed(history, [{"ok": True}])


def test_quality_preserves_notes_and_omits_historical_bytes():
    event = {
        "id": "T002",
        "session": "H1",
        "turn": 1,
        "success": True,
        "arrived": [{"action": "read_research", "ok": True, "decoded": {"text": "archived text"}}],
        "other_results": [],
        "response": {
            "action": "write_research",
            "kind": "note",
            "content": "compare continuity/files/set-000001/000102.bin with materials/000002.input",
        },
    }
    assert quality([event]) == [
        {
            "id": "T002",
            "session": "H1",
            "turn": 1,
            "success": True,
            "note": "compare document-1 with document-2",
        }
    ]
