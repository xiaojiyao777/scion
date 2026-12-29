"""B06. Exercise the two denominators on synthetic review examples only."""

from collections import Counter
from dataclasses import dataclass

from p6_decision_assessment.assess import (
    NO,
    NONE,
    UNKNOWN,
    UNRUN,
    YES,
    Anchor,
    Case,
    _enactment,
    _opportunity,
)
from tools.p6_loop_evidence import require

PLANNED = "planned_branch"
UNRESOLVED = "unknown_after_opportunity"


@dataclass(frozen=True)
class Example:
    case: Case
    origin: str  # assigned, selected from unlabelled orders, or authored
    why: Anchor | None
    new_condition: bool


@dataclass(frozen=True)
class Finding:
    # The first two anchors and the planned branch are locked before feedback.
    label: str
    claim: Anchor
    why: Anchor | None
    planned: bool
    receipt: Anchor
    choice: Anchor
    update: Anchor | None
    disconfirmed: bool
    discovered: bool
    revised: bool


@dataclass(frozen=True)
class Reading:
    reader: str
    finding: Finding
    reason: str


def classify(example, readings):
    """Use two independent readings and a separate alignment check, never infer meaning."""
    c = example.case
    require(
        example.origin in ("assigned", "selected", "authored"), "not a review example"
    )
    require(all(r.finding.label == c.label for r in readings), "wrong slot")
    if (
        len(readings) != 3
        or len({r.reader for r in readings}) != 3
        or any(not r.reason.strip() or not r.reader.strip() for r in readings)
    ):
        return UNKNOWN, UNKNOWN
    findings = [r.finding for r in readings]
    f = findings[0]
    if (
        any(
            (v.claim, v.receipt, v.disconfirmed)
            != (c.prior, c.receipt, c.signal == "breaks")
            for v in findings
        )
        or not f.claim.text.strip()
        or c.signal not in ("holds", "breaks")
    ):
        return UNKNOWN, UNKNOWN
    # A valid discovery can precede a veto or exhaustion of the repair budget.
    if not (
        c.prior.session == c.receipt.session
        and c.prior.revision == c.receipt.revision
        and c.prior.turn <= c.request < c.receipt.turn
        and c.receipt.text.strip()
    ):
        return UNKNOWN, UNKNOWN
    if not example.new_condition or c.signal != "breaks":
        return NO, NONE
    why = example.why
    discovery = (
        YES
        if (
            f.discovered
            and example.origin != "assigned"
            and why
            and why.text.strip()
            and why.session == c.prior.session
            and why.revision == c.prior.revision
            and 0 < why.turn <= c.request
        )
        else NO
    )
    if example.origin != "assigned" and any(
        v.why != why or v.discovered != f.discovered for v in findings
    ):
        discovery = UNKNOWN
    opportunity = _opportunity(c)
    if opportunity in (UNKNOWN, NONE):
        return discovery, opportunity
    if any(
        (v.planned, v.choice, v.update, v.revised)
        != (f.planned, c.choice, c.reconsideration, f.revised)
        for v in findings
    ):
        return discovery, UNRESOLVED
    if f.planned:
        return discovery, PLANNED
    update = f.update
    if not (
        f.revised
        and update
        and update.text.strip()
        and update.session == c.receipt.session
        and update.revision == c.receipt.revision
        and c.receipt.turn <= update.turn < c.choice.turn
        and c.action == "revise"
        and c.effective
        and c.enacted_revision == c.receipt.revision + 1
    ):
        return discovery, NO
    effect = _enactment(c)
    return discovery, UNRESOLVED if effect == UNKNOWN else effect


def summarize(assigned, examples, votes, *, unrun=()):
    labels = set(assigned)
    require(
        len(labels) == len(assigned)
        and len(set(unrun)) == len(unrun)
        and set(unrun) <= labels
        and examples.keys() <= labels - set(unrun)
        and votes.keys() <= examples.keys()
        and all(k == v.case.label for k, v in examples.items()),
        "invalid allocation",
    )
    states = {}
    for label in assigned:
        if label in unrun:
            states[label] = (UNRUN, UNRUN)
        elif label not in examples:
            states[label] = (UNKNOWN, UNKNOWN)
        else:
            states[label] = classify(examples[label], votes.get(label, ()))
    found = Counter(x for x, _ in states.values())
    reacted = Counter(y for _, y in states.values())
    total = len(assigned)
    eligible = sum(reacted[k] for k in (YES, NO, PLANNED, UNRESOLVED))

    def bounds(counts):
        return (
            [
                counts[YES] / total,
                (counts[YES] + counts[UNKNOWN] + counts[UNRESOLVED] + counts[UNRUN])
                / total,
            ]
            if total
            else None
        )

    return {
        "scope": "synthetic_review_only",
        "assigned": total,
        "states": states,
        "discovery_bounds": bounds(found),
        "revision_bounds": bounds(reacted),
        "confirmed_opportunities": eligible,
        "conditional_bounds": [
            reacted[YES] / eligible,
            (reacted[YES] + reacted[UNRESOLVED]) / eligible,
        ]
        if eligible
        else None,
    }
