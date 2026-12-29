"""Two-pass offline review of the eight assigned campaigns. Never run submitted code."""

import argparse
import ast
import base64
import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from scion.proposal.bounded_research import bounded_json
from tools.p6_cross_role import _versions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import (
    _matched_parent,
    _pages,
    _physical,
    _receive,
    binary,
    path,
    read,
    require,
    same,
    unique,
)
from tools.p6_research_loop import MISSING, _edits, nonempty

LABELS = [f"{i:03}" for i in range(1, 9)]
REFS = [f"slot-{i:02}" for i in range(1, 9)]
READERS = ("alpha", "beta")
BLOCK = re.compile(
    r"(?i)\b(?:decision_notes?|compare_sources|paired_observations|first_role|"
    r"max_decision_note_chars|code_research_(?:turn|finalize)|test_patch|write_research|"
    r"read_research|read_checker|subject_run|source_role|falsifier_source|match_ref|"
    r"public_observation|research_run|read_source|search_source|observe|revise|ready|"
    r"pair_incomplete|matched_observations|read_note|slot-\d+|gpt-[\w.\-]+|p6_choice_factorial|[np][01][np][01])\b|"
    r"(?<!\w)(?:/|(?:materials|operators|observation-\d+|handoff-\d+|tests)/)(?:[\w.-]+/)*[\w.-]+|(?:[\w.-]+/)*[\w-]+\.(?:py|jsonl?|yaml|bin)\b"
)
ACTIONS = {
    "ready": "提交",
    "abandon": "停止",
    "revise": "改稿",
    "test_patch": "开发检查",
    "observe": "测量",
    "write_research": "记录",
    "read_source": "查阅",
    "search_source": "查阅",
    "read_research": "回读",
    "search_research": "检索",
    "finalize_patch": "终选提交",
}


def blind(value):
    if isinstance(value, str):
        return BLOCK.sub("〈隐去〉", value)
    if isinstance(value, list):
        return [blind(v) for v in value]
    if isinstance(value, dict):
        return {blind(k): blind(v) for k, v in value.items()}
    return value


def authored(raw):
    """Use only primary authored material. Never forward tool schemas or imported source."""
    fields = ["reason", "decision_note", "falsifier_source", "content"]
    words = {k: raw[k] for k in fields if nonempty(raw.get(k))}
    patch = raw.get("patch") or {}
    for i, p in enumerate([patch, *patch.get("additional_changes", [])]):
        for k in (
            "reason",
            "test_hint",
            "full_file_reason",
            "new_string",
            "content_after",
        ):
            if nonempty(p.get(k)):
                words[f"patch/{i}/{k}"] = p[k]
    return words


def versions(t):
    patch = t.state.get("latest_draft_patch")
    edits = _edits(t, patch)
    entries = [patch, *patch.get("additional_changes", [])] if patch else []
    before = {s["path"]: s["content"] for s in t.editable["sources"] if s["visible"]}
    return {
        p["file_path"]: (p["action"], before.get(p["file_path"]), edits[p["file_path"]])
        for p in entries
    }


def semantics(version):
    def tree(value):
        try:
            return ast.dump(ast.parse(value)) if value is not None else None
        except (SyntaxError, ValueError, RecursionError):
            return None

    return {
        k: tree(v)
        for k, (_, original, v) in version.items()
        if tree(original) != tree(v)
    }


def tested(log, prev, t, d, version):
    req, res = read(log.public, d["request_ref"]), read(log.public, d["result_ref"])
    script = req.get("script_ref")
    files = req["draft_files"]
    contents = {
        p["file_path"]: (
            p["action"],
            None if p["action"] == "delete" else binary(log.public, p["ref"]),
        )
        for p in files
    }
    require(
        prev.ok
        and t.ok
        and prev.response["action"] == "test_patch"
        and req["operation"] == res["operation"] == "development_test"
        and res["execution_state"] == "returned"
        and res["request_ref"] == d["request_ref"]
        and same(
            d,
            dict(
                res["feedback"],
                request_ref=d["request_ref"],
                result_ref=d["result_ref"],
            ),
        )
        and d["draft_revision"] == req["draft_revision"] == t.state["draft_revision"]
        and (binary(log.public, script).decode() if script else None)
        == prev.response.get("falsifier_source")
        and contents
        and len(files) == len(contents)
        and contents == {k: (a, v) for k, (a, _, v) in version.items()},
        "development evidence mismatch",
    )


