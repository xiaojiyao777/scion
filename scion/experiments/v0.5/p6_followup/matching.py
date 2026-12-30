"""Offline subject measurements, including later matches to either side of a pair."""

from dataclasses import replace

from p6_choice_factorial import packets
from tools.p6_cross_role import _versions
from tools.p6_loop_evidence import (
    _matched_parent,
    _pages,
    _physical,
    _receive,
    binary,
    read,
    require,
    same,
)
from tools.p6_research_loop import MISSING


def _normalized(log):
    # Ignore the optional private annotation only for binding a public request.
    turns = dict(log.turns)
    for n, t in turns.items():
        if t.response.get("action") == "observe" and "decision_note" in t.response:
            raw = t.response.copy()
            raw.pop("decision_note")
            turns[n] = replace(t, response=raw)
    return replace(log, turns=turns)


def _fresh(log, m):
    nxt = log.after(m.turn)
    folder = m.checker_ref.split("/")[0]
    refs = {m.checker_ref, f"{folder}/public.json", f"{folder}/public_request.json"}
    require(refs <= nxt.index.keys() - m.turn.index.keys(), "reused observation")
    if m.receipt is not None:
        at = log.at(m.receipt)
        require(
            at.session == m.turn.session and at.number > m.turn.number, "wrong receipt"
        )


def _equal(a, b):
    return (
        same(a.condition, b.condition)
        and same(a.budgets, b.budgets)
        and a.runner == b.runner
        and a.checker == b.checker
    )


def _pair(log, number):
    t = log.at(number)
    config = read(log.public, "configuration.json")
    require(
        t.phase == "code"
        and t.response["mode"] == "compare_sources"
        and t.response["action"] == "observe"
        and all(
            config[k] is True
            for k in (
                "public_observation_enabled",
                "matched_observations",
                "checker_readback",
                "paired_observations",
            )
        )
        and same(t.limits, config["budget"]),
        "unavailable pair",
    )
    a, b = packets.paired(log, t)
    for m in (a, b):
        _fresh(log, m)
        require(m.receipt == number + 1, "incomplete paired delivery")
    require(
        _equal(a, b)
        and a.request["input_ref"] == b.request["input_ref"]
        and a.checker_ref != b.checker_ref,
        "mismatched pair",
    )
    base, draft = (a, b) if a.role == "base" else (b, a)
    _versions(base, draft)
    return [a, b]


def paired(log, number):
    """Return both checked sides of compare_sources in execution order."""
    return _pair(_normalized(log), number)


def _source(log, child):
    """Find one earlier delivery, counting both standalone and nested addresses."""
    t = child.turn
    ref = child.request["match_ref"]
    row = t.index[ref]
    require(
        row["kind"] == "observation"
        and "origin_scope" not in row
        and row.get("availability", "available") == "available",
        "ineligible source",
    )
    origin = row.get("origin_ref", ref)
    session = t.session - int(origin != ref)
    hits = []
    for at in log.turns.values():
        if at.session != session or at.number > t.number:
            continue
        for result in at.public_delta:
            if result.get("action") != "observe":
                continue
            if result.get("ref") == origin:
                hits.append((at, None))
            for i, side in enumerate(result.get("runs", [])):
                if side.get("ref") == origin:
                    hits.append((at, i))
    require(len(hits) == 1, "missing or ambiguous match source")
    at, side = hits[0]
    require(at.ok and at.number <= t.number, "unconfirmed earlier source")
    if side is None:
        parent = _matched_parent(log, child)
        require(parent.turn.number == at.number - 1, "different match source")
        _fresh(log, parent)
        return parent, None
    require(
        origin == ref and "origin_ref" not in row and same(at.index[ref], row),
        "invalid paired origin",
    )
    pair = _pair(log, at.number - 1)
    parent = pair[side]
    require(
        parent.request["input_ref"] == child.request["input_ref"]
        and _equal(parent, child),
        "changed paired conditions",
    )
    return parent, next(m for m in pair if m.role == "base")


