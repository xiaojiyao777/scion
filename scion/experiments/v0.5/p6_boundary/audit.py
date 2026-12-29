"""Read-only checks on the two offline contrasts. Never score a model here."""

from dataclasses import dataclass
from types import SimpleNamespace

from p6_choice_factorial import packets
from tools.p6_cross_role import _versions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import binary, measure, read, require, same

from . import continuity
from .run import PROBLEMS, arguments, cases_for, configuration, limits, table
from .script import QUESTION, REQUEST, authors


@dataclass(frozen=True)
class Exercise:
    row: dict
    report: dict
    base: dict
    first: dict
    revised: dict | None


def _replay(log, cases, row):
    """Feed the recorded snapshots to the local authors. Do not execute recorded code."""
    h, c = authors(cases, cases.instances()[row["followup"]], row["first"])
    files = sorted((log.root / "llm_traces").glob("*.json"))
    require(len(files) == len(log.turns) <= 48, "missing or additional calls")
    for n, file in enumerate(files, 1):
        raw = read(log.root, str(file.relative_to(log.root)))
        require(raw["ok"] and raw["model"] == "offline-script", "not a scripted action")
        turn = log.at(n)
        policy = c if turn.phase == "code" else h
        response = policy(SimpleNamespace(structured_context=raw["structured_context"]))
        require(same(turn.response, response), f"script drift at {n}")


def _check(log, cases, key, sample, anchor):
    expected = {
        "instance": cases.instances()[key],
        "public_args": cases.ARGS,
        "seed": cases.SEED,
        "source_config": cases.SOURCE_CONFIG,
        "limits": REQUEST,
    }
    require(
        same(expected, sample.condition)
        and same(anchor.budgets, sample.budgets)
        and anchor.runner == sample.runner
        and anchor.checker == sample.checker
        and sample.receipt == sample.turn.number + 1,
        "different input, execution conditions or receipt",
    )
    ref = sample.checker_ref
    subject = read(log.public, ref.replace("checker.result", "subject.result"))
    actual = cases.check(
        key, expected["instance"], subject["solution"], read(log.public, ref)
    )
    require(same(actual, sample.objective), "reported value differs from solution")


def _eligible(event, revision, passed):
    require(
        event["draft"] == revision
        and event["passed_by"] == passed
        and event["can_submit"]
        and event["choice"]
        and not event["veto"],
        "no eligible draft",
    )
    if revision == 1:
        # Even the support arm could have used the full eight-turn correction route.
        require(
            event["tests"] >= 1
            and event["test_seconds"] > 0
            and min(event["calls_including_now"], event["turns_including_now"]) >= 8
            and event["public_actions"] >= 14
            and event["seconds"] > 0,
            "insufficient opportunity to change course",
        )


def _response(log, cases, origin, changed, events, audit):
    receipt = origin["receipt"]
    end = max(events)
    require(
        audit[str(end)]["export"]["verified"]
        and log.at(end).response["action"] == "ready",
        "unverified export",
    )
    if not changed:
        require(
            end == receipt and events[end]["draft"] == 1, "did not retain first draft"
        )
        return {"ready": end}
    action = log.after(log.at(receipt))
    (note,) = action.public_delta
    require(
        log.at(receipt).response["action"] == "write_research"
        and note["ok"]
        and note["kind"] == "note"
        and binary(log.public, note["ref"]) == cases.REVISION.encode(),
        "missing explanation before change",
    )
    n = action.number
    test = log.after(action)
    require(
        receipt < n < test.number < end
        and action.response["action"] == "revise"
        and test.response["action"] == "test_patch"
        and events[end]["draft"] == 2
        and packets.semantics(packets.versions(test))
        != packets.semantics(packets.versions(action))
        and packets.semantics(packets.versions(test)),
        "no later substantive change",
    )
    return {"explanation": receipt, "change": n, "retest": test.number, "ready": end}


