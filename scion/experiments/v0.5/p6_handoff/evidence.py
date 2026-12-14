"""Produce two reviewer views from the terminal records. No provider or solver calls."""

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import handoff_plan as h
import preview
from measurements import measure, pairs, read_range
from scion.observation.material_prompt import render_public_data
from scion.proposal.context_snapshot import validate_public_research_projection
from tools.p6_material_reuse import encode, file_bytes, require

REVIEW = h.PRIVATE / "review"
MASK = re.compile(
    r"(?:continuity/files/set-\d+/(?:\d+\.bin)?|materials/\d+\.\w+|handoff-\d+/\d+\.bin)"
)
DECISIONS = {
    "finalize_hypothesis",
    "ready",
    "conclude_research",
    "abstain",
    "abandon",
    "finalize_patch",
}


def mask(value):
    refs = {}

    def replace(match):
        return refs.setdefault(match[0], f"document-{len(refs) + 1}")

    return json.loads(MASK.sub(replace, json.dumps(value, ensure_ascii=False, allow_nan=False)))


def system_value(trace, title):
    (block,) = [s["text"] for s in trace["system_blocks"] if s["text"].startswith(title)]
    return json.loads(block.removeprefix(title))


def validate(trace, question):
    ctx = trace["structured_context"]
    pub = ctx["public_observation"]
    phase = pub["phase"]
    state = ctx[phase + "_research"]
    title = phase.title()
    prompt = trace["user_prompt"]
    require(
        trace["model"] == h.base.MODEL
        and trace["request_kind"]
        in (
            {phase + "_research_turn", "code_research_finalize"}
            if phase == "code"
            else {"hypothesis_research_turn"}
        ),
        "unexpected request",
    )
    require(system_value(trace, f"## Bounded {title} Research State\n") == state, "research prompt")
    run = pub["research_run"]
    require(
        run["formal_stage_limit"] == 1 and run["current_question"] == question, "research scope"
    )
    if phase == "hypothesis":
        require(
            system_value(trace, preview.focus.CANONICAL)["research_question"]
            == ctx["research_question"]
            == {"current_question": question},
            "H task",
        )
        rows = preview.focus.verify_prompt(prompt, ctx, group_source_rows=True)
    else:
        canonical = system_value(trace, "## Direct V3 Canonical Code Context\n")
        require(
            canonical == {k: ctx[k] for k in ("approved_hypothesis", "editable_source_context")},
            "C binding",
        )
        extra = {
            k: ctx[k] for k in ("public_observation", "research_material_index", "research_handoff")
        }
        validate_public_research_projection(extra, phase="code")
        require(prompt.endswith(render_public_data(extra, group_source_rows=True)), "C projection")
        rows = ctx["research_material_index"]
        require(
            not any(r.get("origin_scope", "").startswith("import-") for r in rows),
            "C historical access",
        )
    entries = {r["ref"]: r for r in rows}
    require(len(entries) == len(rows), "duplicate ref")
    return pub, state, entries


def excerpt(out, tag, body):
    if len(body) <= 1800:
        return {"text": body.decode(errors="replace")}
    path = out / f"{tag}.txt"
    with path.open("xb") as f:
        f.write(body)
    return {"external_text": path.name, "bytes": len(body)}


def feedback(public, entries, item, out, tag):
    if not item["ok"]:
        return item
    action = item["action"]
    if action == "read_research":
        ref = item["ref"]
        raw = file_bytes(public, ref)
        entry = entries[ref]
        require(
            entry["bytes"] == len(raw) and entry.get("availability") != "unavailable", "bad read"
        )
        data = read_range(raw, item)
        return {k: v for k, v in item.items() if k != "data"} | {
            "entry": entry,
            "decoded": excerpt(out, tag, data),
        }
    if action == "observe":
        result = json.loads(file_bytes(public, item["ref"]))
        require(
            result == {k: v for k, v in item.items() if k not in ("ok", "action")},
            "projection mismatch",
        )
    return item


def changed(old, new):
    require(new[: len(old)] == old, "feedback prefix changed")
    return new[len(old) :]