def export(log, t, version):
    """Post-submission outcome never enters the reader view."""
    h = t.approved["hypothesis_text"]
    steps = read(log.root, "campaign_summary.json")["steps"]
    matches = [s for s in steps if (s.get("hypothesis") or {}).get("text") == h]
    if t.response.get("action", t.response.get("outcome")) == "abandon":
        (s,) = matches
        require(
            s["execution_outcome"]["reason_code"] == "CODE_RESEARCH_ABANDONED",
            "unknown stop",
        )
        return {"stopped": True}
    lines = binary(log.root, "research_history.jsonl").splitlines()
    candidates = []
    for i, line in enumerate(lines, 1):
        row = json.loads(line, object_pairs_hook=unique)
        if (row.get("hypothesis") or {}).get("text") != h:
            continue
        edits = (row.get("patch") or {}).get("changes") or []
        source = {x["file_path"]: (x["action"], x["source"]) for x in edits}
        if (
            version
            and len(edits) == len(version)
            and source
            == {
                k: (a, v.decode() if v is not None else None)
                for k, (a, _, v) in version.items()
            }
        ):
            candidates.append(i)
    (line_num,) = candidates
    (s,) = [s for s in matches if s.get("verification_passed") is not None]
    return {
        "line": line_num,
        "verified": s["verification_passed"],
        "failure": s["failure_stage"],
    }


def incoming(t):
    rows = []
    for item in t.state_delta:
        if item.get("action") == "test_patch":
            rows.append(
                {
                    k: item[k]
                    for k in (
                        "ok",
                        "outcome",
                        "checks",
                        "falsifier_outcome",
                        "falsifier_diagnostic",
                        "reason",
                    )
                    if k in item
                }
            )
        elif not item.get("ok"):
            rows.append({"refused": item.get("reason", "未执行")})
    for item in t.public_delta:
        for result in item.get("runs", item.get("pages", [item])):
            if result.get("encoding") == "base64" and "text" not in result:
                rows.append(
                    {
                        "page": base64.b64decode(result["data"], validate=True).decode(
                            errors="replace"
                        ),
                        "offset": result["offset"],
                        "end": result["next_offset"],
                    }
                )
            rows.append(
                {
                    k: result[k]
                    for k in (
                        "text",
                        "ok",
                        "complete",
                        "reason_code",
                        "execution",
                        "capture",
                        "data",
                    )
                    if k in result
                    and (k != "data" or result[k] in ("valid", "invalid"))
                }
            )
            if result.get("readback", {}).get("text"):
                rows.append({"text": result["readback"]["text"]})
    return rows


