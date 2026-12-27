"""Offline H-to-C evidence checks. No model, solver, semantic grade or study writes."""

import re
from itertools import groupby

from scion.proposal.engine.code_prompts import _split_code_context
from tools.p6_loop_evidence import (
    approved_projection,
    handoff_copies,
    measure,
    path,
    read,
    require,
    same,
)
from tools.p6_research_loop import MISSING, _edits, acted, nonempty, statement
from tools.p6_warehouse_registry import synchronized_registry


def _handoff(log, first):
    """Bind the actual selection, approved projection, system block and copies."""
    h = log.at(first.number - 1)
    require(
        first.ok
        and first.phase == "code"
        and first.state["turn_index"] == 0
        and h.phase == "hypothesis"
        and h.question == first.question
        and h.response["action"]
        in {"finalize_hypothesis", "select_hypothesis_candidate"}
        and same(approved_projection(h), first.approved),
        "unconfirmed H projection",
    )
    if h.response["action"] == "select_hypothesis_candidate":
        slot = h.response["slot"]
        (stage,) = [
            t
            for t in log.turns.values()
            if t.session == h.session
            and t.ok
            and t.number < h.number
            and t.response.get("action") == "stage_hypothesis_candidate"
            and same(t.response.get("slot"), slot)
            and same(
                log.after(t).state_delta,
                [
                    {
                        "action": "stage_hypothesis_candidate",
                        "ok": True,
                        "slot": slot,
                        "staged_count": slot,
                    }
                ],
            )
        ]
        require(same(approved_projection(stage), first.approved), "wrong staged H")

    traces = path(log.root, "llm_traces")
    trace = read(traces, sorted(traces.glob("*.json"))[first.number - 1].name)
    ctx = trace["structured_context"]
    require(
        trace["ok"] is True
        and same(ctx["approved_hypothesis"], first.approved)
        and same(trace["system_blocks"][1], _split_code_context(ctx)[0][1]),
        "unconfirmed C system block",
    )
    if not first.handoff:
        require(
            not h.response.get("handoff_refs")
            and not h.response.get("handoff_observations"),
            "missing copies",
        )
        return h, {}
    origin = first.index[first.handoff[0]]["origin_ref"]
    return h, handoff_copies(log, first, origin)


def _measurement(log, t):
    # Matching was optional. Include diagnostics even for old-style long requests.
    m = measure(log, t.number)
    request = read(log.public, m.checker_ref.rsplit("/", 1)[0] + "/input/request.json")
    m.budgets["diagnostics"] = request.get("subject_output_bytes")
    return m


def _group(log, first, copies, before):
    prefix = before.checker_ref.rsplit("/", 1)[0] + "/"
    names = [
        prefix + n for n in ("public.json", "public_request.json", "checker.result")
    ]
    refs = [copies.get(name) for name in names]
    return {
        "selected": [ref is not None for ref in refs],
        "read": [log.receipt(first, ref) if ref else None for ref in refs],
    }


def _versions(before, draft):
    """Check the actual edit base without assuming it is the initial champion."""
    expected = before.subject.copy()
    visible = {
        s["path"]: s["content"].encode()
        for s in draft.turn.editable["sources"]
        if s["visible"] and isinstance(s["content"], str)
    }
    for key, body in _edits(draft.turn, draft.turn.state["latest_draft_patch"]).items():
        require(expected.get(key) == visible.get(key), "different edit base")
        if body is None:
            del expected[key]
        else:
            expected[key] = body
    require(
        before.subject != expected
        and (
            draft.subject == expected or synchronized_registry(before, expected, draft)
        ),
        "unverified draft projection",
    )


def _decision(log, draft):
    """Follow the active patch from C entry through its first post-run change."""
    first = next(t for t in log.turns.values() if t.session == draft.session)
    require(
        same(first.state["draft_revision"], 0)
        and first.state.get("latest_draft_patch") is None,
        "unexpected initial draft",
    )
    for n in range(first.number, len(log.turns) + 1):
        turn = log.at(n)
        nxt = log.turns.get(n + 1)
        if not nxt or nxt.session != draft.session:
            return n
        requested = turn.response.get("action") == "revise"
        revisions = [r for r in nxt.state_delta if r.get("action") == "revise"]
        if requested or revisions:
            require(
                requested
                and len(revisions) == len(nxt.state_delta) == 1
                and type(revisions[0]["ok"]) is bool,
                "unconfirmed revision",
            )
            if revisions[0]["ok"]:
                require(type(nxt.state["draft_revision"]) is int, "invalid revision")
                acted(log, turn)
                if n >= draft.number:
                    return n
                continue
        # Failed revisions, observations and ordinary tools never change the draft.
        require(
            same(nxt.state["draft_revision"], turn.state["draft_revision"])
            and same(
                nxt.state.get("latest_draft_patch"),
                turn.state.get("latest_draft_patch"),
            ),
            "unexplained draft change",
        )


