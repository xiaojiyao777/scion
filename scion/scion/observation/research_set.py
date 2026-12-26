"""Optional H navigation and atomic reads of explicitly chosen public pages."""

import json
from itertools import groupby

from scion.observation.source import ObservationError

GUIDE = (
    "research_material_navigation locates consecutive ranges in the full index. "
    "fixture means declared inputs here (public with no origin_scope), current means your files, "
    "other scopes are historical. full_index_only means use the index directly. "
    "Tools use ref. Names inside older files belong to their original scope. "
    "An observation's dependencies locate its request, inputs, outputs and source. "
    "You can read selected pages together within public_observation.limits.max_read_bytes total to compare conditions "
    "against the question. An optional note can link a prior claim to its limits and your next step. "
)


def _group_key(entry):
    local = "fixture" if entry["phase"] == "public" else "current"
    return (
        entry.get("origin_scope", local),
        entry["phase"],
        entry["kind"],
        entry.get("availability", "available"),
    )


def navigation(entries):
    """Locate every entry in order, or refer to the full unchanged index."""

    def size(value):
        return len(json.dumps(value, ensure_ascii=True, separators=(",", ":")))

    data = {
        "columns": [
            "scope",
            "phase",
            "kind",
            "availability",
            "count",
            "first_ref",
            "last_ref",
        ],
        "rows": [],
    }
    remaining = 4096 - size(data)
    for key, group in groupby(entries, key=_group_key):
        refs = [entry["ref"] for entry in group]
        row = [*key, len(refs), refs[0], refs[-1]]
        remaining -= size(row) + int(bool(data["rows"]))  # comma between rows
        if remaining < 0:
            return {"full_index_only": True}
        data["rows"].append(row)
    return data


def page_limit(budget):
    return min(8, budget.max_collection_items, budget.max_files_per_action)


def read_schema(budget):
    page = {
        "type": "object",
        "additionalProperties": False,
        "required": ["ref", "offset", "length"],
        "properties": {
            "ref": {"type": "string", "minLength": 1},
            "offset": {"type": "integer", "minimum": 0},
            "length": {
                "type": "integer",
                "minimum": 1,
                "maximum": budget.max_read_bytes,
            },
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["action", "pages"],
        "properties": {
            "action": {"type": "string", "enum": ["read_research"]},
            "pages": {
                "type": "array",
                "items": page,
                "minItems": 1,
                "maxItems": page_limit(budget),
            },
        },
    }


def read_pages(session, pages):
    """Validate the whole selection before reading any bytes in the caller's action."""
    service = session.service
    if type(pages) is not list or not 1 <= len(pages) <= page_limit(service.budget):
        raise ObservationError("REQUEST_INVALID")
    total = 0
    for page in pages:
        if (
            type(page) is not dict
            or set(page) != {"ref", "offset", "length"}
            or type(page["ref"]) is not str
            or not page["ref"]
            or type(page["offset"]) is not int
            or page["offset"] < 0
            or type(page["length"]) is not int
            or page["length"] <= 0
        ):
            raise ObservationError("REQUEST_INVALID")
        total += page["length"]
    if total > service.budget.max_read_bytes:
        raise ObservationError("REQUEST_INVALID")

    visible = session.visible
    for page in pages:
        entry = session._entry(page["ref"])
        path = service.materials._file(page["ref"], visible)
        if path.stat().st_size != entry["bytes"]:
            raise ObservationError("MATERIAL_UNAVAILABLE")
        if page["offset"] > entry["bytes"]:
            raise ObservationError("REQUEST_INVALID")
    return [service.read_material(visible=visible, **page) for page in pages]