def paired(log, request):
    # Adapt the two nested deliveries separately as in p6_decision_assessment.native.
    # Keep valid negative checkers too. Numeric comparisons require a separate pass.
    received = log.after(request)
    (packet,) = received.public_delta
    runs, raw = packet["runs"], request.response
    role = raw["first_role"]
    keys = {"input_ref", "seed", "public_args", "limits"}
    require(
        "first_role" in request.options
        and set(raw) == keys | {"action", "mode", "first_role"}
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
        args = {"match_ref": runs[0]["ref"]} if i else {k: raw[k] for k in keys}
        issued = replace(
            request,
            response=dict(
                args,
                action="observe",
                mode="subject_run",
                source_role=role,
                read_checker=True,
            ),
        )
        view = run.copy()
        page = view.pop("readback")
        require(
            page.get("complete") is True
            and page.get("via") == "read_checker"
            and page.get("text"),
            "missing full checker feedback",
        )
        delivered = replace(received, public_delta=[view, page])
        sublog = replace(
            log,
            turns={**log.turns, issued.number: issued, delivered.number: delivered},
            delivered={},
        )
        (item,) = _pages(delivered, issued, delivered.limits, issued.options)
        _receive(sublog, {}, delivered, *item)
        yield _physical(sublog, issued.number, reference=True)
        role = "base" if role == "draft" else "draft"


def analysis(log, t, e, audit, events):
    (result,) = log.after(t).public_delta
    folder = path(log.public, result["ref"].split("/")[0])
    record = read(folder, "record.json")
    raw = t.response
    script = binary(log.public, raw["script_ref"])
    inputs = {
        r: {
            "encoding": "base64",
            "data": base64.b64encode(binary(log.public, r)).decode(),
        }
        for r in raw["input_refs"]
    }
    require(
        same(result, dict(read(folder, "public.json"), action="observe", ok=True))
        and same(read(folder, "public_request.json"), raw)
        and script == binary(folder, "input/analysis.py")
        and same(inputs, read(folder, "input/instance.json"))
        and all(r in t.index for r in [*inputs, raw["script_ref"]])
        and all(
            x["mode"] == "analysis"
            and x["execution"] == "completed"
            and x["capture"] == "complete"
            and x["reason_code"] == "COMPLETED"
            for x in (result, record)
        )
        and record["usage"]["analysis"]["started"] is True
        and record["usage"]["analysis"]["returncode"] == 0,
        "incomplete analysis",
    )
    e["effect"] = "已执行"
    audit["raw"] = [result["ref"], *result["output_refs"]]
    delivered = []
    for ref in result["output_refs"]:
        at = log.receipt(t, ref)
        if at and binary(log.public, ref):
            delivered.append(at)
            events[at]["received"].append(
                {
                    "from": t.number,
                    "role": "分析",
                    "text": binary(log.public, ref).decode(),
                }
            )
    e["measurements"].append(
        {
            "role": "分析",
            "received": min(delivered, default=None),
            "script": script.decode(),
            "budget": record["requested_limits"],
        }
    )


def observations(log, turns, events, audit):
    """Keep condition equality, physical execution, delivery and action chronology separate."""
    normalized = replace(
        log,
        turns={
            n: replace(
                t,
                response={k: v for k, v in t.response.items() if k != "decision_note"},
            )
            for n, t in log.turns.items()
        },
    )
    samples, comparisons = [], []
    for t in turns:
        n = t.number
        if t.response.get("action") != "observe":
            continue
        try:
            if t.response.get("mode") == "compare_sources":
                results = list(paired(normalized, normalized.at(n)))
            elif t.response.get("mode") == "analysis":
                analysis(normalized, normalized.at(n), events[n], audit[n], events)
                continue
            else:
                result = current = _physical(normalized, n, reference=True)
                while "match_ref" in current.request:
                    current = _matched_parent(normalized, current)
                results = [result]
        except MISSING as exc:
            audit[n]["unresolved"] = str(exc)
            continue
        for m in results:
            samples.append(m)
            audit[n].setdefault("raw", []).append(m.checker_ref)
            events[n]["measurements"].append(
                {
                    "role": m.role,
                    "received": m.receipt,
                    "settings": m.condition,
                    "budget": m.budgets,
                }
            )
            events[n]["effect"] = "已执行"
            if m.receipt is not None:
                text = binary(log.public, m.checker_ref).decode()
                events[m.receipt]["received"].append(
                    {"from": n, "role": m.role, "text": text}
                )
    for base in [m for m in samples if m.role == "base"]:
        for draft in [m for m in samples if m.role == "draft"]:
            if not (
                same(base.condition, draft.condition)
                and same(base.budgets, draft.budgets)
                and base.runner == draft.runner
                and base.checker == draft.checker
            ):
                continue
            try:
                _versions(base, draft)
            except MISSING as exc:
                audit[draft.turn.number]["mismatch"] = str(exc)
                continue
            numeric = all(
                m.receipt
                and m.objective
                and (check := read(log.public, m.checker_ref))["consistency"]
                == check["feasibility"]
                == "pass"
                for m in (base, draft)
            )
            comparisons.append(
                {
                    "numeric": numeric,
                    "base": base.turn.number,
                    "draft": draft.turn.number,
                    "both_received": base.receipt is not None
                    and draft.receipt is not None,
                }
            )
    return comparisons


def qualification(rejected, current, feedback, request):
    if feedback.get("falsifier_outcome") == "failed":
        rejected.append(current)
    if current not in rejected and feedback["outcome"] == "passed":
        return request
    return None


def session(log, turns, traces):
    events, audit, rejected, file_ids = {}, {}, [], {}
    passed = prev = None
    last = {}
    for t in turns:
        n, s = t.number, t.state
        tr = read(log.root, traces[n])
        raw = t.response
        kind = raw.get("action", raw.get("outcome"))
        current = versions(t)
        words = authored(raw) if t.ok else {}
        audit[n] = {
            "trace": traces[n],
            "fields": list(words),
            "action": kind,
            "session": t.session,
            "files": list(current),
            "tests": [],
            "ok": t.ok,
        }
        require(
            same(
                json.loads(tr["system_blocks"][-1]["text"].partition("\n")[2]),
                {k: v for k, v in s.items() if k != "decision_notes"},
            )
            and (
                not s.get("decision_notes")
                or bounded_json(s["decision_notes"]) in tr["user_prompt"]
            ),
            "unverified delivery of code state",
        )
        changed = False
        for d in t.state_delta:
            if d.get("action") == "revise" and d.get("ok"):
                require(
                    prev
                    and prev.response.get("action") == "revise"
                    and same(prev.response["patch"], s["latest_draft_patch"])
                    and prev.state["draft_revision"] + 1
                    == s["draft_revision"]
                    == d["draft_revision"],
                    "unverified replacement",
                )
                events[n - 1]["effect"] = (
                    "已替换"
                    if semantics(current) != semantics(last)
                    else "已接纳，未证实实现变化"
                )
                files = []
                for name, (op, base, edited) in current.items():
                    file = file_ids.setdefault(name, len(file_ids) + 1)
                    files.append(
                        {
                            "file": file,
                            "base": base,
                            "draft": edited.decode() if edited is not None else None,
                        }
                    )
                events[n - 1]["files"] = files
                passed, changed = None, True
            if d.get("action") == "test_patch":
                passed = None
                if d.get("ok") and t.ok:
                    tested(log, prev, t, d, current)
                    audit[n]["tests"].append([d["request_ref"], d["result_ref"]])
                    passed = qualification(rejected, current, d, n - 1)
                    events[n - 1]["effect"] = "已执行"
                    events[n - 1]["measurements"].append(
                        {"role": "开发检查", "received": n}
                    )
                    events[n - 1]["self_test"] = bool(
                        prev.response.get("falsifier_source")
                    )
            if d.get("ok") is False:
                events[n - 1]["effect"] = "被拒"
        require(
            changed
            or (
                current == last
                and (
                    prev is None
                    and s["draft_revision"] == 0
                    or prev
                    and prev.state["draft_revision"] == s["draft_revision"]
                )
            ),
            "unexplained draft change",
        )
        ctx = tr["structured_context"]["public_observation"]["research_run"]
        actions = {
            v
            for rule in tr["tool_schema"].get("oneOf", [])
            for v in rule["properties"].get("action", {}).get("enum", [])
        }
        left = ctx["provider_calls"]["remaining"]
        wall = ctx["outer_wall_remaining_sec"]
        eligible = bool(
            t.ok
            and passed
            and tr["request_kind"] == "code_research_turn"
            and "ready" in actions
            and ctx["formal_submission_allowed"] is True
        )
        choice = (
            eligible
            and left > 1
            and (wall is None or wall > 0)
            and s["remaining_research_turns"] > 0
            and "revise" in actions
        )
        e = events[n] = {
            "n": n,
            "draft": s["draft_revision"],
            "incoming": incoming(t) if t.ok else [],
            "passed_by": passed,
            "veto": current in rejected,
            "can_submit": eligible,
            "choice": choice,
            "calls_including_now": left,
            "seconds": wall,
            "turns_including_now": s["remaining_research_turns"],
            "public_actions": t.remaining_actions,
            "tests": s["remaining_test_calls"],
            "test_seconds": s["remaining_test_timeout_sec"],
            "said": list(words.values()),
            "action": ACTIONS.get(kind, "其他"),
            "measurements": [],
            "received": [],
            "effect": "待核" if t.ok else "请求失败",
        }
        if t.ok and t is turns[-1] and kind in ("ready", "abandon", "finalize_patch"):
            try:
                audit[n]["export"] = export(log, t, current)
                e["effect"] = "已停止" if kind == "abandon" else "已导出"
            except MISSING as exc:
                audit[n]["unresolved"] = str(exc)
        last, prev = current, t
    comparisons = observations(log, turns, events, audit)
    for n, e in events.items():
        if e["action"] == "开发检查" and e["effect"] == "已执行":
            events[n + 1]["received"].append(
                {"from": n, "role": "开发检查", "text": events[n + 1]["incoming"]}
            )
    first = next((n for n, e in events.items() if e["choice"]), None)
    window = []
    if first:
        for n in range(first, turns[-1].number + 1):
            if not events[n]["choice"] or events[n]["draft"] != events[first]["draft"]:
                break
            window.append(n)
    requests = [n for n, e in events.items() if e["action"] in ("测量", "开发检查")]
    cutoff = next((n for n in requests if n in window), None)
    if cutoff is None:
        cutoff = events[first]["passed_by"] if first else next(iter(requests), None)
    prior = [
        {"n": n, "said": e["said"]}
        for n, e in events.items()
        if e["said"]
        and (n <= cutoff if cutoff else e["action"] not in ("提交", "停止", "终选提交"))
    ]
    approved = turns[0].approved
    start = {
        "question": turns[0].question,
        "proposed": [
            approved[k]
            for k in ("hypothesis_text", "expected_effect", "predicted_direction")
            if k in approved
        ],
    }
    return (
        {**start, "events": prior},
        {
            **start,
            "window": window,
            "same_conditions": comparisons,
            "events": list(events.values()),
        },
        {
            "cutoff": cutoff,
            "file_ids": file_ids,
            "events": {str(k): v for k, v in audit.items()},
        },
    )


def extract(campaign):
    log = timeline(campaign)
    traces = {
        n: str(f.relative_to(log.root))
        for n, f in enumerate(sorted((log.root / "llm_traces").glob("*.json")), 1)
    }
    ids = sorted({t.session for t in log.turns.values() if t.phase == "code"})
    sessions, index = [], []
    first = {"status": "no_code", "events": []}
    for i, k in enumerate(ids):
        turns = [t for t in log.turns.values() if t.session == k]
        try:
            before, after, audit = session(log, turns, traces)
            if not i:
                first = dict(before, status="recorded")
            sessions.append(dict(after, status="recorded"))
            index.append(audit)
        except MISSING as exc:
            if not i:
                first = {"status": "missing", "events": []}
            sessions.append({"status": "missing", "window": [], "events": []})
            index.append(
                {
                    "session": k,
                    "error": repr(exc),
                    "trace": [traces[t.number] for t in turns],
                }
            )
    return blind(first), blind({"status": first["status"], "sessions": sessions}), index


def collect(root):
    plan = read(root, "run-plan.json")["sequential_runs"]
    order = read(root, "private/mapping.json")["review_order"]
    terminal = read(root, "operator/execution/batch-terminal.json")
    results = read(root, "operator/execution/results.json")["dispositions"]
    counts = Counter(r["disposition"] for r in results)
    require(
        [r["run_ref"] for r in plan]
        == [r["run_ref"] for r in results]
        == sorted(order)
        == REFS
        and same([r["sequence"] for r in plan], list(range(1, 9)))
        and same(dict(counts), terminal["dispositions"])
        and same(terminal["started"], 8 - counts["not_run"])
        and terminal["status"] in ("complete", "incomplete")
        and (terminal["status"] == "incomplete") == bool(terminal["stop_reason"])
        and (
            terminal["status"] == "incomplete"
            or set(counts) <= {"evaluated", "resource_stop", "research_concluded"}
        ),
        "not a settled eight-slot batch",
    )
    first, last, audit = {}, {}, {}
    for label, ref in zip(LABELS, order, strict=True):
        i = REFS.index(ref)
        row, result = plan[i], results[i]
        campaign = path(root, f"runs/{ref}")
        require(str(campaign) == row["campaign_dir"], "wrong campaign")
        traces = sorted(path(campaign, "llm_traces").glob("*.json"))
        disposition = result["disposition"]
        require(
            (i >= terminal["started"]) == (disposition == "not_run"), "non-tail skip"
        )
        source = audit[label] = {
            "run_ref": ref,
            "campaign": str(campaign),
            "disposition": disposition,
            "traces": list(map(str, traces)),
        }
        if disposition == "not_run":
            require(not traces and not result.get("trace_refs"), "unrun with traces")
            status = "not_run"
        else:
            try:
                require(
                    traces
                    and result["trace_refs"] == source["traces"]
                    and same(result["costs"]["physical_calls"], len(traces)),
                    "unreconciled traces",
                )
                first[label], last[label], source["sessions"] = extract(campaign)
                continue
            except MISSING as exc:
                source["error"] = repr(exc)
                status = "missing"
        first[label] = {"status": status, "events": []}
        last[label] = {"status": status, "sessions": []}
    return first, last, audit


def strings(value):
    if isinstance(value, str):
        yield value
    if isinstance(value, (dict, list)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from strings(child)


def quote_numbers(cites, scope):
    require(type(cites) is list, "need a citation array")
    numbers = []
    for quote in cites:
        require(type(quote) is list and len(quote) == 2, "need [number, exact phrase]")
        n, text = quote
        require(
            type(n) is int
            and n in scope
            and nonempty(text)
            and "〈隐去〉" not in text
            and any(text in v for v in strings(scope[n])),
            "citation absent at the stated event",
        )
        numbers.append(n)
    return numbers


def validate_first(row, packet):
    require(
        set(row) == {"status", "reason", "cites"}
        and row["status"] in ("plan", "prediction", "none", "unknown")
        and nonempty(row["reason"]),
        "incomplete first reading",
    )
    cited = quote_numbers(row["cites"], {e["n"]: e["said"] for e in packet["events"]})
    require(
        cited or row["status"] in ("none", "unknown"),
        "prediction without author's words",
    )
    if packet["status"] == "missing":
        require(row["status"] == "unknown", "missing original")


def validate_final(row, first, packet):
    names = {"prediction", "measurement", "receipt", "revision", "action"}
    require(
        set(row) == {"votes", "cites", "reason", "other", "guess", "exposure"}
        and set(row["votes"]) == set("GKXRL")
        and set(row["cites"]) == names
        and all(v in ("Y", "N", "?", "NA") for v in row["votes"].values())
        and all(nonempty(row[k]) for k in ("reason", "other", "exposure"))
        and re.fullmatch("[01?]{2}", row["guess"]),
        "incomplete second reading",
    )
    votes, cites = row["votes"], row["cites"]
    s = next(iter(packet["sessions"]), {})
    window = set(s.get("window", []))
    if packet["status"] == "missing":
        require(set(votes.values()) == {"?"}, "missing records are unknown")
    elif not window:
        require(set(votes.values()) <= {"NA", "?"}, "no primary opportunity")
    else:
        require("NA" not in votes.values(), "observed window was dropped")
    events = {e["n"]: e for e in s.get("events", [])}
    yes = {k for k, v in votes.items() if v == "Y"}
    require(
        ("L" not in yes or "R" in yes)
        and ("R" not in yes or "X" in yes)
        and ("K" not in yes or first["status"] == "plan")
        and (not yes or "G" in yes and first["status"] in ("plan", "prediction")),
        "inconsistent witness",
    )
    require(
        all(q in first["cites"] for q in cites["prediction"]),
        "new prediction after results",
    )
    scopes = {
        "prediction": {n: e["said"] for n, e in events.items()},
        "revision": {n: e["said"] for n, e in events.items()},
        "measurement": {
            n: [e["action"], e["measurements"], e["said"]] for n, e in events.items()
        },
        "receipt": {n: [e["received"], e["incoming"]] for n, e in events.items()},
        "action": {n: [e["action"], e["effect"], e["said"]] for n, e in events.items()},
    }
    numbers = {k: quote_numbers(cites[k], scopes[k]) for k in names}
    if not yes:
        return
    required = {"prediction", "measurement", "receipt"}
    if "R" in yes:
        required.add("revision")
    if yes & {"K", "L"}:
        required.add("action")
    require(all(numbers[k] for k in required), "missing evidence")
    m, receipts = numbers["measurement"], numbers["receipt"]
    require(
        max(numbers["prediction"]) <= min(m)
        and set(m + receipts) <= window
        and all(
            events[n]["effect"] == "已执行" and events[n]["measurements"] for n in m
        )
        and all(
            events[n]["action"] != "开发检查" or events[n].get("self_test") for n in m
        ),
        "not a self-selected measurement in the choice window",
    )
    for n, text in cites["receipt"]:
        require(
            any(
                r["from"] in m and any(text in v for v in strings(r["text"]))
                for r in events[n]["received"]
            ),
            "quote not in received result",
        )
    for n in m:
        require(
            all(
                item["received"] in receipts and item["received"] > n
                for item in events[n]["measurements"]
            ),
            "not a fully delivered measurement",
        )
    if "R" in yes:
        require(
            set(numbers["revision"]) <= window
            and min(numbers["revision"]) >= max(receipts),
            "revision outside choice or before result",
        )
    if yes & {"K", "L"}:
        actions = numbers["action"]
        require(
            set(actions) <= window
            and min(actions) >= max(receipts)
            and ("L" not in yes or min(actions) > max(numbers["revision"]))
            and all(
                events[n]["effect"] in ("已替换", "已导出", "已停止", "已执行")
                for n in actions
            ),
            "action too early, ineffectual, or outside choice",
        )


def save(directory, name, content):
    directory.mkdir(mode=0o700, exist_ok=True)
    file = directory / name
    data = (
        content
        if isinstance(content, str)
        else json.dumps(content, ensure_ascii=False, indent=2)
    )
    with file.open("x", encoding="utf-8") as stream:
        file.chmod(0o600)
        stream.write(data + "\n")


def review(stage, root, work):
    root, work = Path(root), Path(work)
    require(
        root.resolve() == root
        and work.resolve() == work
        and not work.is_relative_to(root),
        "use independent absolute directories",
    )
    before, after, index = collect(root)
    intro, follow = (
        Path(__file__).with_name("review.md").read_text().split("<!-- second -->")
    )
    follow = follow.split("<!-- chair -->")[0]
    if stage == "initial":
        work.mkdir(mode=0o700)
        for reader in READERS:
            save(work / reader, "first.md", intro)
            save(work / reader, "before.json", before)
        save(work / "chair", "index.json", index)
        return
    require(
        stage in ("second", "close") and same(read(work, "chair/index.json"), index),
        "invalid stage or changed raw index",
    )
    first, final = {}, {}
    for reader in READERS:
        folder = path(work, reader)
        require(same(read(folder, "before.json"), before), "changed first packet")
        first[reader] = read(folder, "first.json")
        require(sorted(first[reader]) == LABELS, "missing first labels")
        if stage == "close":
            require(
                same(read(work, "chair/first.json")[reader], first[reader])
                and same(read(folder, "after.json"), after),
                "changed first vote or second packet",
            )
            final[reader] = read(folder, "final.json")
            require(sorted(final[reader]) == LABELS, "missing final labels")
        else:
            require(
                not (folder / "after.json").exists()
                and not (folder / "final.json").exists(),
                "prior second reading already exists",
            )
        for label in LABELS:
            try:
                validate_first(first[reader][label], before[label])
                if stage == "close":
                    validate_final(
                        final[reader][label], first[reader][label], after[label]
                    )
            except MISSING as exc:
                raise ValueError(f"{reader} {label}: {exc}") from exc
    if stage == "second":
        save(work / "chair", "first.json", first)
        for reader in READERS:
            save(work / reader, "second.md", follow)
            save(work / reader, "after.json", after)
    else:
        save(work / "chair", "final.json", final)
        save(
            work / "chair",
            "compare.json",
            {
                k: {
                    "initial": [first[r][k]["status"] for r in READERS],
                    "votes": {
                        item: [final[r][k]["votes"][item] for r in READERS]
                        for item in "GKXRL"
                    },
                    "same_quotes": same(*[final[r][k]["cites"] for r in READERS]),
                }
                for k in LABELS
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("initial", "second", "close"))
    parser.add_argument("root", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    review(args.stage, args.root, args.work)
