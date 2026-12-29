"""Read the 2026-12-28 pilot only. No runtime imports or scientific scoring."""

import argparse
import ast
import base64
import json
from collections import Counter
from pathlib import Path

REVISION = "898784a834f0abf672ee65094d7de94203da8c1d"
TURN = "code_research_turn"
FINAL = "code_research_finalize"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def within(folder, ref):
    path = folder / ref
    require(path.resolve() == path and path.is_relative_to(folder), "foreign reference")
    return path


def room(state, later):
    """Count the current ordinary turn once. Later calls exclude this request."""
    tests = state["remaining_test_calls"]
    seconds = state["remaining_test_timeout_sec"]
    turns = state["remaining_research_turns"]
    require(
        all(type(n) is int and n >= 0 for n in (later, tests, seconds, turns)),
        "invalid counts",
    )
    can_test = tests > 0 and seconds > 0
    return {
        "tests_left": tests,
        "test_seconds_left": seconds,
        "turns_including_this": turns,
        "calls_after_this": later,
        "test_then_receive": can_test and turns >= 2 and later >= 1,
        "revise_test_receive": can_test and turns >= 3 and later >= 2,
    }


def group_turns(traces):
    """Retain the physical request ordinal. A new C never inherits prior feedback."""
    current = []
    for number, item in enumerate(traces, 1):
        require(item["ok"] is True and item["attempt_index"] == 0, "unverified request")
        if item["request_kind"] == "hypothesis_research_turn":
            if current:
                yield current
                current = []
            continue
        require(item["request_kind"] in (TURN, FINAL), "unexpected request")
        ctx = item["structured_context"]
        state = ctx["code_research"]
        rendered = item["system_blocks"][-1]["text"]
        heading, _, body = rendered.partition("\n")
        require(
            heading == "## Bounded Code Research State" and json.loads(body) == state,
            "rendered state mismatch",
        )
        require(
            state["turn_index"] == len(current)
            and state["remaining_research_turns"] == 24 - len(current)
            and (current or not state["tool_results"])
            and state["remaining_test_calls"]
            == 2 - sum(t["action"] == "test_patch" for t in state["tool_results"]),
            "inconsistent turn or test count",
        )
        current.append((number, item))
    if current:
        yield current


def feedback(before, after):
    """Compare the feedback suffix, never the whole accumulated list as new tests."""
    a, b = (t["structured_context"]["code_research"] for t in (before, after))
    prefix = a["tool_results"]
    require(
        b["turn_index"] == a["turn_index"] + 1
        and b["tool_results"][: len(prefix)] == prefix,
        "nonadjacent feedback",
    )
    extra = b["tool_results"][len(prefix) :]
    require(extra, "missing adjacent feedback")
    if before["response"]["action"] == "revise" and extra[0]["ok"]:
        require(
            extra[0]["action"] == "revise"
            and b["draft_revision"] == a["draft_revision"] + 1
            and b["latest_draft_patch"] == before["response"]["patch"],
            "wrong revision",
        )
    else:
        require(
            a["draft_revision"] == b["draft_revision"]
            and a.get("latest_draft_patch") == b.get("latest_draft_patch"),
            "changed draft without revise",
        )
    return extra


def on_receipt(row, number, item):
    state = item["structured_context"]["code_research"]
    public = row["arm"] != "A"
    rules = item["tool_schema"]["oneOf"]
    actions = {rule["properties"]["action"]["enum"][0] for rule in rules}
    allowed = {"test_patch", "ready", "revise", "read_source", "search_source"}
    if public:
        allowed |= {"observe", "read_research", "write_research", "search_research"}
    ready = [r for r in rules if r["properties"]["action"]["enum"] == ["ready"]]
    require(
        item["request_kind"] == TURN
        and actions == allowed
        and len(ready) == 1
        and set(ready[0]["properties"]) == {"action"}
        and ready[0]["additionalProperties"] is False
        and "Choose exactly one bounded research action." in item["user_prompt"]
        and "Use ready to freeze the latest non-rejected candidate."
        in item["user_prompt"],
        "choice set drift",
    )
    cap = row["budget"]["physical_calls"]
    view = item["structured_context"].get("public_observation")
    require((view is not None) == public, "unexpected observation surface")
    if public:
        run = view["research_run"]
        ledger = run["provider_calls"]
        require(
            ledger["cap"] == cap
            and ledger["budget_admitted"] == number - 1
            and ledger["remaining"] == cap - number + 1
            and run["current_question"] == row["question"]
            and view["observation_enabled"] is True
            and view["materials_enabled"] == (row["arm"] == "C")
            and view["remaining_actions"] > 0,
            "public context or ledger drift",
        )
    return dict(
        room(state, cap - number), actions=sorted(actions), public_ledger=public
    )