def _measure(log, number):
    initial = _physical(log, number, reference=True)
    _fresh(log, initial)
    # A direct readback must be this run's checker. A later separate read is
    # already checked by timeline() across as many pages as the author requested.
    if initial.request.get("read_checker"):
        nxt = log.after(initial.turn)
        (item,) = _pages(nxt, initial.turn, nxt.limits, initial.turn.options)
        delivered = replace(log, delivered={})
        _receive(delivered, {}, nxt, *item)
        if item[0]["complete"]:
            require(
                initial.receipt
                == delivered.receipt(initial.turn, initial.checker_ref)
                == nxt.number,
                "unconfirmed direct receipt",
            )
    _check_chain(log, initial)
    return initial


def _check_chain(log, current):
    descendants = []
    while "match_ref" in current.request:
        descendants.append(current)
        current, base = _source(log, current)
        if base is not None:
            # A matched second side already has its first side checked in _pair.
            for child in descendants:
                if child.role == "draft":
                    _versions(base, child)
                else:
                    require(
                        child.role == "base" and child.subject == base.subject,
                        "different paired base",
                    )
            break


def measure(log, number):
    """Verify one physical subject request; a missing receipt remains None."""
    return _measure(_normalized(log), number)


def _comparisons(log, samples, audit):
    for base in (m for m in samples if m.role == "base"):
        for draft in (m for m in samples if m.role == "draft"):
            if not _equal(base, draft):
                continue
            try:
                _versions(base, draft)
            except MISSING as exc:
                audit[str(draft.turn.number)]["mismatch"] = str(exc)
                continue
            both = all(m.receipt is not None for m in (base, draft))
            numeric = both and all(
                m.objective
                and (check := read(log.public, m.checker_ref))["consistency"]
                == check["feasibility"]
                == "pass"
                for m in (base, draft)
            )
            yield {
                "base": base.turn.number,
                "draft": draft.turn.number,
                "both_received": both,
                "numeric": numeric,
            }


def session(log, turns, traces):
    """Read a C session for new reviews. Keep the frozen session reader untouched."""
    prior, body, details = packets.session(log, turns, traces)
    if not any(t.response.get("mode") == "compare_sources" for t in turns):
        return prior, body, details
    normalized = _normalized(log)
    events = {e["n"]: e for e in body["events"]}
    audit = details["events"]
    subjects = {
        t.number: t.response["mode"]
        for t in turns
        if t.response.get("action") == "observe"
        and t.response.get("mode") in ("subject_run", "compare_sources")
    }
    # Rebuild subject evidence only. Keep analysis, development tests, author
    # statements and eligibility unchanged, including their original chronology.
    for event in events.values():
        event["received"] = [r for r in event["received"] if r["from"] not in subjects]
    samples = []
    for n, mode in subjects.items():
        entry, event = audit[str(n)], events[n]
        for field in ("raw", "mismatch"):
            entry.pop(field, None)
        event["measurements"] = []
        if event["effect"] == "已执行":
            event["effect"] = "待核"
        try:
            measured = (
                _pair(normalized, n)
                if mode == "compare_sources"
                else [_measure(normalized, n)]
            )
            pages = [
                (m, binary(log.public, m.checker_ref).decode())
                for m in measured
                if m.receipt is not None
            ]
        except MISSING as exc:
            entry.setdefault("unresolved", str(exc))
            continue
        entry.pop("unresolved", None)
        entry["raw"] = [m.checker_ref for m in measured]
        event["effect"] = "已执行"
        event["measurements"] = [
            {
                "role": m.role,
                "received": m.receipt,
                "settings": m.condition,
                "budget": m.budgets,
            }
            for m in measured
        ]
        for m, text in pages:
            events[m.receipt]["received"].append(
                {"from": n, "role": m.role, "text": text}
            )
        samples.extend(measured)
    body["same_conditions"] = list(_comparisons(log, samples, audit))
    return prior, body, details
