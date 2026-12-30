"""Bounded, optional structural comparison of two already visible JSON inputs."""

import json
from itertools import zip_longest

from scion.observation.source import ObservationError
from scion.problem.public_input import PublicInputError

_MISSING = object()
GUIDE = (
    "compare_inputs takes refs [before, after] of two visible input files. "
    "It costs one public action. The two inputs together and the result must each fit "
    "max_read_bytes. Changes use JSON Pointer paths with zero-based array indexes. "
    "An omitted side means the value is absent. This compares JSON only. "
)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "refs"],
    "properties": {
        "action": {"type": "string", "enum": ["compare_inputs"]},
        "refs": {
            "type": "array",
            "minItems": 2,
            "maxItems": 2,
            "items": {"type": "string", "minLength": 1},
        },
    },
}


def changes(before, after, path=""):
    if type(before) is dict and type(after) is dict:
        for key in sorted(before.keys() | after.keys()):
            token = key.replace("~", "~0").replace("/", "~1")
            yield from changes(
                before.get(key, _MISSING), after.get(key, _MISSING), f"{path}/{token}"
            )
    elif type(before) is list and type(after) is list:
        for i, (left, right) in enumerate(
            zip_longest(before, after, fillvalue=_MISSING)
        ):
            yield from changes(left, right, f"{path}/{i}")
    elif type(before) is not type(after) or before != after:
        change = {"path": path}
        if before is not _MISSING:
            change["before"] = before
        if after is not _MISSING:
            change["after"] = after
        yield change


def compare(session, refs):
    if type(refs) is not list or len(refs) != 2:
        raise ObservationError("REQUEST_INVALID")
    svc = session.service
    # Authorize the whole request before reading or exposing any size information.
    for ref in refs:
        session._entry(ref, "input")
    paths = [svc.materials._file(ref, session.visible) for ref in refs]
    limit = svc.budget.max_read_bytes
    if sum(p.stat().st_size for p in paths) > limit:
        raise ObservationError("LIMIT_NOT_AVAILABLE")
    result = {"action": "compare_inputs", "ok": True, "refs": list(refs), "changes": []}

    def size(value):
        return len(json.dumps(value, ensure_ascii=True, separators=(",", ":")))

    remaining = limit - size(result)
    try:
        left, right = (svc._decode(session._bytes(ref, "input")) for ref in refs)
        for change in changes(left, right):
            remaining -= size(change) + bool(result["changes"])
            if remaining < 0:
                raise ObservationError("LIMIT_NOT_AVAILABLE")
            result["changes"].append(change)
    except (PublicInputError, RecursionError):
        raise ObservationError("INPUT_INVALID") from None
    if remaining < 0:
        raise ObservationError("LIMIT_NOT_AVAILABLE")
    # An added object can have user-defined keys disallowed in structured context.
    from scion.proposal.context_snapshot import _freeze_and_validate

    try:
        _freeze_and_validate(result, path="$", active_ids=set())
    except (TypeError, ValueError, RecursionError):
        raise ObservationError("INPUT_INVALID") from None
    return result
