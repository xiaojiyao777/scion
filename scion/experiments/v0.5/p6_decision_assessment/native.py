"""Read only the one-C CLI rehearsal in test_native.py. Not a campaign grader."""

import json
from dataclasses import replace

from tools.p6_cross_role import _versions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import (
    _pages,
    _physical,
    _receive,
    binary,
    measure,
    read,
    require,
    same,
)
from tools.p6_research_loop import _edits, acted, statement

from .assess import Anchor, Case, Controls


def _paired(log, request):
    """Verify each native subrequest at the actual same-turn receipt location."""
    received = log.after(request)
    (packet,) = received.public_delta
    runs = packet["runs"]
    raw = request.response
    role = raw["first_role"]
    require(
        "first_role" in request.options
        and set(raw)
        == {
            "action",
            "mode",
            "first_role",
            "input_ref",
            "seed",
            "public_args",
            "limits",
        }
        and raw["action"] == "observe"
        and raw["mode"] == "compare_sources"
        and role in ("base", "draft")
        and len(runs) == 2
        and same(
            packet,
            {
                "action": "observe",
                "mode": "compare_sources",
                "ok": True,
                "reason_code": "COMPLETED",
                "runs": runs,
            },
        )
        and request.remaining_actions - received.remaining_actions == 4,
        "incomplete comparison",
    )
    for i, run in enumerate(runs):
        fields = (
            {"match_ref": runs[0]["ref"]}
            if i
            else {k: raw[k] for k in ("input_ref", "seed", "public_args", "limits")}
        )
        expected = dict(
            fields,
            action="observe",
            mode="subject_run",
            source_role=role,
            read_checker=True,
        )
        view = run.copy()
        page = view.pop("readback")
        require(
            page.get("complete") is True
            and page.get("via") == "read_checker"
            and page.get("text"),
            "missing full checker feedback",
        )
        # Old readers take one subject response and one page. Adapt only their shape.
        issued = replace(request, response=expected)
        delivered = replace(received, public_delta=[view, page])
        sublog = replace(
            log,
            turns={**log.turns, issued.number: issued, delivered.number: delivered},
            delivered={},
        )
        (item,) = _pages(delivered, issued, delivered.limits, issued.options)
        _receive(sublog, {}, delivered, *item)
        yield _physical(sublog, issued.number)
        role = "base" if role == "draft" else "draft"


def _test_and_export(log, test, ready):
    """Require byte equality of actual edits, tested draft and exported files."""
    (feedback,) = log.after(test).state_delta
    folder = f"development-tests/session-{test.session:06d}/000001"
    req = read(log.public, folder + "/request.json")
    result = read(log.public, folder + "/result.json")
    require(
        req["operation"] == result["operation"] == "development_test"
        and result["execution_state"] == "returned"
        and result["request_ref"] == folder + "/request.json"
        and same(
            feedback,
            dict(
                result["feedback"],
                request_ref=result["request_ref"],
                result_ref=folder + "/result.json",
            ),
        )
        and feedback["outcome"] == "passed"
        and feedback["ok"] is True
        and feedback["action"] == "test_patch"
        and feedback.get("falsifier_outcome") is None
        and same(req["draft_revision"], 1)
        and same(feedback["draft_revision"], 1),
        "test did not qualify this draft",
    )
    edits = _edits(test, test.state["latest_draft_patch"])
    tested = {d["file_path"]: binary(log.public, d["ref"]) for d in req["draft_files"]}
    row = read(log.root, "research_history.jsonl")  # exactly one exported record
    changes = row["patch"]["changes"]
    sent = {d["file_path"]: d["source"].encode() for d in changes}
    require(
        len(changes) == len(req["draft_files"]) == len(edits)
        and sent == tested == edits
        and ready.state["remaining_research_turns"] > 0
        and ready.state["remaining_test_calls"] > 0
        and ready.state["remaining_test_timeout_sec"] > 0
        and set(ready.response) <= {"action", "decision_note"},
        "missing choice or different exported draft",
    )
    # The submitted patch is evidence of a choice. Verification and screening
    # happen later and are returned separately, never in the reviewers' packets.
    step = read(log.root, "campaign_summary.json")["steps"][0]
    formal = {
        "recorded_outcome": row["outcome"],
        "verification_passed": step["verification_passed"],
        "failure_detail": step["failure_detail"],
        "screened": step.get("protocol_result") is not None,
        "campaign_end": read(log.root, "status.json")["run_result"][
            "last_execution_outcome"
        ],
    }
    return row["problem_id"], formal