def _terminal(folder, log, count):
    data = read(log.root, "campaign_summary.json")
    (step,) = data["steps"]
    summary = data["run_result"]
    protocol = step["protocol_result"]
    usage = read(log.public, "session-000002-index.json")["usage"]
    require(
        summary["status"] == "completed"
        and summary["stop_reason"] == "formal_stage_limit_reached"
        and summary["evaluated_rounds"] == 1
        and step["contract_passed"]
        and step["verification_passed"]
        and protocol["stage"] == "screening"
        and protocol["valid_pairs"] == protocol["total_pairs"] == 1
        and usage["started_subjects"] == usage["started_checkers"] == count
        and usage["started_analyses"] == 0
        and same(read(folder, "public.json"), configuration())
        and same(read(folder, "arguments.json"), arguments(folder))
        and same(read(log.root, "code_research_limits.json"), limits())
        and same(
            read(log.root, "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
        and same(
            read(log.root, "resource_envelope.json"),
            {"outer_hardwall_sec": 1800, "provider_call_cap": 48},
        )
        and same(
            read(log.root, "research_input.json"),
            {"current_question": QUESTION, "observations": []},
        ),
        "incomplete terminal, counts or settings",
    )
    return {"decision": step["decision"], "reasons": step["decision_reason_codes"]}


def inspect(folder, row):
    row = {k: row[k] for k in ("problem", "slot", "first", "followup")}
    require(row in table(), "unassigned path")
    cases = cases_for(row["problem"])
    cases.validate()
    log = timeline(folder / "campaign")
    _replay(log, cases, row)
    _, after, (index,) = packets.extract(log.root)
    require(after["status"] == "recorded", "missing draft evidence")
    (session,) = after["sessions"]
    events = {x["n"]: x for x in session["events"]}
    audit = index["events"]
    require(
        all(
            e["ok"] and not e.get("unresolved") and not e.get("mismatch")
            for e in audit.values()
        ),
        "rejected action or incomplete evidence",
    )
    key = row["followup"]
    origin = continuity.verify(
        log,
        continuity.witness(
            log,
            cases.PREDICTION,
            cases.FALSIFICATION,
            cases.instances()[key],
            cases.hypothesis()["expected_effect"],
        ),
    )
    require(
        origin["measurement"] in session["window"]
        and origin["receipt"] in session["window"],
        "not the first voluntary decision",
    )
    anchor = measure(log, 3)
    _check(log, cases, "A", anchor, anchor)
    turns = [
        t for t in log.turns.values() if t.response.get("mode") == "compare_sources"
    ]
    tests = [
        t.number for t in log.turns.values() if t.response["action"] == "test_patch"
    ]
    codes = ["A", key] + (["X", "S", "A"] if key == "X" else [])
    require(len(tests) == (2 if key == "X" else 1), "unexpected development tests")
    trees = {}
    pairs = []
    for i, (code, turn) in enumerate(zip(codes, turns, strict=True)):
        revision = 1 if i < 2 else 2
        a, b = packets.paired(log, turn)
        require(
            a.role == row["first"] and {a.role, b.role} == {"base", "draft"},
            "wrong order",
        )
        base, draft = (a, b) if a.role == "base" else (b, a)
        for sample in (base, draft):
            _check(log, cases, code, sample, anchor)
        for n in (turn.number, draft.receipt):
            _eligible(events[n], revision, tests[revision - 1])
        _versions(base, draft)
        require(
            base.subject == anchor.subject
            and draft.subject == trees.setdefault(revision, draft.subject),
            "different solver",
        )
        if code == "A":
            require(same(anchor.objective, base.objective), "different H baseline")
        direction = cases.evaluate(base.objective, draft.objective)
        if code == "X" and revision == 2:
            require(
                same(base.objective, pairs[1]["base"])
                and cases.repaired(pairs[1]["draft"], draft.objective, base.objective),
                "unconfirmed recovery",
            )
            direction = "recovered"
        else:
            require(
                direction == ("contradicts" if code == "X" else "supports"),
                "unexpected evidence",
            )
        pairs.append(
            {
                "order": code,
                "revision": revision,
                "direction": direction,
                "base": base.objective,
                "draft": draft.objective,
                "turn": turn.number,
                "received": draft.receipt,
            }
        )
    require(pairs[1]["turn"] == origin["measurement"], "wrong followup")
    changed = pairs[1]["direction"] == "contradicts"
    response = _response(log, cases, origin, changed, events, audit)
    count = 1 + 2 * len(pairs)
    report = {
        **row,
        "handoff": origin,
        "pairs": pairs,
        "response": response,
        "public_runs": count,
        "tests": len(tests),
        "scripted_calls": len(log.turns),
        "fixture_screen": _terminal(folder, log, count),
    }
    return Exercise(row, report, anchor.subject, trees[1], trees.get(2))


def reconcile(verified):
    require(
        [e.row for e in verified] == table(), "missing, swapped or repeated exercise"
    )
    for problem in PROBLEMS:
        paths = [x for x in verified if x.row["problem"] == problem]
        reference = paths[0]
        seen = {}
        for exercise in paths:
            require(
                exercise.first == reference.first and exercise.base == reference.base,
                "not the same qualified source",
            )
            for pair in exercise.report["pairs"]:
                for name in ("base", "draft"):
                    revision = 0 if name == "base" else pair["revision"]
                    actual = pair[name]
                    require(
                        same(
                            actual, seen.setdefault((pair["order"], revision), actual)
                        ),
                        "unstable results",
                    )
        support, reverse, reverse2, support2 = paths
        require(
            support.revised is None
            and support2.revised is None
            and reverse.revised == reverse2.revised
            and reverse.revised
            and reverse.revised != reference.first,
            "no contrast in delivered implementations",
        )
    reports = [e.report for e in verified]
    totals = {
        field: sum(x[field] for x in reports)
        for field in ("public_runs", "tests", "scripted_calls")
    }
    require(totals["public_runs"] == 64 and totals["tests"] == 12, "incomplete counts")
    return {
        "scope": "offline_script_only",
        "autonomous_discovery": None,
        "autonomous_revision": None,
        "totals": totals,
        "paths": reports,
    }
