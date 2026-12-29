"""Offline anchors for explicit, voluntary transfer of a falsifiable claim.

Only the calibrated transport scripts have a fixed acknowledgement. Historical
campaigns use inventory() alone. Neither path reads meaning out of keywords.
"""

import json

from p6_choice_factorial.packets import paired, tested, versions
from scion.proposal.bounded_research import bounded_json
from tools.p6_cross_role import _handoff, _versions
from tools.p6_loop_evidence import binary, path, read, require, same
from tools.p6_research_loop import nonempty

FIELDS = ("observable_prediction", "falsification_condition")


def _trace(log, turn):
    traces = path(log.root, "llm_traces")
    return read(traces, sorted(traces.glob("*.json"))[turn.number - 1].name)


def _binding(log):
    h_session, c_session = sorted({t.session for t in log.turns.values()})
    first = next(t for t in log.turns.values() if t.session == c_session)
    h, copies = _handoff(log, first)
    context = _trace(log, first)["structured_context"]
    require(
        h.session == h_session
        and h.response["action"] == "finalize_hypothesis"
        and not (
            set(context)
            - {
                "approved_hypothesis",
                "code_research",
                "editable_source_context",
                "public_observation",
                "research_material_index",
                "research_handoff",
            }
        )
        and "research_basis" not in first.state
        and tuple(context.get("research_handoff", ())) == first.handoff,
        "expected one direct H and its C",
    )
    summary = read(log.root, "campaign_summary.json")
    require(
        same(summary["run_result"], read(log.root, "status.json")["run_result"])
        and summary["run_result"]["status"] == "completed",
        "incomplete campaign",
    )
    (step,) = [s for s in summary["steps"] if s.get("hypothesis")]
    approved = first.approved
    proposal = step["hypothesis"]
    basis = h.response["research_basis"]
    selected = step["selected_hypothesis_research_basis"]
    require(
        step["contract_passed"] is True
        and proposal["text"] == approved["hypothesis_text"]
        and all(
            approved[k] == proposal[k]
            for k in ("action", "target_file", "change_locus")
        )
        and set(basis) == set(selected) - {"history_review"}
        and all(same(selected[k], v) for k, v in basis.items())
        and all(nonempty(basis[k]) for k in FIELDS),
        "unapproved H or changed basis",
    )
    return first, h, copies, basis


def inventory(log):
    """Count authored text, selection and actual delivery, never semantic adoption."""
    first, h, copies, basis = _binding(log)
    approved = first.approved
    notes = []
    for t in log.turns.values():
        raw = t.response
        if (
            t.session != h.session
            or not t.ok
            or raw.get("action") != "write_research"
            or raw.get("kind") != "note"
        ):
            continue
        result = log.after(t).public_delta[0]
        if result["ok"] is not True:
            continue
        origin = result["ref"]
        text = raw["content"]
        require(
            origin not in t.index
            and same(result, dict(h.index[origin], action="write_research", ok=True))
            and h.index[origin]["kind"] == "note"
            and h.index[origin]["phase"] == "hypothesis"
            and "origin_scope" not in h.index[origin]
            and nonempty(text)
            and binary(log.public, origin) == text.encode(),
            "wrong H note",
        )
        ref = copies.get(origin)
        notes.append(
            {
                "written": t.number,
                "selected": ref is not None,
                "received": log.receipt(first, ref) if ref else None,
                **{k: basis[k] in text for k in FIELDS},
            }
        )
    require(
        sum(n["selected"] for n in notes)
        == sum(first.index[r]["kind"] == "note" for r in first.handoff),
        "unaccounted note",
    )
    return {
        "h": h.number,
        "first_c": first.number,
        "expected_effect": nonempty(approved.get("expected_effect")),
        "projection": {
            k: any(isinstance(v, str) and basis[k] in v for v in approved.values())
            for k in FIELDS
        },
        "notes": notes,
    }


def _positions(log):
    c = [t for t in log.turns.values() if t.phase == "code"]
    tests = [t.number for t in c if t.response.get("action") == "test_patch"]
    pairs = [
        t.number
        for t in c
        if t.response.get("action") == "observe"
        and t.response.get("mode") == "compare_sources"
    ]
    require(tests and len(pairs) >= 2 and tests[0] < pairs[0], "missing test or pairs")
    require(
        all(
            t.number in pairs
            for t in c
            if t.number <= pairs[1] and t.response.get("action") == "observe"
        ),
        "other C measurement before the scripted comparisons",
    )
    return tests[0], pairs[0], pairs[1]


