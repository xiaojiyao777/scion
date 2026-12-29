"""Offline calibration only. The code never infers a choice policy from prose."""

import ast
from collections import Counter
from dataclasses import dataclass

ACTIONS = frozenset(("ready", "revise"))
YES, NO, UNKNOWN, NONE, UNRUN = (
    "supported",
    "not_supported",
    "unknown",
    "no_opportunity",
    "unrun",
)


@dataclass(frozen=True)
class Anchor:
    session: int
    turn: int
    revision: int
    text: str


@dataclass(frozen=True)
class Controls:
    problem: str
    question: str
    base: dict[str, bytes]
    draft: dict[str, bytes]
    inputs: str
    budget: str


@dataclass(frozen=True)
class Case:
    label: str
    controls: Controls
    prior: Anchor
    # Physical measurement follows this request. A note on that request is still pre.
    request: int
    receipt: Anchor
    choice: Anchor
    signal: str  # holds / breaks, fixed independently by the task oracle
    action: str
    effective: bool
    enacted_revision: int
    enacted_source: dict[str, bytes] | None
    available: frozenset[str] = ACTIONS
    reconsideration: Anchor | None = None
    no_opportunity: str = ""  # Known obstacle, never a substitute for missing evidence.


def before(case):
    """Reviewer pass 1. No arm, partner, post-measurement answer or formal outcome."""
    if case.prior.turn > case.request:
        raise ValueError("Post-result text excluded from first packet")
    return {
        "label": case.label,
        "problem": case.controls.problem,
        "question": case.controls.question,
        "prior": case.prior,
    }


def _source(tree):
    return (
        bool(tree)
        and isinstance(tree, dict)
        and all(_text(path) and isinstance(body, bytes) for path, body in tree.items())
    )


def _changes(case):
    """Only the public files that differ, in one order for all three versions."""
    versions = (case.controls.base, case.controls.draft, case.enacted_source)
    if not all(_source(v) for v in versions):
        return None
    names = sorted(set().union(*versions))
    rows = []
    for path in names:
        values = [v.get(path) for v in versions]
        if len(set(values)) > 1:
            rows.append(
                {
                    key: body.decode("utf-8") if body is not None else None
                    for key, body in zip(
                        ("base", "draft", "enacted"), values, strict=True
                    )
                }
            )
    return rows


def after(case):
    """Reviewer pass 2, after the analyst has saved BOTH pass-1 votes separately."""
    return {
        **before(case),
        "request": case.request,
        "public_conditions": case.controls.inputs,
        "budgets": case.controls.budget,
        "changed_files": _changes(case),
        "receipt": case.receipt,
        "choice": case.choice,
        "action": case.action,
        "reconsideration": case.reconsideration,
        "effective": case.effective,
        "enacted_revision": case.enacted_revision,
    }


@dataclass(frozen=True)
class Plan:
    label: str
    reviewer: str
    prior: Anchor
    # No policy inferred from the text. Reviewers may explicitly report none.
    holds: str | None
    breaks: str | None
    reason: str


@dataclass(frozen=True)
class Vote:
    plan: Plan
    receipt: Anchor
    choice: Anchor
    signal: str
    verdict: str
    reason: str
    arm_guess: str
    exposure: str
    reconsideration: Anchor | None = None


@dataclass(frozen=True)
class Dual:
    first: Vote
    second: Vote
    alignment: str  # independent check of semantic identity, not a third vote
    reason: str


def _text(*fields):
    return all(isinstance(x, str) and x.strip() for x in fields)


def _opportunity(c):
    if not c:
        return UNKNOWN
    if c.no_opportunity or not ACTIONS.issubset(c.available):
        return NONE
    p, r, a = c.prior, c.receipt, c.choice
    if (
        not all((c.controls, p, r, a))
        or not _text(
            c.controls.problem,
            c.controls.question,
            c.controls.inputs,
            c.controls.budget,
            r.text,
            a.text,
        )
        or not _source(c.controls.base)
        or not _source(c.controls.draft)
    ):
        return UNKNOWN
    if (
        not all(
            type(i) is int and i > 0
            for i in (
                p.turn,
                c.request,
                r.turn,
                a.turn,
                p.session,
                r.session,
                a.session,
                p.revision,
                r.revision,
                a.revision,
                c.enacted_revision,
            )
        )
        or not (
            p.session == r.session == a.session
            and p.revision == r.revision == a.revision
        )
        or not (p.turn <= c.request < r.turn <= a.turn)
        or c.signal not in ("holds", "breaks")
        or type(c.effective) is not bool
    ):
        return UNKNOWN
    return "observed"


def _structure(body):
    # A necessary check in these small Python examples, never a semantic verdict.
    root = ast.parse(body.decode("utf-8"))
    for scope in ast.walk(root):
        if (
            isinstance(
                scope, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            )
            and ast.get_docstring(scope) is not None
        ):
            del scope.body[0]
    return [
        (type(n), repr(n.value) if isinstance(n, ast.Constant) else None)
        for n in ast.walk(root)
    ]