def solve_syntax(script):
    """A syntactic lead only, never evidence of execution or a comparison."""
    return any(
        ast.unparse(node.func) in {"solve", "baseline_algorithm.solve", "solver.solve"}
        for node in ast.walk(ast.parse(script))
        if isinstance(node, ast.Call)
    )


def delivered_test(folder, row, previous, number, item, delta):
    state = item["structured_context"]["code_research"]
    require(
        len(delta) == 1 and delta[0]["action"] == "test_patch", "missing test feedback"
    )
    result = delta[0]
    script = previous["response"]["falsifier_source"]
    require(
        script
        and result["ok"] is True
        and result["draft_revision"] == state["draft_revision"]
        and result["outcome"] == "passed"
        and result["checks"]
        and all(c["outcome"] == "passed" for c in result["checks"])
        and result["falsifier_outcome"] in {"passed", "failed"},
        "unexpected pilot test record",
    )
    if row["arm"] != "A":
        pub = folder / "public_research"
        req = read(within(pub, result["request_ref"]))
        stored = read(within(pub, result["result_ref"]))
        require(
            req["draft_revision"] == result["draft_revision"]
            and within(pub, req["script_ref"]).read_bytes() == script.encode()
            and stored["request_ref"] == result["request_ref"]
            and stored["feedback"]
            == {
                k: v
                for k, v in result.items()
                if k not in {"request_ref", "result_ref"}
            },
            "retained script or feedback drift",
        )
    return {
        "test": number - 1,
        "solve_syntax": solve_syntax(script),
        "received": number,
        "revision": result["draft_revision"],
        "host": result["outcome"],
        "probe": result["falsifier_outcome"],
        "action": item["response"]["action"],
        **on_receipt(row, number, item),
    }


def public_results(item):
    return (
        item["structured_context"].get("public_observation", {}).get("tool_results", [])
    )


def checker_receipt(group, start, folder, obs):
    ref = str(Path(obs["ref"]).with_name("checker.result"))
    raw = within(folder, ref).read_bytes()
    for number, item in group[start:]:
        for page in public_results(item):
            if page.get("ref") == ref:
                require(
                    ref in obs["output_refs"]
                    and page["action"] == "read_research"
                    and page["ok"]
                    and page["complete"]
                    and page["offset"] == 0
                    and base64.b64decode(page["data"], validate=True) == raw
                    and ("text" not in page or page["text"].encode() == raw),
                    "incomplete checker receipt",
                )
                return number
    raise ValueError("missing checker receipt")


def check_conditions(first, second):
    a, b = read(first / "public_request.json"), read(second / "public_request.json")
    require(
        all(a[k] == b[k] for k in ("seed", "public_args", "limits", "input_ref"))
        and (first / "input/request.json").read_bytes()
        == (second / "input/request.json").read_bytes(),
        "unmatched input or budget",
    )


