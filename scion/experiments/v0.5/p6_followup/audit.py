"""Read-only reconciliation of the fixed, scripted timing controls."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from p6_boundary import audit as previous
from p6_boundary import continuity, script
from p6_boundary import run as base
from tools.p6_cross_role import _versions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import binary, measure, read, require, same

from . import assessment, exercise, matching


def _contains(text, value):
    """Look for the entire literal input, including JSON-escaped prompt content."""
    if isinstance(value, str):
        return text in value or json.dumps(text)[1:-1] in value
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return False
    return any(_contains(text, item) for item in value)


def delivery(folder, cases, row, log):
    """Replay the offline *authors*, never a program from the evidence directory."""
    cfg = exercise.config(cases, row["assignment"])
    require(same(read(folder, "public.json"), cfg), "different allocation")
    raw = cfg.pop("followup_input", None)
    require(same(read(log.public, "configuration.json"), cfg), "public configuration")
    if raw is None:
        require(not (log.root / "followup_input.json").exists(), "open input")
    else:
        require(
            binary(log.root, "followup_input.json") == raw.encode(), "operator input"
        )
    h, c = exercise.authors(cases)
    reveal = None
    traces = {}
    for n, f in enumerate(sorted((log.root / "llm_traces").glob("*.json")), 1):
        traces[n] = str(f.relative_to(log.root))
        t = log.at(n)
        record = read(log.root, traces[n])
        ctx = record["structured_context"]
        require(
            record["ok"] and record["model"] == "offline-script", "not a scripted call"
        )
        public = ctx["public_observation"]
        body = public.get("followup_input")
        if body is not None:
            require(
                body == raw
                and t.phase == "code"
                and record["request_kind"] == "code_research_turn",
                "wrong disclosure",
            )
            if reveal is None:
                reveal = n
        else:
            require(reveal is None, "disclosure disappeared")
        if raw is not None:
            require(
                not _contains(raw, [record["system_blocks"], record["tool_schema"]]),
                "system or tool data exposure",
            )
            if reveal is None:
                require(
                    not _contains(raw, [ctx, record["user_prompt"]])
                    and "followup_input" not in record["user_prompt"],
                    "early delivery",
                )
        author = h if t.phase == "hypothesis" else c
        require(
            same(t.response, author(SimpleNamespace(structured_context=ctx))),
            "script drift",
        )
    require(
        len(traces) == len(log.turns) <= 48 and (reveal is None) == (raw is None),
        "missing turns",
    )
    return traces, reveal


def terminal(folder, log, subjects):
    summary = read(log.root, "campaign_summary.json")
    (step,) = summary["steps"]
    result = summary["run_result"]
    protocol = step["protocol_result"]
    usage = read(log.public, "session-000002-index.json")["usage"]
    require(
        result["status"] == "completed"
        and result["stop_reason"] == "formal_stage_limit_reached"
        and result["evaluated_rounds"] == 1
        and step["contract_passed"]
        and step["verification_passed"]
        and protocol["stage"] == "screening"
        and protocol["valid_pairs"] == protocol["total_pairs"] == 1
        and usage["started_subjects"] == usage["started_checkers"] == subjects
        and usage["started_analyses"] == 0
        and same(read(folder, "arguments.json"), base.arguments(folder))
        and same(read(log.root, "code_research_limits.json"), base.limits())
        and same(
            read(log.root, "resource_envelope.json"),
            {"outer_hardwall_sec": 1800, "provider_call_cap": 48},
        )
        and same(
            read(log.root, "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
        and same(
            read(log.root, "research_input.json"),
            {"current_question": script.QUESTION, "observations": []},
        ),
        "terminal, cost or configuration mismatch",
    )
    return step["decision_reason_codes"]


def verify(folder, row):
    cases = base.cases_for(row["problem"])
    cases.validate()
    data = cases.instances()
    key = row["assignment"]
    later = "S" if key == "open" else key
    log = timeline(folder / "campaign")
    traces, reveal = delivery(folder, cases, row, log)
    report = assessment.inspect(
        log.root, main=data["A"], followup=data.get(key), reveal=reveal
    )
    origin = continuity.verify(
        log,
        continuity.witness(
            log,
            cases.PREDICTION,
            cases.FALSIFICATION,
            data[later],
            cases.hypothesis()["expected_effect"],
        ),
    )
    turns = [t for t in log.turns.values() if t.phase == "code"]
    _, session, details = matching.session(log, turns, traces)
    events = {e["n"]: e for e in session["events"]}
    tests = [t.number for t in turns if t.response["action"] == "test_patch"]
    require(
        not report["unresolved"]
        and len(tests) == 1 + (later == "X")
        and report["usage"]
        == [
            {
                "n": 10 if reveal else 11,
                "action": "compare_inputs",
                "followup": bool(reveal),
                "ok": True,
            }
        ],
        "missing actions",
    )
    if reveal:
        require(
            report["window"][0] == reveal == origin["adoption"] + 1
            and not report["earlier_input_turns"]
            and origin["adoption"] in report["prior_turns"]
            and report["pairs"][1]["by_revealed_ref"]
            and len(report["contrasts"]) == 1
            and report["contrasts"][0]["room"],
            "missing choice or changed order",
        )
    else:
        require(not report["contrasts"], "open sample counted as assigned")
    anchor = measure(log, 3)
    previous._check(log, cases, "A", anchor, anchor)
    trees = {}
    comparisons = []
    for i, (order, pair) in enumerate(
        zip(
            ["A", later] + (["X", "A"] if later == "X" else []),
            report["pairs"],
            strict=True,
        )
    ):
        n = pair["request"]
        revision = 1 if i < 2 else 2
        a, b = matching.paired(log, n)
        require(a.role == "base" and b.role == "draft", "pair order")
        for side in (a, b):
            previous._check(log, cases, order, side, anchor)
        for number in (n, b.receipt):
            previous._eligible(events[number], revision, tests[revision - 1])
        _versions(a, b)
        require(
            a.subject == anchor.subject
            and b.subject == trees.setdefault(revision, b.subject),
            "changed source",
        )
        if order == "A":
            require(same(anchor.objective, a.objective), "anchor changed")
        if i == 2:
            require(
                same(a.objective, comparisons[1]["base"])
                and cases.repaired(comparisons[1]["draft"], b.objective, a.objective),
                "no repair",
            )
        else:
            require(
                cases.evaluate(a.objective, b.objective)
                == ("contradicts" if order == "X" else "supports"),
                "wrong direction",
            )
        comparisons.append(
            {
                "order": order,
                "turn": n,
                "received": b.receipt,
                "base": a.objective,
                "draft": b.objective,
            }
        )
    require(origin["measurement"] == comparisons[1]["turn"], "wrong comparison")
    action = previous._response(
        log, cases, origin, later == "X", events, details["events"]
    )
    if later == "X":
        assessment.check_sequence(
            report,
            prior=origin["adoption"],
            request=origin["measurement"],
            update=action["explanation"],
            action=action["change"],
        )
    count = 1 + 2 * len(comparisons)
    return (
        dict(
            **row,
            tests=tests,
            calls=len(log.turns),
            subjects=count,
            adoption=origin["adoption"],
            reveal=reveal,
            window=report["window"],
            pairs=comparisons,
            action=action,
            screen=terminal(folder, log, count),
        ),
        anchor.subject,
        trees[1],
    )


def _prefix(folder, adoption):
    # Time, memory and byte-count telemetry in public data can vary across runs.
    traces = sorted((folder / "campaign/llm_traces").glob("*.json"))
    keys = ("request_kind", "system_blocks", "tool_schema", "response")
    return [
        {k: record[k] for k in keys}
        for f in traces[:adoption]
        for record in [read(f.parent, f.name)]
    ]


def reconcile(root):
    plan = exercise.table()
    require(
        same(read(root, "plan.json"), plan)
        and same(
            read(root, "terminal.json"), [dict(r, status="completed") for r in plan]
        )
        and binary(root, "exercise.py") == Path(exercise.__file__).read_bytes(),
        "unfinished or changed plan",
    )
    trees = {}
    common = {}
    output = []
    for row in plan:
        report, original, first = verify(root / row["slot"], row)
        require(
            trees.setdefault(row["problem"], (original, first)) == (original, first),
            "different base or draft",
        )
        prefix = _prefix(root / row["slot"], report["adoption"])
        require(
            report["adoption"] == 8
            and same(common.setdefault(row["problem"], prefix), prefix),
            "different instructions, tools or actions before assignment",
        )
        output.append(report)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(reconcile(args.root), ensure_ascii=False, indent=2))