def _note_owner(log, turn):
    """A statement's exact bytes alone do not establish who wrote them or when."""
    nxt = log.after(turn)
    request = turn.response
    result = nxt.public_delta[0]
    ref = result["ref"]
    row = nxt.index.get(ref)
    saved = read(log.public, f"session-{turn.session:06d}-index.json")
    back = request.get("read_note", False)
    require(
        turn.phase == nxt.phase == saved["phase"] == "code"
        and set(request) <= {"action", "kind", "content", "supersedes_ref", "read_note"}
        and type(back) is bool
        and ("read_note" not in request or "read_note" in turn.options)
        and len(nxt.public_delta) == 1 + int(back)
        and (
            not back
            or (
                nxt.public_delta[1]["action"] == "read_research"
                and nxt.public_delta[1]["via"] == "read_note"
            )
        )
        and same(
            nxt.state_delta,
            [
                {
                    "action": r["action"],
                    "ok": r["ok"],
                    "result_available_in": "public_observation",
                }
                for r in nxt.public_delta
            ],
        ),
        "unconfirmed C note feedback",
    )
    require(
        re.fullmatch(r"materials/[0-9]{6}\.note", ref)
        and all(
            ref not in prior.index
            for prior in log.turns.values()
            if prior.number <= turn.number
        )
        and row
        and row["phase"] == "code"
        and set(row)
        <= {"ref", "kind", "bytes", "phase", "source_condition", "supersedes_ref"}
        and "source_condition" in row
        and same(row["bytes"], len(request["content"].encode()))
        and same(result, dict(row, action="write_research", ok=True))
        and same([entry for entry in saved["entries"] if entry["ref"] == ref], [row])
        and ("supersedes_ref" in request) == ("supersedes_ref" in row)
        and (
            "supersedes_ref" not in request
            or (
                row["supersedes_ref"] == request["supersedes_ref"]
                and turn.index[row["supersedes_ref"]].get("availability", "available")
                == "available"
            )
        ),
        "unconfirmed C note origin",
    )


def _pair(log, first, copies, before, draft):
    # A source declaration does not prove matching solver and checker environments.
    _versions(before, draft)
    ref = before.request["input_ref"]
    shared = before.turn.index[ref]["phase"] == "public"
    same_ref = draft.request["input_ref"] == (ref if shared else copies.get(ref))
    if shared and same_ref:
        require(
            same(before.turn.index[ref], draft.turn.index[ref]), "changed public source"
        )
    group = _group(log, first, copies, before)
    last = _decision(log, draft.turn)
    complete = max(group["read"]) if all(group["read"]) else None
    return {
        "h": before.turn.number,
        "draft": draft.turn.number,
        "revision": draft.turn.state["draft_revision"],
        "matched": "match_ref" in draft.request,
        "same_input": same_ref
        and same(before.condition["instance"], draft.condition["instance"]),
        "same_settings": all(
            same(before.condition[k], draft.condition[k])
            for k in ("seed", "public_args", "source_config")
        ),
        "same_limits": same(before.budgets, draft.budgets),
        "same_environment": before.runner == draft.runner
        and before.checker == draft.checker,
        "h_received": before.receipt,
        "baseline_received_by_c": complete,
        "draft_received": draft.receipt,
        "decision_boundary": last,
        "read_before_run": complete is not None and complete <= draft.turn.number,
        "both_by_boundary": bool(
            complete and draft.receipt and max(complete, draft.receipt) <= last
        ),
    }


def _observe(t):
    return (
        t.response.get("action") == "observe"
        and t.response.get("mode") == "subject_run"
    )