def observations(folder, group):
    """Only the requesting C's own observations. Never infer use from another attempt."""
    pub = folder / "public_research"
    runs = {}
    for idx, (number, item) in enumerate(group):
        request = item["response"]
        if request.get("action") != "observe":
            continue
        ctx = item["structured_context"]
        earlier = public_results(item)
        later = public_results(group[idx + 1][1])
        require(
            later[: len(earlier)] == earlier and len(later) > len(earlier),
            "missing public result",
        )
        obs = later[len(earlier)]
        ref = obs["ref"]
        archived = within(pub, ref)
        expanded = read(within(pub, obs["request_ref"]))
        role = request["source_role"]
        require(
            obs["action"] == "observe"
            and obs["ok"]
            and obs["mode"] == "subject_run"
            and obs["execution"] == "completed"
            and obs["data"] == "valid"
            and obs.get("match_ref") == request.get("match_ref")
            and obs["usage"]["started_subjects"]
            == obs["usage"]["started_checkers"]
            == 1
            and read(archived)
            == {k: v for k, v in obs.items() if k not in {"action", "ok"}}
            and ref not in runs
            and all(expanded[k] == v for k, v in request.items())
            and role in ("base", "draft")
            and obs["source_condition"]["role"] == role,
            "invalid observation",
        )
        source = {
            e["path"]: e["content"]
            for e in ctx["editable_source_context"]["sources"]
            if e["content"] is not None
        }
        if role == "draft":
            require(
                obs["source_condition"]["draft_revision"]
                == ctx["code_research"]["draft_revision"],
                "wrong observed draft",
            )
            source.update(draft_sources(item))
        require(
            source
            and all(
                within(archived.parent / "subject", k).read_bytes() == v.encode()
                for k, v in source.items()
            ),
            "wrong observed source",
        )
        match = request.get("match_ref")
        kind = None
        if match:
            if match in runs:
                require(
                    runs[match]["role"] == "draft"
                    and role == "base"
                    and runs[match]["revision"]
                    == ctx["code_research"]["draft_revision"]
                    and runs[match]["checker_received"] <= number,
                    "invalid earlier side",
                )
                origin = match
                kind = "same_C"
            else:
                origins = {
                    e["ref"]: e.get("origin_ref")
                    for e in ctx["research_material_index"]
                }
                origin = origins[match]
                require(
                    role == "draft"
                    and match in ctx["research_handoff"]
                    and within(pub, match).read_bytes()
                    == within(pub, origin).read_bytes()
                    and read(within(pub, origin))["source_condition"]["role"]
                    == "current",
                    "unverified handoff",
                )
                kind = "from_H"
            check_conditions(within(pub, origin).parent, archived.parent)
        runs[ref] = {
            "request": number,
            "role": role,
            "revision": obs["source_condition"].get("draft_revision"),
            "checker_received": checker_receipt(group, idx + 1, pub, obs),
            "matched": kind,
        }
    return list(runs.values())


def inspect_session(folder, row, group):
    tests, rejected = [], []
    first = group[0][1]["structured_context"]["approved_hypothesis"]
    last_pass = None
    vetoed = []
    for idx, (number, item) in enumerate(group):
        ctx = item["structured_context"]
        require(ctx["approved_hypothesis"] == first, "hypothesis changed")
        if idx:
            previous = group[idx - 1][1]
            delta = feedback(previous, item)
            action = previous["response"]["action"]
            if action == "test_patch":
                event = delivered_test(folder, row, previous, number, item, delta)
                tests.append(event)
                if event["probe"] == "failed":
                    vetoed.append(draft_sources(previous))
                last_pass = event if event["probe"] == "passed" else None
            elif action == "ready":
                require(
                    len(delta) == 1
                    and delta[0]["action"] == "ready"
                    and delta[0]["ok"] is False,
                    "unexplained post-ready turn",
                )
                rejected.append({"request": number - 1, "reason": delta[0]["reason"]})
            elif action == "revise" and delta[0]["ok"]:
                last_pass = None
    result = {
        "start": group[0][0],
        "tests": tests,
        "rejected": rejected,
        "observations": observations(folder, group),
    }
    if item["request_kind"] == FINAL:
        require(
            item["response"]["outcome"] == "abandon" and idx == 24,
            "unexpected finalize",
        )
        return dict(result, abandon=number)
    require(
        item["response"] == {"action": "ready"}
        and last_pass
        and last_pass["revision"] == ctx["code_research"]["draft_revision"]
        and draft_sources(item) not in vetoed,
        "no latest passing draft",
    )
    if last_pass["received"] != number:
        previous = group[-2][1]
        require(
            last_pass["received"] == number - 1
            and last_pass["action"] == "observe"
            and previous["response"]["match_ref"].startswith("handoff-")
            and previous["response"]["source_role"] == "draft",
            "unexpected delayed action",
        )
        require(
            result["observations"][-1]["matched"] == "from_H", "missing matched result"
        )
    return dict(result, ready=number, immediate=last_pass["received"] == number)