def process(traces, public, question, out):
    events = []
    seq = 0
    history, tools, sources, materials = [], [], {}, {}
    for n, trace in enumerate(traces, 1):
        ctx = trace["structured_context"]
        pub, state, entries = validate(trace, question)
        phase = pub["phase"]
        tag = f"T{n:03}"
        fresh = state["turn_index"] == 0
        if fresh:
            seq += 1
            history, tools, sources, materials = [], [], {}, {}
        event = {
            "id": tag,
            "session": f"{phase[0].upper()}{seq}",
            "turn": state["turn_index"],
            "request": trace["request_kind"],
            "success": trace["ok"],
            "response": trace.get("response") if trace["ok"] else None,
            "arrived": [],
            "other_results": [],
        }
        if not trace["ok"]:
            event["error"] = trace.get("error_type", "unknown")
        if phase == "code":
            event["revision"] = state["draft_revision"]
            if fresh:
                event["approved_hypothesis"] = ctx["approved_hypothesis"]
                event["handoff"] = []
                for ref in ctx["research_handoff"]:
                    entry = entries[ref]
                    require(
                        file_bytes(public, ref) == file_bytes(public, entry["origin_ref"]),
                        "handoff bytes",
                    )
                    event["handoff"].append(entry)
            if state["draft_revision"] and (
                fresh or events[-1].get("revision") != state["draft_revision"]
            ):
                event["accepted_patch"] = state.get("latest_draft_patch")
            if state.get("frozen_ready_patch"):
                event["frozen_ready_patch"] = state["frozen_ready_patch"]
        else:
            for i, src in enumerate(state["visible_sources"]):
                ref = src["ref"]
                if ref in sources:
                    require(sources[ref] == src, "changed H source")
                    continue
                sources[ref] = src
                data = src["content"].encode()
                actual = file_bytes(public.parent / "champions/champion_v1", src["path"])
                require(data in (actual, actual + b"\n"), "H source bytes")
                event.setdefault("visible_sources", []).append(
                    {"ref": ref, "path": src["path"], **excerpt(out, f"{tag}-source-{i}", data)}
                )
        for i, r in enumerate(changed(history, pub["tool_results"])):
            event["arrived"].append(feedback(public, entries, r, out, f"{tag}-read-{i}"))
        event["other_results"] = [
            r
            for r in changed(tools, state["tool_results"])
            if r.get("result_available_in") != "public_observation"
        ]
        history, tools = pub["tool_results"], state["tool_results"]
        updates = [entry for ref, entry in entries.items() if materials.get(ref) != entry]
        if updates:
            name = f"{tag}-index.json"
            h.save(out / name, updates)
            event["index_updates"] = name
        materials = entries
        events.append(event)
    return events


def quality(events):
    selected = []
    for e in events:
        response = e["response"] or {}
        action = response.get("action", response.get("outcome"))
        part = {k: e[k] for k in ("id", "session", "turn", "success")}
        if action in DECISIONS:
            part["decision"] = response
        if action == "write_research" and response.get("kind") == "note":
            part["note"] = response.get("content")
        if "approved_hypothesis" in e:
            part["approved_hypothesis"] = e["approved_hypothesis"]
        if "accepted_patch" in e:
            part["revision"] = e["revision"]
            part["accepted_patch"] = e["accepted_patch"]
        for r in e["arrived"] + e["other_results"]:
            if r.get("action") in ("ready", "test_patch", "revise", "finalize_hypothesis"):
                part.setdefault("development", []).append(r)
        if len(part) > 4 or not e["success"]:
            selected.append(part)
    return mask(selected)


def order(row, case, disp, label, out, traces, summary, public):
    process_dir = out / "process" / label
    process_dir.mkdir(parents=True)
    events = process(traces, public, row["question"], process_dir)
    observations = []
    for folder in sorted(public.glob("observation-*")):
        data = measure(public, folder, case)
        data["observed_at"] = [
            e["id"]
            for e in events
            if any(
                r.get("ref") == folder.name + "/public.json"
                and r["action"] == "observe"
                and r["ok"]
                for r in e["arrived"]
            )
        ]
        for key in (
            "subject.result",
            "checker.result",
            "analysis.result",
            "analysis.stdout",
            "analysis.stderr",
        ):
            if (folder / key).exists() and (folder / key).stat().st_size:
                data.setdefault("evaluator_files", {})[key] = excerpt(
                    process_dir, f"{folder.name}-{key}", file_bytes(folder, key)
                )
        observations.append(data)
    executions = [
        {k: v for k, v in ev.items() if k not in ("evaluator_files", "input_ref")}
        for ev in observations
        if ev["mode"] == "subject_run"
    ]
    paired = pairs(executions)
    q = {
        "id": label,
        "question": row["question"],
        "instance": case["instance"],
        "started": disp["disposition"] != "not_run",
        "events": quality(events),
        "executions": executions,
        "matching_pairs": paired,
    }
    require(
        not any(
            s in encode(q)
            for s in ("continuity/files/set-", "/runs/slot-", str(h.ROOT), str(h.PRIOR))
        ),
        "leak",
    )
    h.save(out / "quality" / (label + ".json"), q)
    steps = [
        {
            k: step[k]
            for k in (
                "round",
                "decision",
                "decision_reason_codes",
                "contract_passed",
                "verification_passed",
                "hypothesis",
                "failure_stage",
                "changed_files",
                "execution_outcome",
            )
            if k in step
        }
        for step in summary.get("steps", [])
    ]
    detail = {
        "id": label,
        "role": row["role"],
        "question": row["question"],
        "terminal": disp["terminal_reason"],
        "disposition": disp["disposition"],
        "steps": steps,
        "events": events,
        "observations": observations,
        "matching_pairs": paired,
    }
    require(
        not any(s in encode(detail) for s in ("/runs/slot-", str(h.ROOT), str(h.PRIOR))),
        "path leak",
    )
    h.save(process_dir / "timeline.json", detail)
    return stats(detail)


