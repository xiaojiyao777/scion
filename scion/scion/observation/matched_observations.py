"""Reuse one explicitly selected public measurement within the existing H/C permissions."""

import base64
import json
from dataclasses import dataclass, replace
from hashlib import sha256

from scion.observation import research_set
from scion.observation.source import ObservationError

GUIDE = (
    "On subject_run you may choose source_role and supply match_ref, the visible ref of a "
    "completed subject_run (kind observation) with a valid checker in this session. "
    "Omit input_ref, seed, public_args and limits to reuse all four. This runs only the chosen "
    "source now. Read earlier results separately with read_research. "
)
CODE_GUIDE = (
    "You may also match a complete observation handed over by H. Use the current handoff ref. "
    "origin_ref identifies the corresponding public.json, public_request.json, checker.result "
    "or input in H's records. "
)
HANDOFF_GUIDE = (
    "Optional. handoff_observations selects this H's completed subject_run observation refs "
    "with a valid checker. Each selects public.json, public_request.json, checker.result and "
    "the input if created here. Shared inputs stay visible. Historical inputs cannot be handed over. "
)

READ_GUIDE = (
    "You may use read_research with handoff_observation set to one current H handoff "
    "observation ref to read its public record, request and checker together. "
    "All three must fit max_read_bytes. The pages use your refs. Names inside each "
    "record belong to H. This does not run a solver. "
)

_KINDS = ("observation", "request", "output", "input")


@dataclass(frozen=True)
class Measurement:
    """Small, session-local equality checks. File access always uses the visible index."""

    refs: tuple[str, ...]
    content: tuple[tuple[int, bytes], ...]
    condition: str
    branch: str
    resources: tuple
    origins: tuple[str, ...] = ()


def _resources(service):
    budget = service.budget
    return (
        budget.per_action.scratch_bytes,
        budget.preparation_wall_seconds,
        budget.checker,
        service.bounded_subject_diagnostics,
    )


def remember(session, view, input_ref, view_bytes, request_bytes, checker, inputs):
    ref = view["ref"]
    checker_ref = ref.removesuffix("public.json") + "checker.result"
    if (
        view["usage"]["started_subjects"] != 1
        or view["usage"]["started_checkers"] != 1
        or checker_ref not in view["output_refs"]
    ):
        return
    session.measurements[ref] = Measurement(
        (ref, view["request_ref"], checker_ref, input_ref),
        tuple(
            (len(body), sha256(body).digest())
            for body in (view_bytes, request_bytes, checker, inputs)
        ),
        json.dumps(view["source_condition"], sort_keys=True),
        session.branch,
        _resources(session.service),
    )


def _verify(session, ref):
    session._entry(ref, "observation")
    item = session.measurements.get(ref)
    if item is None or item.branch != session.branch:
        raise ObservationError("REF_NOT_VISIBLE")
    if item.resources != _resources(session.service):
        raise ObservationError("MATERIAL_UNAVAILABLE")
    handed = bool(item.origins)
    phase = "hypothesis" if handed else session.phase
    if handed and (
        session.phase != "code"
        or json.loads(item.condition)
        != {
            "role": "current",
            "source_ref": f"session-{session.ordinal - 1:06d}/current",
        }
    ):
        raise ObservationError("REF_NOT_VISIBLE")
    # Resolve every member before opening any files. No traversal back into H's directory.
    for i, (name, kind) in enumerate(zip(item.refs, _KINDS, strict=True)):
        entry = session._entry(name, kind)
        if kind == "input" and not handed:
            # The current session may itself have used a visible input from its handoff or M.
            continue
        if handed:
            if kind == "input" and name == item.origins[i]:
                if name not in {e["ref"] for e in session.controller.fixtures}:
                    raise ObservationError("REF_NOT_VISIBLE")
                continue
            if (
                entry not in session.handoff_entries
                or entry.get("origin_ref") != item.origins[i]
            ):
                raise ObservationError("REF_NOT_VISIBLE")
        elif name not in session.own_refs or "origin_ref" in entry:
            raise ObservationError("REF_NOT_VISIBLE")
        if entry["phase"] != phase or "origin_scope" in entry:
            raise ObservationError("REF_NOT_VISIBLE")
        if (
            kind != "input"
            and json.dumps(entry["source_condition"], sort_keys=True) != item.condition
        ):
            raise ObservationError("MATERIAL_UNAVAILABLE")
    visible = session.visible
    bodies = {}
    for name, kind, (size, expected) in zip(
        item.refs, _KINDS, item.content, strict=True
    ):
        path = session.service.materials._file(name, visible)
        if session._entry(name)["bytes"] != size or path.stat().st_size != size:
            raise ObservationError("MATERIAL_UNAVAILABLE")
        with path.open("rb") as stream:
            body = stream.read(size + 1)
        if len(body) != size or sha256(body).digest() != expected:
            raise ObservationError("MATERIAL_UNAVAILABLE")
        if kind in {"request", "input"}:
            bodies[kind] = body
    return item, bodies