def draft_sources(item):
    """Rebuild only this pilot's two edit forms as text, never run a candidate."""
    ctx = item["structured_context"]
    patch = ctx["code_research"]["latest_draft_patch"]
    source = {
        e["path"]: e["content"] for e in ctx["editable_source_context"]["sources"]
    }
    files = {}
    for change in [patch, *patch.get("additional_changes", [])]:
        name = change["file_path"]
        require(change["action"] == "modify" and name not in files, "unexpected change")
        if change["edit_intent"] == "full_file":
            files[name] = change["content_after"]
        else:
            old = change["old_string"]
            require(
                change["edit_intent"] == "exact_replace"
                and old
                and old in source[name],
                "bad replace",
            )
            files[name] = source[name].replace(
                old, change["new_string"], -1 if change.get("replace_all") else 1
            )
    return files


def link_screen(folder, session, last, step, history):
    """Only first screening follows acceptance. Expanded stages stay in this chain."""
    h = last["structured_context"]["approved_hypothesis"]
    protocol = step["protocol_result"]
    raw = read(within(folder, protocol["raw_metrics_ref"]))
    require(
        step["verification_passed"] is True
        and step["hypothesis"]["text"] == h["hypothesis_text"]
        and protocol["stage"] == raw["stage"] == "screening"
        and protocol["gate_outcome"] == raw["gate_outcome"]
        and history["decision"]["value"] == step["decision"]
        and {c["file_path"]: c["source"] for c in history["patch"]["changes"]}
        == draft_sources(last),
        "screening link conflict",
    )
    session.update(
        screen=protocol["gate_outcome"],
        round=step["round"],
        last_decision=step["decision"],
    )


def slot(row, disposition, entry):
    folder = Path(row["campaign_dir"])
    paths = sorted((folder / "llm_traces").glob("*.json"))
    summary = read(folder / "campaign_summary.json")
    status = read(folder / "status.json")
    limits = read(folder / "code_research_limits.json")
    require(
        limits["max_turns"] == 24
        and limits["max_test_calls"] == 2
        and limits["max_test_total_timeout_sec"] == 60,
        "pilot limits drift",
    )
    ledger = summary["proposal_runtime"]["provider_calls"]
    require(
        disposition == entry["disposition"]
        and disposition["run_ref"] == row["run_ref"]
        and list(map(str, paths)) == disposition["trace_refs"]
        and len(paths)
        == disposition["costs"]["physical_calls"]
        == ledger["budget_admitted"]
        and ledger == status["proposal_runtime"]["provider_calls"]
        and ledger["cap"] == row["budget"]["physical_calls"]
        and ledger["remaining"] == ledger["cap"] - len(paths)
        and summary["run_result"] == status["run_result"],
        "pilot ledger drift",
    )
    histories = iter(
        map(json.loads, (folder / "research_history.jsonl").read_text().splitlines())
    )
    groups = group_turns(map(read, paths))
    sessions = []
    accepted = None
    count = 0
    for step in summary["steps"]:
        reason = step["execution_outcome"]["reason_code"]
        if reason == "PROVIDER_CALL_CAP_EXHAUSTED":
            require(ledger["remaining"] == 0, "early slot limit")
            continue
        if step["verification_passed"] is None:
            require(
                accepted is not None
                and reason == "EVALUATION_COMPLETED"
                and step["branch_id"] == accepted["branch_id"]
                and step["hypothesis"] == accepted["hypothesis"],
                "wrong candidate continuation",
            )
            if step["protocol_result"]["stage"] == "screening":
                require(
                    next(histories)["decision"]["value"] == step["decision"],
                    "expansion conflict",
                )
            sessions[-1]["last_decision"] = step["decision"]
            count += 1
            continue
        group = next(groups, None)
        require(group, "no code session for step")
        event = inspect_session(folder, row, group)
        sessions.append(event)
        if "abandon" in event:
            accepted = None
            require(reason == "CODE_RESEARCH_ABANDONED", "abandon drift")
            continue
        require(reason == "EVALUATION_COMPLETED", "missing evaluation")
        accepted = step
        link_screen(folder, event, group[-1][1], step, next(histories))
        count += 1
    require(
        next(histories, None) is None
        and next(groups, None) is None
        and count == disposition["costs"]["formal_evaluated_rounds"],
        "incomplete accounting",
    )
    return {
        "slot": row["sequence"],
        "arm": row["arm"],
        "calls": len(paths),
        "sessions": sessions,
    }


