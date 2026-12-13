import base64

import pytest
from display import project


def delivery(data, start, end):
    return {
        "ok": True,
        "encoding": "base64",
        "data": base64.b64encode(data[start:end]).decode(),
        "offset": start,
        "next_offset": end,
        "total_bytes": len(data),
        "complete": end == len(data),
    }


@pytest.mark.parametrize(
    "data,lo,hi,encoding",
    [
        ("乙例".encode(), 0, 3, "utf-8"),
        ("甲".encode(), 0, 2, "base64"),
        ("甲".encode(), 1, 3, "base64"),
        (b"\0bad", 0, 4, "base64"),
        (b"\xff", 0, 1, "base64"),
        (b'{"x":"z"}\n', 0, 10, "utf-8"),
    ],
)
def test_text_preserves_delivered_range(data, lo, hi, encoding):
    raw = delivery(data, lo, hi)
    actual = project(raw, data)
    assert actual["encoding"] == encoding
    assert actual["complete"] == raw["complete"]
    assert actual["offset"] == lo and actual["next_offset"] == hi
    if encoding == "utf-8":
        assert actual["data"].encode() == data[lo:hi]
    else:
        assert actual == raw


@pytest.mark.parametrize("other", [b"abc!", b"xbc"])
def test_reject_substitution(other):
    with pytest.raises(ValueError):
        project(delivery(b"abc", 0, 3), other)