def witness(log, prediction, falsification, instance, effect):
    """Pin the first test and the second comparison. Never search for a success."""
    test, _, second = _positions(log)
    return {
        "prediction": prediction,
        "falsification": falsification,
        "instance": instance,
        "effect": effect,
        "adoption": test,
        "measurement": second,
    }


def _adoption(log, first, note, test):
    received = log.after(test)
    (ref,) = first.handoff
    text = f"我采纳来自{ref}的待验判断。{note}"
    entry = {
        "turn_index": test.state["turn_index"],
        "action": "test_patch",
        "draft_revision": test.state["draft_revision"],
        "text": text,
    }
    require(
        test.session == first.session
        and "decision_note" in test.options
        and test.response.get("decision_note") == text
        and same(received.state.get("decision_notes"), [entry]),
        "missing explicit C adoption",
    )
    trace = _trace(log, received)
    require(
        bounded_json([entry]) in trace["user_prompt"]
        and same(
            json.loads(trace["system_blocks"][-1]["text"].partition("\n")[2]),
            {k: v for k, v in received.state.items() if k != "decision_notes"},
        ),
        "private C note delivery",
    )
    (feedback,) = received.state_delta
    tested(log, test, received, feedback, versions(test))
    require(
        feedback["ok"] is True
        and feedback["outcome"] == "passed"
        and feedback["falsifier_outcome"] == "passed",
        "unqualified first draft",
    )


def _pair(log, turn):
    sides = {m.role: m for m in paired(log, turn)}
    require(
        set(sides) == {"base", "draft"}
        and all(
            m.receipt == turn.number + 1
            and m.objective
            and (check := read(log.public, m.checker_ref))["consistency"]
            == check["feasibility"]
            == "pass"
            for m in sides.values()
        ),
        "missing complete comparison",
    )
    base, draft = sides["base"], sides["draft"]
    require(
        same(base.condition, draft.condition)
        and same(base.budgets, draft.budgets)
        and base.runner == draft.runner
        and base.checker == draft.checker,
        "unmatched comparison",
    )
    _versions(base, draft)
    return sides


def verify(log, witness):
    """Verify the exact *script* path through the first follow-up receipt."""
    report = inventory(log)
    first = log.at(report["first_c"])
    h = log.at(report["h"])
    basis = h.response["research_basis"]
    note = witness["prediction"] + "\n" + witness["falsification"]
    (entry,) = report["notes"]
    require(
        same(
            [basis[k] for k in FIELDS],
            [witness["prediction"], witness["falsification"]],
        )
        and nonempty(witness["effect"])
        and first.approved["expected_effect"] == witness["effect"]
        and not any(report["projection"].values())
        and log.at(entry["written"]).response["content"] == note
        and entry["selected"]
        and entry["received"] is not None,
        "incomplete approved transfer",
    )
    test, primary, second = _positions(log)
    (ref,) = first.handoff
    delivered = log.after(first)
    require(
        same(test, witness["adoption"])
        and same(second, witness["measurement"])
        and first.response.get("action") == "read_research"
        and first.response.get("ref") == ref
        and delivered.number == entry["received"] <= test
        and delivered.public_delta[0].get("ref") == ref
        and delivered.public_delta[0].get("complete") is True,
        "late or misattributed adoption",
    )
    t = log.at(test)
    _adoption(log, first, note, t)
    for n in range(test + 1, second + 2):
        current = log.at(n)
        require(
            current.session == first.session
            and same(current.state["draft_revision"], t.state["draft_revision"])
            and same(current.state["latest_draft_patch"], t.state["latest_draft_patch"])
            and (
                n == test + 1
                or not any(d.get("action") == "test_patch" for d in current.state_delta)
            ),
            "test or draft changed",
        )
    main = _pair(log, log.at(primary))
    later = _pair(log, log.at(second))
    a, b = main["base"], later["base"]
    require(
        not same(a.condition["instance"], b.condition["instance"])
        and same(b.condition["instance"], witness["instance"])
        and same(dict(a.condition, instance=None), dict(b.condition, instance=None))
        and same(a.budgets, b.budgets)
        and a.runner == b.runner
        and a.checker == b.checker
        and all(main[k].subject == later[k].subject for k in main),
        "wrong follow-up, solver or budget",
    )
    return report | {
        "note_received": entry["received"],
        "adoption": test,
        "measurement": second,
        "receipt": second + 1,
        "revision": t.state["draft_revision"],
    }
