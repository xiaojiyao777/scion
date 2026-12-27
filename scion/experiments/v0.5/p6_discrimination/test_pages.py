"""Only synthetic pages. No solver or provider."""

from base64 import b64encode

import pytest
from p6_discrimination import pages


def result(raw):
    return {
        "ok": True,
        "ref": "r",
        "offset": 0,
        "total_bytes": len(raw),
        "next_offset": min(len(raw), pages.PAGE),
        "encoding": "base64",
        "data": b64encode(raw[: pages.PAGE]).decode(),
        "complete": len(raw) <= pages.PAGE,
    }


BODY = (
    pages.HEADER.encode()
    + b'{"routes":[[1,2]]}, "reported_objective": {}, "diagnostics": '
)


@pytest.mark.parametrize("tail", [b"{}}", b'"' + b"x" * pages.PAGE + b'"}'])
def test_solution_under_budget(tail):
    assert pages.solution(result(BODY + tail), "r") == {"routes": [[1, 2]]}


@pytest.mark.parametrize(
    "raw",
    [
        BODY[:70],
        BODY[5:],
        BODY.replace(b"reported_objective", b"other"),
        BODY.replace(b"[1,2]", b"[" + b"1," * 3000 + b"2]"),
    ],
)
def test_wrong_or_incomplete_solution(raw):
    with pytest.raises(ValueError):
        pages.solution(result(raw), "r")


@pytest.mark.parametrize(
    "bad",
    [
        {"ok": False},
        {"ref": "s"},
        {"offset": 1},
        {"data": ""},
        {"total_bytes": 2},
        {"next_offset": 4},
        {"complete": False},
    ],
)
def test_reject_partial_or_other_read(bad):
    with pytest.raises(ValueError):
        pages.solution(dict(result(BODY + b"{}}"), **bad), "r")