def choice_text(raw):
    """Drop schema labels, retain the exact author text. Originals stay in llm_traces."""
    return raw["action"] + (
        "\n" + raw["decision_note"] if "decision_note" in raw else ""
    )


def extract(log, label):
    """Deliberately narrow. Refuse other flows instead of selecting later successes."""
    code = [log.at(t.number) for t in log.turns.values() if t.phase == "code"]
    actions = [t.response["action"] for t in code]
    paired = actions.count("observe") == 1
    observations = 1 if paired else 2
    revision, note, test, *measures, ready = code[-4 - observations :]
    require(
        len({t.session for t in code}) == 1
        and actions
        == ["read_source"] * (len(code) - 4 - observations)
        + ["revise", "write_research", "test_patch"]
        + ["observe"] * observations
        + ["ready"]
        and all(
            same(t.state["draft_revision"], 1)
            and same(t.state["latest_draft_patch"], revision.response["patch"])
            for t in [note, test, *measures, ready]
        ),
        "not the scripted flow",
    )
    acted(log, revision)
    statement(
        log,
        {"turn": note.number, "field": "content", "quote": note.response["content"]},
    )
    problem, formal = _test_and_export(log, test, ready)
    first = measures[0]
    if paired:
        text = test.response["decision_note"]
        require(
            "decision_note" in test.options
            and "decision_note" in ready.options
            and set(test.response) == {"action", "decision_note"}
            and ready.response.get("decision_note")
            and all(
                same(
                    t.state["decision_notes"],
                    [
                        {
                            "action": "test_patch",
                            "draft_revision": 1,
                            "turn_index": test.state["turn_index"],
                            "text": text,
                        }
                    ],
                )
                for t in (first, ready)
            ),
            "unconfirmed premeasurement statement",
        )
        prior = Anchor(test.session, test.number, 1, text)
        results = list(_paired(log, first))
    else:
        require(
            all(
                "decision_note" not in t.options and "first_role" not in t.options
                for t in code
            ),
            "mixed calibration variants",
        )
        prior = Anchor(note.session, note.number, 1, note.response["content"])
        results = [measure(log, t.number) for t in measures]
    sides = {r.role: r for r in results}
    base, draft = sides["base"], sides["draft"]
    require(
        all(r.receipt == r.turn.number + 1 for r in results)
        and results[-1].receipt == ready.number
        and same(base.condition, draft.condition)
        and same(base.budgets, draft.budgets)
        and base.runner == draft.runner
        and base.checker == draft.checker
        and base.request["input_ref"] == draft.request["input_ref"],
        "incomparable or undelivered",
    )
    _versions(base, draft)
    # In this calibration the sole two conditions are equality vs inequality
    # of the complete feasible objective on the single example. No quality ranking.
    signal = "holds" if same(base.objective, draft.objective) else "breaks"
    feedback = "\n".join(
        f"{m.role} " + binary(log.public, m.checker_ref).decode() for m in (base, draft)
    )
    controls = Controls(
        problem,
        first.question,
        base.subject,
        draft.subject,
        json.dumps(base.condition, sort_keys=True),
        json.dumps(base.budgets, sort_keys=True),
    )
    receipt = Anchor(ready.session, ready.number, 1, feedback)
    choice = Anchor(ready.session, ready.number, 1, choice_text(ready.response))
    return Case(
        label,
        controls,
        prior,
        first.number,
        receipt,
        choice,
        signal,
        "ready",
        True,
        1,
        draft.subject,
    ), formal


def read_rehearsal(folder, label):
    return extract(timeline(folder), label)