def sessions(log):
    """Enumerate C attempts, including missing evidence. Never expose private reasons."""
    for _, group in groupby(log.turns.values(), key=lambda t: t.session):
        turns = list(group)
        first, last = turns[0], turns[-1]
        if first.phase != "code":
            continue
        end = last.response.get("action", last.response.get("outcome"))
        row = {
            "first_c": first.number,
            "last_c": last.number,
            "last_revision": last.state.get("draft_revision"),
            "terminal_request": end
            if last.ok and end in ("ready", "finalize_patch", "abandon")
            else None,
            "runs": [],
            "pairs": [],
            "gaps": [],
        }
        try:
            export, copies = _handoff(log, first)
            row["h_export"] = export.number
            row["expected_effect_present"] = nonempty(
                first.approved.get("expected_effect")
            )
        except MISSING:
            row["gaps"].append({"turn": first.number, "stage": "handoff"})
            yield row
            continue
        baselines = []
        for t in log.turns.values():
            if t.session not in (export.session, first.session) or not _observe(t):
                continue
            item = {"turn": t.number, "role": t.response.get("source_role")}
            row["runs"].append(item)
            try:
                m = _measurement(log, t)
            except MISSING:
                nxt = log.turns.get(t.number + 1)
                if nxt and nxt.ok and nxt.session == t.session and nxt.public_delta:
                    status = nxt.public_delta[0]
                    if status.get("ok") is False or status.get("reason_code") not in (
                        None,
                        "COMPLETED",
                    ):
                        item["failed"] = True
                        continue
                row["gaps"].append({"turn": t.number, "stage": "measurement"})
                continue
            item["received"] = m.receipt
            if m.role == "current":
                item.update(_group(log, first, copies, m))
                baselines.append(m)
            elif m.role == "draft":
                item["revision"] = t.state["draft_revision"]
                for b in baselines:
                    try:
                        row["pairs"].append(_pair(log, first, copies, b, m))
                    except MISSING:
                        row["gaps"].append(
                            {"turn": t.number, "h": b.turn.number, "stage": "pair"}
                        )
        yield row


def verify(log, witness):
    """Return physical anchors only. Direction, conflict and causation require independent review."""
    before = _measurement(log, log.at(witness["h"]))
    draft = _measurement(log, log.at(witness["draft"]))
    first = next(t for t in log.turns.values() if t.session == draft.turn.session)
    export, copies = _handoff(log, first)
    require(
        before.role == "current"
        and before.turn.session == export.session
        and before.receipt is not None
        and before.turn.number < before.receipt <= export.number
        and draft.role == "draft"
        and draft.receipt is not None
        and same(draft.turn.state["draft_revision"], witness["revision"]),
        "wrong session, delivery or active revision",
    )
    prediction = witness["prediction"]
    require(
        prediction["field"] in {"hypothesis_text", "expected_effect", "target_weakness"}
        and nonempty(prediction["quote"])
        and prediction["quote"] in first.approved.get(prediction["field"], ""),
        "unconfirmed prediction",
    )
    pair = _pair(log, first, copies, before, draft)
    require(
        all(
            pair[k]
            for k in (
                "same_input",
                "same_settings",
                "same_limits",
                "same_environment",
                "read_before_run",
                "both_by_boundary",
            )
        ),
        "missing comparable measurements or timely delivery",
    )
    explanation = statement(log, witness["explanation"])
    if explanation.response["action"] == "write_research":
        _note_owner(log, explanation)
    action = log.at(witness["action"])
    require(
        first.session == explanation.session == action.session
        and draft.turn.number < draft.receipt <= explanation.number < action.number
        and explanation.number <= pair["decision_boundary"]
        and (
            action.number <= pair["decision_boundary"]
            or (
                explanation.number == pair["decision_boundary"]
                and explanation.response["action"] == "revise"
                and action.number <= _decision(log, log.after(explanation))
            )
        ),
        "wrong timing or session",
    )
    kind = acted(log, action)
    require(kind in {"observe", "revise", "abandon"}, "unsupported action")
    if kind == "observe":
        require(_measurement(log, action).receipt is not None, "unread follow-up")
    return {
        **pair,
        "h_export": export.number,
        "first_c": first.number,
        "explanation": explanation.number,
        "action": action.number,
        "kind": kind,
        "semantic_review_required": True,
    }