def stats(detail):
    events = detail["events"]
    arrived = [r for e in events for r in e["arrived"] + e["other_results"]]
    reads = [r for r in arrived if r.get("ok") and r["action"] == "read_research"]
    history = [r for r in reads if r["entry"].get("origin_scope", "").startswith("import-")]
    failed = [r for r in arrived if r.get("ok") is False]
    return {
        "calls": len(events),
        "request_failures": Counter(e["error"] for e in events if not e["success"]),
        "turns": Counter(e["session"] for e in events),
        "actions": Counter(
            (e["response"] or {}).get("action", (e["response"] or {}).get("outcome"))
            for e in events
            if e["success"]
        ),
        "feedback_failures": Counter(
            r.get("reason_code") or r.get("reason") or r["action"] for r in failed
        ),
        "read_ranges": len(reads),
        "historical_ranges": len(history),
        "historical_files_with_bytes": len(
            {r["ref"] for r in history if r["next_offset"] > r["offset"]}
        ),
        "historical_bytes": sum(r["next_offset"] - r["offset"] for r in history),
        "observations": Counter((r["mode"] + " " + r["execution"]) for r in detail["observations"]),
        "pairs": detail["matching_pairs"],
        "disposition": detail["disposition"],
    }


def render(out):
    (out / "quality").mkdir(parents=True)
    require(
        (h.EXEC / "batch-terminal.json").is_file() and not (h.EXEC / "active-slot.json").exists(),
        "still active",
    )
    run = h.read(h.ROOT / "run-plan.json")
    require(run == h.plan() and h.read(REVIEW / "map.json") == h.labels(), "drift")
    dispositions = h.read(h.EXEC / "results.json")["dispositions"]
    audited = h.read(h.PRIVATE / "formal-audit.json")
    summary = {}
    cases = h.cases()
    for row, disp in zip(run["sequential_runs"], dispositions, strict=True):
        campaign = Path(row["campaign_dir"])
        public = campaign / "public_research"
        (label,) = [l for l, r in h.labels().items() if r == row["run_ref"] == disp["run_ref"]]
        refs = sorted((campaign / "llm_traces").glob("*.json"))
        require([str(p) for p in refs] == (disp.get("trace_refs") or []), "trace list")
        native = campaign / "campaign_summary.json"
        if refs:
            preview.inspect(row, actual=h.read(refs[0]))
        summary[label] = order(
            row,
            cases[row["pair"]],
            disp,
            label,
            out,
            (h.read(p) for p in refs),
            h.read(native) if native.is_file() else {},
            public,
        )
        # The second reading only. The four recorded campaigns each had one attempt.
        (attempt,) = audited[row["run_ref"]]["attempts"]
        public_fields = (
            "round",
            "h_export_call",
            "first_c_call",
            "approved_h_in_successful_c_request",
            "h_contract_passed",
            "step_contract_passed",
            "verification_passed",
            "changed_files",
            "c_decisions",
            "exported_revision",
            "history_patch_matches_screened_files",
            "drafts",
            "decision",
            "decision_reasons",
        )
        h.save(out / "process" / label / "formal.json", {k: attempt[k] for k in public_fields})
    h.save(out / "counts.json", summary)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] == ["export"], "export after terminal only")
    with TemporaryDirectory(dir=h.PRIVATE) as temp:
        root = Path(temp) / "packets"
        render(root)
        dest = REVIEW / "packets"
        if dest.exists():
            require(h.files(root) == h.files(dest), "packet drift")
        else:
            root.rename(dest)