def public_totals(sessions):
    kinds = Counter()
    matches = Counter()
    for session in sessions:
        runs = session["observations"]
        kinds["+".join(sorted({event["role"] for event in runs})) or "none"] += 1
        matches.update(event["matched"] for event in runs if event["matched"])
    return {"sessions": dict(kinds), "matches": dict(matches)}


def audit(root):
    root = root.resolve(strict=True)
    op = root / "operator/execution"
    terminal = read(op / "batch-terminal.json")
    plan = read(root / "run-plan.json")
    ledger = read(op / "results.json")["dispositions"]
    assigned = read(root / "assignment.json")["runs"]
    require(
        terminal["complete_execution"] is True
        and len(ledger) == terminal["settled"] == 24
        and plan["framework_git_revision"] == REVISION,
        "wrong pilot or incomplete terminal",
    )
    slots = []
    for n, (row, disposition, original) in enumerate(
        zip(plan["sequential_runs"], ledger, assigned, strict=True), 1
    ):
        require(
            all(row[k] == original[k] for k in ("budget", "arm", "run_ref")),
            "allocation drift",
        )
        require(
            row["sequence"] == n
            and Path(row["campaign_dir"]) == root / f"runs/slot-{n:02}",
            "wrong slot",
        )
        slots.append(slot(row, disposition, read(op / f"{n:02}.json")))
    sessions = [s for row in slots for s in row["sessions"]]
    tests = [t for s in sessions for t in s["tests"]]
    passed = [t for t in tests if t["probe"] == "passed"]
    accepted = [s for s in sessions if "ready" in s]
    now = [s for s in accepted if s["immediate"]]
    total = sum(s["calls"] for s in slots)
    require(total == terminal["research_calls_upper"], "dispatch count drift")
    return {
        "summary": {
            "calls": total,
            "sessions": len(sessions),
            "tested_sessions": sum(bool(s["tests"]) for s in sessions),
            "tests": len(tests),
            "both_passed": len(passed),
            "rejected_ready": sum(len(s["rejected"]) for s in sessions),
            "accepted_by_arm": {
                arm: dict(
                    Counter(
                        "immediate" if s["immediate"] else "delayed"
                        for row in slots
                        if row["arm"] == arm
                        for s in row["sessions"]
                        if "ready" in s
                    )
                )
                for arm in ("A", "B", "C")
            },
            "accepted": len(accepted),
            "immediate": len(now),
            "all_C_public": public_totals(sessions),
            "immediate_public": public_totals(now),
            "immediate_solve_syntax": sum(s["tests"][-1]["solve_syntax"] for s in now),
            "room_after_pass": {
                k: dict(Counter(t["action"] for t in passed if t[k]))
                for k in ("test_then_receive", "revise_test_receive")
            },
            "first_screen": dict(Counter(s["screen"] for s in accepted)),
            "immediate_first_screen": dict(Counter(s["screen"] for s in now)),
            "immediate_last": dict(Counter(s["last_decision"] for s in now)),
            "promotions": sum(s["last_decision"] == "promote" for s in accepted),
        },
        "slots": slots,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(audit(parser.parse_args().root), ensure_ascii=False))
