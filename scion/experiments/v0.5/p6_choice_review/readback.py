"""Offline coverage study. No model, solver, script execution or mutation of agent state."""

import ast
import base64
import json
import os
import re
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from packets import study
from scion.observation.materials import ResearchMaterials
from tools.p6_material_reuse import require

REFERENCE = re.compile(
    r"(?:materials|continuity/files|observation-\d{6})/[a-zA-Z0-9./_-]+"
)
CAP = 4096


def explicit_page(store, previous, event, index, kind):
    """Assume an explicit opt-in for this single preceding action. Do not infer future choices."""
    if (
        not previous
        or not event
        or previous["session"] != event["session"]
        or int(previous["id"][1:]) + 1 != int(event["id"][1:])
    ):
        return None
    action = previous["response"] or {}
    arrivals = [
        a for a in event["arrived"] if a["ok"] and a["action"] == action.get("action")
    ]
    if len(arrivals) != 1 or not previous["success"]:
        return None
    result = arrivals[0]
    if (
        kind == "script"
        and action["action"] == "write_research"
        and action["kind"] == "script"
    ):
        ref = result["ref"]
        if result.get("kind") != "script" or not re.fullmatch(
            r"materials/[0-9]{6}\.script", ref
        ):
            return None
    elif (
        kind == "output"
        and action["action"] == "observe"
        and action["mode"] == "subject_run"
        and previous["session"].startswith("C")
        and result["mode"] == "subject_run"
        and (result["execution"], result["capture"], result["data"])
        == ("completed", "complete", "valid")
    ):
        condition = result["source_condition"]
        role = action["source_role"]
        if (
            role not in {"base", "draft"}
            or role != condition["role"]
            or role == "draft"
            and (
                not previous.get("revision")
                or event.get("revision") != previous["revision"]
                or condition.get("draft_revision") != previous["revision"]
            )
        ):
            return None
        if not re.fullmatch(r"observation-[0-9]{6}/public\.json", result["ref"]):
            return None
        ref = result["ref"].removesuffix("public.json") + "checker.result"
        if ref not in result["output_refs"]:
            return None
    else:
        return None
    entry = index.get(ref)
    if (
        not entry
        or entry["kind"] != kind
        or entry.get("availability") == "unavailable"
        or entry.get("phase")
        != ("code" if event["session"][0] == "C" else "hypothesis")
        or entry["source_condition"] != result["source_condition"]
        or entry.get("origin_scope")
    ):
        return None
    page = store.read(
        ref, visible=tuple(index), offset=0, length=min(CAP, store.max_read_bytes)
    )
    raw = base64.b64decode(page["data"], validate=True)
    require(
        page["total_bytes"] == entry["bytes"] and len(raw) == page["next_offset"],
        "page",
    )
    if kind == "script":
        require(
            raw == action["content"].encode()[: len(raw)]
            and len(action["content"].encode()) == page["total_bytes"],
            "different script",
        )
    encoded = json.dumps(
        {"action": "read_research", "ok": True, **page}, separators=(",", ":")
    )
    return {
        "ref": ref,
        "kind": kind,
        "complete": page["complete"],
        "request": event["id"],
        "successful_turn": event["success"],
        "bytes": len(raw),
        "encoded_bytes": len(encoded),
    }


def literal_refs(script):
    # Descriptive comparison only. Never select input files based on this scan.
    return {
        n.value
        for n in ast.walk(ast.parse(script))
        if isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and REFERENCE.fullmatch(n.value)
    }


def key_error(stderr):
    last = stderr.strip().splitlines()[-1] if stderr.strip() else ""
    hit = re.fullmatch(r"""KeyError: ['"]([^'"]+)['"]""", last)
    return hit[1] if hit and REFERENCE.fullmatch(hit[1]) else None


def read_complete(events, ref):
    """Union successful delivered ranges. Partial pages do not imply delivery of a prefix."""
    ranges = sorted(
        (r["offset"], r["next_offset"], r["total_bytes"])
        for e in events
        if e["success"]
        for r in e["arrived"]
        if r["action"] == "read_research" and r["ok"] and r["ref"] == ref
    )
    end = 0
    for start, stop, size in ranges:
        if start > end:
            return False
        end = max(end, stop)
        if end == size:
            return True
    return False


