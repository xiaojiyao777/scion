"""Child-only fixed JSON transport; all emitted payloads remain tainted."""

import json
import os


def read_request():
    with open("/input/request.json", encoding="utf-8") as stream:
        return json.load(stream)


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _encode_subject(value, maximum):
    """Keep the envelope and solution intact. The sandbox caps all streams."""
    raw = _encode(value)
    if len(raw) <= maximum:
        return raw

    import base64
    import zlib

    original = _encode(value["diagnostics"])
    total = len(original)
    transport = {
        "encoding": "zlib+base64",
        "total_bytes": total,
        "included_bytes": total,
        "complete": True,
        "data": base64.b64encode(zlib.compress(original)).decode("ascii"),
    }
    payload = {**value, "diagnostics": {"transport": transport}}
    packed = _encode(payload)
    if len(packed) <= maximum:
        return packed

    # Measure the smallest real omission notice, including both zero offsets.
    transport.update(
        encoding="base64", complete=False, data="", included_bytes=0, missing_range=[0, total]
    )
    room = maximum - len(_encode(payload))
    if room < 0:
        # Even the solution and omission notice may exceed the allowance.
        # Preserve the ordinary sandbox limit and exact partial capture.
        return raw
    # Base64 uses four ASCII bytes per three raw bytes. The two offsets
    # grow together as more digits are needed for the retained prefix.
    included = (room // 4) * 3
    while 4 * (included // 3) + 2 * (len(str(included)) - 1) > room:
        included -= 3
    transport.update(
        included_bytes=included,
        missing_range=[included, total],
        data=base64.b64encode(original[:included]).decode("ascii"),
    )
    return _encode(payload)


def emit(value, *, subject_output_bytes=None):
    raw = (
        _encode(value) if subject_output_bytes is None else _encode_subject(value, subject_output_bytes)
    )
    fd = int(os.environ["SCION_OBSERVATION_RESULT_FD"])
    while raw:
        raw = raw[os.write(fd, raw) :]
