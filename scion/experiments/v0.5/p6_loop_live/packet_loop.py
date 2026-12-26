"""Read one closed eight-slot study. Print either anonymous reviewer view, never scores."""

import argparse
import base64
import json
import re
from collections import Counter
from pathlib import Path

from tools.p6_loop_evidence import binary, measure, path, read, require, same, timeline
from tools.p6_research_loop import MISSING, _origin, acted, compare

DOCUMENT = re.compile(r"continuity/files/set-\d+/\d+\.bin|handoff-\d+/\d+\.bin|materials/\d+\.\w+")
HIDDEN = re.compile(
    r"/(?:home|tmp)/[^\s\"']+|/runs/slot-\d+|slot-\d+|v05-p6-[\w-]+|gpt-[\w.-]+|arm-[ABCD]\.json"
    r"|checker_readback|read_research_set|code_evidence_guidance|early_code_abandon"
)
PRIVATE_FIELDS = {
    "api_key",
    "authorization",
    "environment",
    "model",
    "system_blocks",
    "tool_schema",
    "user_prompt",
    "structured_context",
    "provider",
    "trace_refs",
    "campaign_dir",
}


def gap(exc):
    # Do not serialize arbitrary paths, payloads or keys from failed validation.
    if type(exc) is ValueError and re.fullmatch("[a-zA-Z ]{1,70}", str(exc)):
        return str(exc)
    return type(exc).__name__


def pick(data, *keys):
    return {key: data[key] for key in keys if key in data}


def clean(value, aliases=None):
    """Replace material names consistently across the question, actions and received text."""
    if isinstance(value, dict):
        return {k: clean(v, aliases) for k, v in value.items() if k.lower() not in PRIVATE_FIELDS}
    if isinstance(value, list):
        return [clean(v, aliases) for v in value]
    if isinstance(value, str):
        value = HIDDEN.sub("[redacted]", value)
        if aliases is not None:
            value = DOCUMENT.sub(
                lambda m: aliases.setdefault(m[0], f"document-{len(aliases) + 1}"), value
            )
    return value


def feedback(turn, details):
    for result in turn.public_delta:
        if result["action"] == "read_research" and result["ok"]:
            for page in result.get("pages", [result]):
                raw = base64.b64decode(page["data"], validate=True)
                item = pick(page, "ref", "offset", "next_offset", "total_bytes")
                item.update(
                    action="read_research",
                    kind=turn.index[page["ref"]]["kind"],
                    text=raw.decode(errors="replace"),
                )
                if details and result.get("via"):
                    item["via"] = result["via"]
                yield item
        else:
            yield pick(
                result,
                "action",
                "ok",
                "ref",
                "reason_code",
                "reason",
                "kind",
                "mode",
                "execution",
                "capture",
                "data",
                "request_ref",
                "output_refs",
                "limit_violations",
            )
    for result in turn.state_delta:
        if result.get("result_available_in") != "public_observation":
            yield pick(
                result,
                "action",
                "ok",
                "ref",
                "error",
                "reason",
                "reason_code",
                "draft_revision",
                "counts",
                "falsifier_outcome",
                "passed",
                "outcome",
            )


def received(log, turn, imports, details):
    for (session, ref), n in log.delivered.items():
        if n != turn.number or session != turn.session:
            continue
        entry = turn.index[ref]
        item = {"ref": ref, "kind": entry["kind"]}
        # Reassemble only AFTER the original byte ranges were checked and covered in full.
        if entry["kind"] in ("note", "input") or ref.endswith("checker.result"):
            item["body"] = binary(log.public, ref).decode(errors="replace")
        if details:
            item.update(
                pick(entry, "origin_scope", "origin_ref", "source_condition", "dependencies")
            )
            try:
                if ref.startswith("continuity/") and entry["kind"] in ("note", "output"):
                    item["origin"] = _origin(log, turn, ref, imports)
                if ref.startswith("handoff-"):
                    require(
                        binary(log.public, ref) == binary(log.public, entry["origin_ref"]),
                        "handoff bytes differ",
                    )
                    item["handoff_bytes_match"] = True
            except MISSING as exc:
                item["missing_origin"] = gap(exc)
        yield item


