"""Optional C-authored public note at abandonment. No audit fields enter here."""

import json

from scion.observation.config import TERMINAL_REASONS, PublicResearchStop
from scion.observation.source import ObservationError

_MAX_TEXT_CHARS = 2000
GUIDE = (
    "On abandon you may separately author public_judgment "
    "for a later H to read. This costs one public write in this turn. Explain why "
    "you are setting the proposal aside. You may include a claim, its scope or "
    "uncertainties, and distinct evidence_refs from your current material index. "
    "A citation does not read or verify the material. "
)


def judgment_schema(budget):
    return {
        "type": "object",
        "description": "Optional public note. Use nonempty trimmed text for each text field.",
        "additionalProperties": False,
        "required": ["why"],
        "properties": {
            **{
                key: {"type": "string", "minLength": 1, "maxLength": _MAX_TEXT_CHARS}
                for key in ("why", "claim", "scope")
            },
            "evidence_refs": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
                "uniqueItems": True,
                "maxItems": budget.max_collection_items,
            },
        },
    }


def _write_note(session, judgment, draft_revision):
    if (type(judgment) is not dict or "why" not in judgment
            or set(judgment) - {"why", "claim", "scope", "evidence_refs"}):
        raise ObservationError("REQUEST_INVALID")
    body = {
        "schema_version": 1,
        "operation": "code_abandon_judgment",
        "latest_draft_revision": draft_revision,
    }
    for key in ("why", "claim", "scope"):
        if key in judgment:
            text = judgment[key]
            if (type(text) is not str or not text or text != text.strip()
                    or len(text) > _MAX_TEXT_CHARS):
                raise ObservationError("REQUEST_INVALID")
            body[key] = text
    # The encoded body already includes the refs. Charge their bytes only once.
    refs = session._note_dependencies("", judgment.get("evidence_refs", []))
    body["evidence_refs"] = refs
    content = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    ref = session.service.write_material("note", content)
    # A failed session index leaves the new file for audit only. Close can still
    # publish all earlier materials without exposing an unindexed judgment.
    try:
        session._add(ref, "note", dependencies=refs)
        session.persist_index()
    except (Exception, KeyboardInterrupt) as error:
        if ref in session.own_refs:
            session.own_refs.remove(ref)
            session.entries.pop()
        if isinstance(error, ObservationError) and error.reason_code not in TERMINAL_REASONS:
            raise ObservationError("PERSISTENCE_ERROR") from None
        raise


def save_code_judgment(session, public_judgment, *, draft_revision):
    """Charge one ordinary write. Leave publication to the existing C close."""
    if (session.closed or session.phase != "code" or session.controller.continuity is None
            or not session.controller.public_abandon_note):
        raise ObservationError("REQUEST_INVALID")
    try:
        with session.service.action_scope():
            _write_note(session, public_judgment, draft_revision)
    except ObservationError as error:
        if error.reason_code in TERMINAL_REASONS:
            raise PublicResearchStop(error.reason_code, phase="code") from None
        if session.service.stopped:
            raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase="code") from None
        raise
    except OSError:
        raise PublicResearchStop("PERSISTENCE_ERROR", phase="code") from None
    except KeyboardInterrupt:
        raise PublicResearchStop("USER_INTERRUPTED", phase="code") from None
    except PublicResearchStop:
        raise
    except Exception:  # noqa: BLE001 - unknown host failures terminate without exposing details
        raise PublicResearchStop("INTERNAL_ERROR", phase="code") from None
    if session.service.stopped:
        raise PublicResearchStop("GLOBAL_RESEARCH_LIMIT", phase="code")