def usage(h, event, index, available, timeline, public):
    action = event["response"]
    folder = public / available["id"]
    request = h.read(folder / "public_request.json")
    require(request == action, "analysis action drift")
    ref = action["script_ref"]
    script = (folder / "input/analysis.py").read_text()
    require(ref in index and script == (public / ref).read_text(), "script binding")
    inputs = set(action["input_refs"])
    require(
        inputs == set(h.read(folder / "input/request.json")["instance"]) <= set(index),
        "input binding",
    )
    stderr = (folder / "analysis.stderr").read_text()
    key = key_error(stderr)
    error = available["execution"] == "error"
    i = int(event["id"][1:]) - 1
    events = timeline["events"]
    same = [e for e in events if e["session"] == event["session"]]
    before = [e for e in same if e["id"] <= event["id"]]
    after = [e for e in same if e["id"] > event["id"]]
    last = events[i - 1] if i else None
    immediate = bool(
        last
        and last["session"] == event["session"]
        and any(
            a.get("ref") == ref and a["action"] == "write_research" and a["ok"]
            for a in event["arrived"]
        )
    )
    if immediate:
        require(last["response"]["content"] == script, "write mismatch")
    return {
        "call": event["id"],
        "id": folder.name,
        "session": event["session"],
        "script": ref,
        "new_script": immediate,
        "script_read": read_complete(before, ref),
        "error": stderr.strip().splitlines()[-1].split(":")[0]
        if error and stderr.strip()
        else None,
        "omitted_visible_key": key
        if error and key in index and key not in inputs
        else None,
        "stderr_read": read_complete(after, folder.name + "/analysis.stderr")
        if error
        else None,
        "visible_literals_omitted": sorted(
            (literal_refs(script) & set(index)) - inputs
        ),
    }


def slot(h, row, disp, label):
    public = Path(row["campaign_dir"]) / "public_research"
    packets = h.PRIVATE / "review/packets/process" / label
    timeline = h.read(packets / "timeline.json")
    events = timeline["events"]
    budget = h.read(h.ROOT / "inputs/grouped.json")["budget"]
    require(public.is_dir(), "missing original public root")
    store = ResearchMaterials(
        public,
        **{
            k: budget[k]
            for k in (
                "max_storage_bytes",
                "max_read_bytes",
                "max_search_matches",
                "max_search_scan_bytes",
            )
        },
    )
    pages, analyses, checks, missing, spent = [], [], [], [], Counter()
    obs = iter(timeline["observations"])
    for i, (e, p) in enumerate(zip(events, disp["trace_refs"], strict=True)):
        trace = h.read(Path(p))
        require(trace["ok"] == e["success"], "success flag")
        ctx = trace["structured_context"]
        index = {k["ref"]: k for k in ctx["research_material_index"]}
        if i:
            for kind in ("script", "output"):
                page = explicit_page(store, events[i - 1], e, index, kind)
                if page:
                    pages.append(page)
        meter = trace.get("llm_usage")
        if meter is None:
            missing.append(e["id"])
        else:
            spent.update(
                {
                    k: meter[k]
                    for k in (
                        "input_tokens",
                        "output_tokens",
                        "cache_read_input_tokens",
                        "reasoning_output_tokens",
                    )
                }
            )
        r = e["response"] or {}
        if r.get("action") != "observe":
            continue
        a = next(obs)
        require(
            a["mode"] == r["mode"]
            and h.read(public / a["id"] / "public_request.json") == r,
            "execution order",
        )
        if r["mode"] == "analysis":
            record = usage(h, e, index, a, timeline, public)
            script = (public / r["script_ref"]).read_text()
            escaped = json.dumps(script, ensure_ascii=True)[1:-1]
            record["full_text_in_prompt"] = any(
                script in txt or escaped in txt
                for txt in [
                    trace["user_prompt"],
                    *(b["text"] for b in trace["system_blocks"]),
                ]
            )
            analyses.append(record)
        else:
            later = [l for l in events[i + 1 :] if l["session"] == e["session"]]
            ref = a["id"] + "/checker.result"
            checks.append(
                {
                    "call": e["id"],
                    "session": e["session"],
                    "id": a["id"],
                    "role": r["source_role"],
                    "own_checker_read": read_complete(later, ref),
                }
            )
    require(next(obs, None) is None, "unassigned observations")
    costs = disp["costs"]
    log = h.read(h.EXEC / (row["run_ref"][-2:] + ".json"))
    require(
        log["disposition"] == disp
        and log["evidence"]["trace_budget_matches"]
        and log["evidence"]["terminal_projection_matches"],
        "ledger",
    )
    require(
        0 < len(events) == costs["physical_calls"] <= 144
        and costs["outer_wall_seconds"] <= 3600
        and costs["formal_evaluated_rounds"] in (0, 1)
        and costs["public_storage_bytes"] <= 2**30,
        "resources",
    )
    for k, name in (
        ("input_tokens", "input_tokens"),
        ("output_tokens", "output_tokens"),
        ("cache_tokens", "cache_read_input_tokens"),
        ("reasoning_tokens", "reasoning_output_tokens"),
    ):
        require(costs[k] == (None if missing else spent[name]), "tokens")
    for key, field in (
        ("subject", "subjects"),
        ("checker", "checkers"),
        ("analysis", "analyses"),
    ):
        require(
            sum(
                a["resources"].get(key, {}).get("started", False)
                for a in timeline["observations"]
            )
            == costs["started_" + field]
            <= 48,
            "executions",
        )
    capture = h.read(h.OP / "source-retention" / row["run_ref"] / "capture.json")
    require(
        not capture["missing"]
        and all(
            h.files(Path(x["original_ref"])) == h.files(Path(x["retained_ref"])) != {}
            for x in capture["copied"]
        ),
        "source capture",
    )
    return {
        "analyses": analyses,
        "checks": checks,
        "simulated_pages": pages,
        "costs": costs,
        "known_tokens": spent,
        "missing_usage": missing,
        "exit_status": log["exit_status"],
    }