def expand_request(session, raw):
    item, bodies = _verify(session, raw["match_ref"])
    original = json.loads(bodies["request"])
    current = {key: original[key] for key in ("seed", "public_args", "limits")}
    return {**raw, **current, "input_ref": item.refs[-1]}, bodies["input"]


def offers_handoff_read(session):
    return (
        session.phase == "code"
        and session.controller.handoff_readback
        and session.controller.matched_observations
        and any(m.origins for m in session.measurements.values())
    )


def read_handoff(session, ref):
    """One explicit read of three already visible copies. Never follow H paths."""
    if not offers_handoff_read(session) or type(ref) is not str or not ref:
        raise ObservationError("REQUEST_INVALID")
    item = session.measurements.get(ref)
    if not item or not item.origins or item.branch != session.branch:
        raise ObservationError("REF_NOT_VISIBLE")
    budget = session.service.budget
    selected = item.content[:3]
    if (
        research_set.page_limit(budget) < 3
        or sum(n for n, _ in selected) > budget.max_read_bytes
    ):
        raise ObservationError("REQUEST_INVALID")
    _verify(session, ref)
    pages = research_set.read_pages(
        session,
        [
            {"ref": name, "offset": 0, "length": n}
            for name, (n, _) in zip(item.refs[:3], selected, strict=True)
        ],
    )
    for page, (n, expected) in zip(pages, selected, strict=True):
        body = base64.b64decode(page["data"], validate=True)
        if (
            not page["complete"]
            or page["total_bytes"] != n
            or len(body) != n
            or sha256(body).digest() != expected
        ):
            raise ObservationError("MATERIAL_UNAVAILABLE")
        page["text"] = body.decode("utf-8")
    return pages


def expand_selection(session, refs, groups):
    if (
        not session.controller.matched_observations
        or session.phase != "hypothesis"
        or type(groups) is not list
        or len(groups) > session.service.budget.max_collection_items
        or any(type(ref) is not str or not ref for ref in groups)
        or len(set(groups)) != len(groups)
    ):
        raise ObservationError("REQUEST_INVALID")
    selection = dict.fromkeys(refs)
    shared = {e["ref"] for e in session.controller.fixtures}
    for ref in groups:
        item, _ = _verify(session, ref)
        for member in item.refs:
            if member not in shared:
                if member not in session.own_refs:
                    raise ObservationError("REF_NOT_VISIBLE")
                selection[member] = None
    return list(selection)


def selected(session, entries):
    """Carry comparison data only for complete groups selected by H, including manual ones."""
    if not session.measurements:
        return ()
    copies = {e["origin_ref"]: e["ref"] for e in entries}
    copies.update({e["ref"]: e["ref"] for e in session.controller.fixtures})
    return tuple(
        replace(m, refs=tuple(copies[r] for r in m.refs), origins=m.refs)
        for m in session.measurements.values()
        if all(r in copies for r in m.refs)
    )