def event(log, turn, imports, details):
    out = {"turn": turn.number, "session": turn.session, "phase": turn.phase, "ok": turn.ok}
    if not turn.ok:
        return out
    raw = turn.response
    if not isinstance(raw, dict) or not isinstance(raw.get("action", raw.get("outcome")), str):
        return dict(out, missing="unexpected response")
    if turn.approved and turn.state["turn_index"] == 0:
        out["approved_hypothesis"] = turn.approved
    if turn.phase == "code":
        out["active_revision"] = turn.state.get("draft_revision")
    out["feedback"] = list(feedback(turn, details))
    out["complete_before_response"] = list(received(log, turn, imports, details))
    if details:
        out["response"] = raw
        if turn.state["turn_index"] == 0:
            out["prior_visible"] = dict(
                Counter(
                    (
                        "imported"
                        if entry.get("origin_scope", "").startswith("import-")
                        else "prior_session"
                    )
                    for ref, entry in turn.index.items()
                    if ref.startswith("continuity/")
                    and entry.get("availability") == "available"
                    and entry["kind"] in ("note", "output")
                )
            )
            if turn.phase == "code":
                out["handoff"] = [
                    pick(entry, "ref", "origin_ref", "kind", "source_condition")
                    for ref, entry in turn.index.items()
                    if ref.startswith("handoff-")
                ]
        if raw.get("action", raw.get("outcome")) in (
            "finalize_hypothesis",
            "conclude_research",
            "abandon",
            "revise",
        ):
            try:
                out["confirmed_action"] = acted(log, turn)
            except MISSING as exc:
                out["unconfirmed_action"] = gap(exc)
    else:
        out["response"] = {k: v for k, v in raw.items() if k not in ("read_checker", "read_script")}
        if raw.get("action") == "read_research" and "pages" in raw:
            out["response"] = {"action": "read_research", "ranges": raw["pages"]}
    return out


def executions(log, case):
    """Keep every request even when no new turn, a rejection, or a failed capture follows."""
    rows, pairs, past = [], [], []
    for number, turn in log.turns.items():
        request = turn.response
        if not turn.ok or not isinstance(request, dict) or request.get("action") != "observe":
            continue
        if request.get("mode") != "subject_run":
            continue
        item = {"turn": number, "session": turn.session, "phase": turn.phase}
        item.update(pick(request, "input_ref", "seed", "public_args", "source_role", "limits"))
        rows.append(item)
        try:
            ref = request["input_ref"]
            require(turn.index[ref]["kind"] == "input", "not an indexed input")
            item["instance"] = read(log.public, ref)
            item["current"] = same(item["instance"], case["instance"])
            args = request["public_args"]
            item["main_settings"] = (
                type(request["seed"]) is int
                and request["seed"] == case["seed"]
                and all(type(v) in (int, float) for v in args.values())
                and args == case["public_args"]
            )
            m = measure(log, number)
            item.update(
                source=m.source,
                config=m.condition["source_config"],
                effective=m.budgets,
                checker=m.checker_ref,
                audit_only_objective=m.objective,
                first_complete_in_session=m.receipt,
            )
        except MISSING as exc:
            item["missing"] = gap(exc)
            continue
        if turn.phase == "code":
            for other in reversed(past):
                if other.turn.session != turn.session or other.role == m.role:
                    continue
                pair = {other.role: other.turn.number, m.role: number}
                try:
                    compare([other, m], [other.condition])
                    pair["same_conditions_and_changed_tree"] = True
                except MISSING as exc:
                    pair["unconfirmed_pair"] = gap(exc)
                pairs.append(pair)
            past.append(m)
    return rows, pairs


def attempts(campaign, count):
    """Expose the destination of an attempt without exporting private results or gate decisions."""
    summary = read(campaign, "campaign_summary.json")
    runtime = summary["proposal_runtime"]
    offset, result = 0, []
    for step, tel in zip(summary["steps"], runtime["attempts"], strict=True):
        require(step["round"] == tel["round_num"], "attempt mismatch")
        calls = tel["provider_calls"]["budget_admitted"]
        require(type(calls) is int and calls >= 0, "invalid call count")
        row = pick(step, "round", "contract_passed", "verification_passed", "changed_files")
        row.update(pick(tel, "hypotheses_exported", "patches_completed", "code_candidates_ready"))
        entered = bool(step.get("protocol_result"))
        outcome = step["execution_outcome"]
        row.update(
            entered_protocol=entered,
            outcome=outcome["outcome"],
            first_turn=offset + 1 if calls else None,
            last_turn=offset + calls if calls else None,
        )
        if not entered:
            row.update(pick(step, "failure_stage"))
            row.update(pick(outcome, "reason_code"))
        result.append(row)
        offset += calls
    require(offset == count == runtime["provider_calls"]["budget_admitted"], "missing calls")
    return result