def summary(items):
    rows = [a for item in items.values() for a in item["analyses"]]
    views = [a for item in items.values() for a in item["simulated_pages"]]
    checks = [
        a for item in items.values() for a in item["checks"] if a["role"] != "current"
    ]
    return {
        "analysis": len(rows),
        "errors": Counter(a["error"] for a in rows if a["error"]),
        "read_stderr": sum(bool(a["stderr_read"]) for a in rows),
        "omitted_visible_key": sum(bool(a["omitted_visible_key"]) for a in rows),
        "literal_by_result": Counter(
            f"error={bool(a['error'])}, flagged={bool(a['visible_literals_omitted'])}"
            for a in rows
        ),
        "read_by_result": Counter(
            f"error={bool(a['error'])}, read={a['script_read']}" for a in rows
        ),
        "immediate": sum(a["new_script"] for a in rows),
        "immediate_key_errors": sum(
            a["new_script"] and bool(a["omitted_visible_key"]) for a in rows
        ),
        "text_present": sum(a["full_text_in_prompt"] for a in rows),
        "C_subjects": len(checks),
        "C_checker_reads": sum(a["own_checker_read"] for a in checks),
        "simulations": {
            k: {
                "pages": len(group),
                "full": sum(a["complete"] for a in group),
                "full_on_success": sum(
                    a["complete"] and a["successful_turn"] for a in group
                ),
                "encoded_bytes": sum(a["encoded_bytes"] for a in group),
            }
            for k in ("script", "output")
            for group in [[a for a in views if a["kind"] == k]]
        },
    }


def main():
    os.umask(0o077)
    with study() as h:
        import launch_choice
        import outcomes

        with patch.object(outcomes.dispatch, "designs", launch_choice.designs):
            caches = outcomes.frozen_files()
        launch_choice.verify_assignment(h, h.plan())
        exposures = h.read(h.PRIVATE / "postrun-exposure.json")
        require(
            not any(exposures["matches"].values()) and not exposures["unrecognized"],
            "exposure",
        )
        rows = h.plan()["sequential_runs"]
        results = h.read(h.EXEC / "results.json")["dispositions"]
        labels = {ref: k for k, ref in h.labels().items()}
        items = {
            r["run_ref"]: slot(h, r, d, labels[r["run_ref"]])
            for r, d in zip(rows, results, strict=True)
        }
        calls = sum(i["costs"]["physical_calls"] for i in items.values())
        require(
            h.read(h.EXEC / "batch-terminal.json")[
                "admitted_dispatch_accounting_upper_bound"
            ]
            == calls
            <= 576,
            "batch calls",
        )
        report = {
            "summary": summary(items),
            "verified_caches": len(caches),
            "by_slot": items,
        }
        dest = h.PRIVATE / "review/readback.json"
        if dest.exists():
            require(h.read(dest) == report, "output drift")
        else:
            h.save(dest, report)
        print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
