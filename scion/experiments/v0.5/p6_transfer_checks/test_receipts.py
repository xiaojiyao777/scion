"""Boundary cases for the public request-time handoff audit."""

from types import SimpleNamespace

import pytest
from receipts import check_link, delivered_before


@pytest.mark.parametrize(
    "session,n,phase,expected",
    [
        (2, 9, "code", True),
        (2, None, "code", False),
        (2, 11, "code", False),
        (2, 5, "code", False),
        (3, 9, "code", False),
        (2, 9, "hypothesis", False),
    ],
)
def test_first_receipt_must_precede_this_decision(session, n, phase, expected):
    ref = "handoff-000001/000000.bin"
    entry = {ref: {"kind": "note", "bytes": 4}}
    start = SimpleNamespace(number=6, session=2, phase="code", index=entry)
    log = SimpleNamespace(
        receipt=lambda t, r: n,
        at=lambda i: SimpleNamespace(session=session, phase=phase, index=entry),
    )
    assert delivered_before(log, start, ref, 10) is expected


def test_same_text_must_match_original_version_and_bytes(tmp_path):
    ref = "observation-000001/checker.result"
    copy = "handoff-000001/000000.bin"
    log = SimpleNamespace(public=tmp_path)
    item = {
        "kind": "output",
        "source_condition": {"source_ref": "session-000001/current"},
    }
    target = dict(item, ref=copy, origin_ref=ref)
    first = SimpleNamespace(index={ref: item})
    later = SimpleNamespace(index={copy: target})
    for name in (ref, copy):
        path = tmp_path / name
        path.parent.mkdir()
        path.write_bytes(b"same objective")
    assert check_link(log, first, later, ref) == copy
    (tmp_path / copy).write_bytes(b"same objective ")
    with pytest.raises(ValueError, match="different copy"):
        check_link(log, first, later, ref)
    (tmp_path / copy).write_bytes(b"same objective")
    target["source_condition"] = {"source_ref": "session-000004/current"}
    with pytest.raises(ValueError, match="different copy"):
        check_link(log, first, later, ref)