def unverified_dispatches(campaign, disp):
    """If timeline verification fails, retain dispatch positions without guessing receipt."""
    traces = path(campaign, "llm_traces")
    files = {str(p): p for p in traces.glob("*.json")}
    for number, ref in enumerate(disp.get("trace_refs") or (), 1):
        item = {"turn": number, "unverified": True}
        try:
            trace = read(traces, files[ref].name)
            require(type(trace["ok"]) is bool, "unexpected dispatch")
            item["ok"] = trace["ok"]
        except MISSING:
            item["missing"] = "dispatch"
        yield item


def slot(root, row, disp, details):
    key = row["pair"]
    out = {"question": row["question"], "not_run": disp["disposition"] == "not_run", "events": []}
    if details:
        out.update(pick(disp, "disposition", "terminal_reason"))
    try:
        case = read(root, f"private/{key}-case.json")
        require(case["question"] == row["question"], "question mismatch")
        out.update({k: case[k] for k in ("instance", "seed", "public_args")})
        campaign = path(root, "runs/" + row["run_ref"])
        require(row["campaign_dir"] == str(campaign), "campaign path mismatch")
        refs = sorted(path(campaign, "llm_traces").glob("*.json"))
        if out["not_run"]:
            require(not refs and not disp.get("trace_refs"), "unrun slot contains traces")
            return out
        imports = {}
        if row["imported"]:
            library = path(root, f"previous/{key}/continuity")
            require(str(library) == row["previous_library"], "unexpected library")
            imports["import-000001"] = library
        try:
            require([str(p) for p in refs] == disp["trace_refs"], "trace inventory mismatch")
            log = timeline(campaign)
            require(
                all(t.question == row["question"] for t in log.turns.values()), "wrong question"
            )
        except MISSING:
            out["events"] = list(unverified_dispatches(campaign, disp))
            raise
        for turn in log.turns.values():
            try:
                out["events"].append(event(log, turn, imports, details))
            except MISSING as exc:
                out["events"].append({"turn": turn.number, "ok": turn.ok, "missing": gap(exc)})
        if details:
            out["executions"], out["pairs"] = executions(log, case)
            try:
                out["attempts"] = attempts(campaign, len(refs))
            except MISSING as exc:
                out["missing_attempts"] = gap(exc)
    except MISSING as exc:
        out["missing"] = gap(exc) if details else "incomplete evidence"
    return out


def extract(root, details=False):
    root = Path(root).absolute()
    execution = path(root, "operator/execution")
    terminal = read(execution, "batch-terminal.json")
    require(not path(execution, "active-slot.json").exists(), "active slot")
    rows = read(root, "run-plan.json")["sequential_runs"]
    dispositions = read(execution, "results.json")["dispositions"]
    labels = read(root, "private/review/map.json")
    refs = [f"slot-{n:02}" for n in range(1, 9)]
    require(
        [r["run_ref"] for r in rows] == [d["run_ref"] for d in dispositions] == refs
        and sorted(labels.values()) == refs
        and all(re.fullmatch(r"\d{3}", k) for k in labels)
        and Counter((r["pair"], r["arm"]) for r in rows)
        == Counter((p, a) for p in ("cv", "wh") for a in "ABCD"),
        "incomplete or duplicate allocation",
    )
    counts = Counter(d["disposition"] for d in dispositions)
    require(
        counts == terminal["dispositions"] and terminal["started"] == len(rows) - counts["not_run"],
        "terminal mismatch",
    )
    by_ref = {r["run_ref"]: (r, d) for r, d in zip(rows, dispositions, strict=True)}
    packets = {}
    for label in sorted(labels):
        row, disp = by_ref[labels[label]]
        aliases = {}
        first = clean(slot(root, row, disp, False), aliases)
        if details:
            second = clean(slot(root, row, disp, True))
            second["first_view_documents"] = {v: k for k, v in aliases.items()}
            packets[label] = second
        else:
            packets[label] = first
    return packets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(extract(args.root, args.details), ensure_ascii=False, indent=2, allow_nan=False)
    )