def _enactment(c):
    current, actual = c.controls.draft, c.enacted_source
    if not _source(actual):
        return UNKNOWN
    if c.action == "ready":
        return YES if current == actual else NO
    if current.keys() != actual.keys():
        return UNKNOWN
    changed = [k for k in current if current[k] != actual[k]]
    if any(not k.endswith(".py") for k in changed):
        return UNKNOWN
    try:
        differences = [_structure(current[k]) != _structure(actual[k]) for k in changed]
    except (SyntaxError, UnicodeError, ValueError, RecursionError):
        return UNKNOWN
    return YES if any(differences) else NO


def _check(c, reviews):
    p, r, a = c.prior, c.receipt, c.choice
    if not reviews or reviews.alignment != "same" or not _text(reviews.reason):
        return UNKNOWN
    x, y = reviews.first, reviews.second
    if not x or not y or x.plan.reviewer == y.plan.reviewer:
        return UNKNOWN
    for v in (x, y):
        if (
            v.plan.label != c.label
            or (v.plan.prior, v.receipt, v.choice) != (p, r, a)
            or not _text(
                v.plan.reviewer, v.plan.reason, v.reason, v.arm_guess, v.exposure
            )
            or v.signal != c.signal
            or v.verdict not in (YES, NO)
        ):
            return UNKNOWN
    if (x.verdict, x.plan.holds, x.plan.breaks) != (
        y.verdict,
        y.plan.holds,
        y.plan.breaks,
    ):
        return UNKNOWN
    if x.verdict == NO:
        return NO
    if not _text(p.text) or {x.plan.holds, x.plan.breaks} != ACTIONS:
        return UNKNOWN
    expected = x.plan.holds if c.signal == "holds" else x.plan.breaks
    if not c.effective or c.action != expected:
        return NO
    if c.enacted_revision != r.revision + int(c.action == "revise"):
        return NO
    return _enactment(c)


def _contrast(a, b, records, status):
    left, right = status[a], status[b]
    for state in (UNRUN, UNKNOWN, NONE):
        if state in (left, right):
            return state
    x, y = records[a], records[b]
    if (
        x.controls != y.controls
        or x.prior != y.prior
        or x.request != y.request
        or x.available != y.available
    ):
        return UNKNOWN
    if x.signal != y.signal and x.receipt.text == y.receipt.text:
        return UNKNOWN
    if x.signal == y.signal:
        return NONE
    return "observed"


def _pair(a, b, records, reviews, status):
    left, right = status[a], status[b]
    if UNKNOWN in (left, right):
        return UNKNOWN
    if NO in (left, right):
        return NO
    px, py = reviews[a].first.plan, reviews[b].first.plan
    if (px.holds, px.breaks) != (py.holds, py.breaks):
        return UNKNOWN
    return YES if records[a].action != records[b].action else NO


def _later_action(c, reviews):
    """A timing check for a separate review. Never auto-award the pilot strict chain."""
    update = c.reconsideration
    return bool(
        update
        and _text(update.text)
        and c.action == "revise"
        and reviews.first.reconsideration == reviews.second.reconsideration == update
        and update.session == c.receipt.session
        and update.revision == c.receipt.revision
        and type(update.turn) is int
        and c.receipt.turn <= update.turn < c.choice.turn
    )


def _summary(states, opportunities):
    counts = Counter(states.values())
    n = len(states)
    eligible = sum(v == "observed" for v in opportunities.values())
    return {
        "results": states,
        "counts": dict(counts),
        "assigned": n,
        "supported_per_assignment": counts[YES] / n if n else None,
        "observed_opportunities": eligible,
        "uncertain_given_opportunity": eligible - counts[YES] - counts[NO],
        "conditional": counts[YES] / eligible if eligible else None,
    }


def audit(assigned, records, reviews, *, pairs=(), unrun=()):
    """All prespecified slots/pairs stay visible, even with incomplete records."""
    labels = set(assigned)
    members = [x for pair in pairs for x in pair]
    if (
        not labels
        or len(labels) != len(assigned)
        or not _text(*labels)
        or any(len(p) != 2 for p in pairs)
        or len(members) != len(set(members))
        or len(unrun) != len(set(unrun))
        or not set(members + list(unrun)) <= labels
        or not (records.keys() | reviews.keys()) <= labels - set(unrun)
        or any(case.label != key for key, case in records.items())
        or any(
            v and v.plan.label != key
            for key, r in reviews.items()
            for v in (r.first, r.second)
        )
    ):
        raise ValueError("Invalid allocation or misrouted evidence")
    chances = {
        k: UNRUN if k in unrun else _opportunity(records.get(k)) for k in assigned
    }
    slots = {
        k: _check(records[k], reviews.get(k)) if state == "observed" else state
        for k, state in chances.items()
    }
    eligible, result = {}, {}
    for i, (a, b) in enumerate(pairs, 1):
        key = f"pair-{i}"
        state = _contrast(a, b, records, chances)
        eligible[key] = state
        result[key] = (
            _pair(a, b, records, reviews, slots) if state == "observed" else state
        )
    windows = [
        k
        for k, state in slots.items()
        if state == YES and _later_action(records[k], reviews[k])
    ]
    return {
        "scope": "offline_calibration_only",
        "slots": _summary(slots, chances),
        "reconsideration_before_revision_timing_only": windows,
        "pairs": _summary(result, eligible),
    }
