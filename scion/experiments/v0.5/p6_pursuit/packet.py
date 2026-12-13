"""Two-pass P6 evidence packets. Validate the actual rendering, hide index format in both."""

import argparse
import json
import os
import re
from pathlib import Path

from pursuit import (
    EXEC,
    HERE,
    ORIGINS,
    PRIOR,
    PRIVATE,
    ROOT,
    base,
    files,
    original,
    read,
    save,
)
from replay_index import verify_prompt
from review import observe, quote_material, trace_range
from tools.p6_material_reuse import file_bytes, require

REV = PRIVATE / "review"
REF = re.compile(
    r"(?:continuity/files/set-\d+/(?:\d+\.bin)?|materials/\d+\.\w+|observation-\d+/[\w.]*)"
)


def anonymize(value, names):
    """Mask local and remapped addresses in the quality narrative, including script text."""
    if isinstance(value, dict):
        return {anonymize(k, names): anonymize(v, names) for k, v in value.items()}
    if isinstance(value, list):
        return [anonymize(v, names) for v in value]
    if isinstance(value, str):
        return REF.sub(lambda m: names.setdefault(m[0], f"document-{len(names) + 1}"), value)
    return value


def put(directory, name, data):
    require(Path(name).name == name and name not in {"", ".", ".."}, "unsafe file")
    with (directory / name).open("xb") as fp:
        fp.write(data)
    return name


def arrival(item, entries, directory, qdir, key, public, case, library, visible):
    """Entries in visible are for stage one. Return the full stage-two event."""
    tag = item["action"]
    if not item.get("ok"):
        visible.append({"failed": tag, "code": item.get("reason_code")})
        return item
    if tag == "read_research":
        part = quote_material(public, item, entries, case, directory, key, library=library)
        require(
            part["range"][1] == item["next_offset"]
            and part["total"] == item["total_bytes"]
            and item["complete"] == (part["range"][1] == part["total"]),
            "read range",
        )
        part["scope"] = entries[item["ref"]].get("origin_scope")
        if qdir and not part["imported"]:
            name = put(qdir, part["body"], file_bytes(directory, part["body"]))
            visible.append(
                {
                    "received": part["origin"],
                    "range": part["range"],
                    "total": part["total"],
                    "file": name,
                }
            )
        return {"action": tag, "ok": True, **part}
    if tag == "observe":
        evidence = observe(public, item, case, entries, library=library)
        # Results and streams are retained verbatim in files, not duplicated as previews.
        for field in ("analysis", "stdout", "stderr", "solution"):
            evidence.pop(field, None)
        outputs = {}
        for ref in item["output_refs"]:
            require(Path(ref).parent == Path(item["ref"]).parent, "wrong observation output")
            name = f"{key}-{Path(ref).name}"
            blob = file_bytes(public, ref)
            outputs[Path(ref).name] = put(directory, name, blob)
            if qdir:
                put(qdir, name, blob)
        evidence["files"] = outputs
        visible.append(
            {
                "feedback": item,
                "evaluator": {k: v for k, v in evidence.items() if k != "imported_analysis_inputs"},
            }
        )
        return {"action": tag, "ok": True, "feedback": item, "evaluator": evidence}
    return item


def export(dest, label, row, disp, case, previous=None):
    """Export one independent H sequence. The historical investigations are process only."""
    campaign = Path(row["campaign_dir"])
    public = campaign / "public_research"
    library = Path(row["previous_library"]) if row["imported"] else None
    historical = row["role"] == "prior"
    directory = dest / "process" / label
    directory.mkdir(parents=True)
    qdir = None if historical else dest / "quality"
    current = case["instance"]
    summary = {
        "question": case["question"],
        "instance": current,
        "ended": disp["terminal_reason"],
        "disposition": disp["disposition"],
    }
    timeline = dict(
        summary,
        previous=previous,
        role="prior" if historical else ("with" if library else "empty"),
        events=[],
    )
    visible, offsets = [], {}
    traces = disp.get("trace_refs") or []
    require(
        traces == [str(p) for p in sorted((campaign / "llm_traces").glob("*.json"))],
        "trace coverage",
    )
    session = 0
    imports = None
    for i, path in enumerate(traces, 1):
        raw = Path(path).read_bytes()
        trace = json.loads(raw)
        tag = f"T{i:03d}"
        require(
            trace["model"] == base.MODEL and trace["request_kind"] == "hypothesis_research_turn",
            "unknown model or dispatch",
        )
        response = trace.get("response")
        offsets[tag] = {"path": path, "response_bytes": trace_range(raw, response)}
        ctx = trace["structured_context"]
        index = verify_prompt(trace["user_prompt"], ctx, group_source_rows=row["role"] == "group")
        entries = {e["ref"]: e for e in index}
        old = [e for e in index if e.get("origin_scope", "").startswith("import-")]
        if imports is None:
            imports = old
            require(
                bool(old) == bool(library) and read(public / "materials/000001.input") == current,
                "initial condition",
            )
        require(imports == old, "changed import")
        capability = ctx["public_observation"]
        run = capability["research_run"]
        require(
            run["current_question"] == case["question"]
            and not run["formal_submission_allowed"]
            and run["formal_stage_limit"] == 0,
            "question or permission",
        )
        h = ctx["hypothesis_research"]
        header = "## Bounded Hypothesis Research State\n"
        (block,) = [b["text"] for b in trace["system_blocks"] if b["text"].startswith(header)]
        require(json.loads(block[len(header) :]) == h, "incorrect H projection")
        if h["turn_index"] == 0:
            history, tools, sources = [], [], {}
            session += 1
        require(
            session > 0
            and capability["tool_results"][: len(history)] == history
            and h["tool_results"][: len(tools)] == tools,
            "feedback rewritten",
        )
        this = []
        new_h = [
            a
            for a in h["tool_results"][len(tools) :]
            if a.get("result_available_in") != "public_observation"
        ]
        tools = h["tool_results"]
        event = {
            "id": tag,
            "session": session,
            "success": trace["ok"],
            "response": response,
            "other_results": new_h,
            "arrived": [],
        }
        if not trace["ok"]:
            event["error_type"] = trace.get("error_type")
        for source in h["visible_sources"]:
            ref = source["ref"]
            if ref in sources:
                require(sources[ref] == source, "source changed")
                continue
            sources[ref] = source
            actual = file_bytes(campaign / "champions/champion_v1", source["path"]).decode()
            require(source["content"] in (actual, actual + "\n"), "source mismatch")
            name = put(directory, f"{label}-{tag}-{ref}.txt", source["content"].encode())
            event.setdefault("current_sources", []).append(name)
            if qdir:
                put(qdir, name, source["content"].encode())
                this.append({"current_source": name})
        for j, item in enumerate(capability["tool_results"][len(history) :]):
            event["arrived"].append(
                arrival(
                    item,
                    entries,
                    directory,
                    qdir,
                    f"{label}-{tag}-{j}",
                    public,
                    {"current": current},
                    library,
                    this,
                )
            )
        history = capability["tool_results"]
        if isinstance(response, dict):
            action = response.get("action")
            if action == "write_research" and isinstance(response.get("content"), str):
                this.append({"written": response.get("kind"), "text": response["content"]})
            elif action in {"conclude_research", "abstain"}:
                this.append({"decision": action, "text": response.get("reason", "")})
        visible.extend(dict(v, id=tag, session=session, success=trace["ok"]) for v in this)
        timeline["events"].append(event)
    if traces:
        require(
            files(campaign / "champions/champion_v1") == files(Path(row["initial_tree_ref"])),
            "different workspace",
        )
    save(directory / "timeline.json", timeline)
    save(dest / "offsets" / f"{label}.json", offsets)
    mentions = []
    if qdir:
        save(
            qdir / f"{label}.json",
            dict(summary, standard=case["reference"], events=anonymize(visible, {})),
        )
        for path in sorted(qdir.glob(label + "*")):
            data = path.read_bytes()
            require(
                not any(x in data for x in (bytes(ROOT), bytes(PRIOR), b"/runs/slot-")),
                "allocation leakage",
            )
            if b"continuity/files/set-" in data:
                # Preserve natural mentions in current raw output. No imported body in quality.
                require(path.suffix != ".json", "unmasked address")
                mentions.append(path.name)
    return {
        "slot": row["run_ref"],
        "traces": len(traces),
        "sessions": session,
        "import_entries": len(imports or []),
        "natural_mentions": mentions,
    }


def build(dest, preview=False):
    require(__debug__, "legacy readers require assertions")
    labels = {v: k for k, v in read(REV / "map.json").items()}
    require(
        len(labels) == 6
        and len(set(labels.values())) == 6
        and all(re.fullmatch(r"\d{3}", s) for s in labels.values()),
        "blind IDs",
    )
    if not preview:
        require((EXEC / "batch-terminal.json").is_file(), "study still running")
    rows = read(ROOT / "run-plan.json")["sequential_runs"]
    dispositions = read(EXEC / ("dispositions-progress.json" if preview else "results.json"))[
        "dispositions"
    ]
    require({r["run_ref"] for r in rows} == set(labels), "unmatched plan")
    for phase in ("quality", "process"):
        (dest / phase).mkdir()
        put(dest / phase, "RULES.md", (HERE / (phase + ".md")).read_bytes())
    report = {}
    # File creation order must not reveal the order of treatments.
    pairs = zip(rows, dispositions, strict=True)
    for row, disp in sorted(pairs, key=lambda pair: labels[pair[0]["run_ref"]]):
        name = row["run_ref"]
        require(name == disp["run_ref"], "allocation order")
        if preview and disp["terminal_reason"] == "awaiting preceding frozen slot":
            continue
        label, key = labels[name], row["pair"]
        previous = None
        if row["imported"]:
            previous = "prior-" + key
            if previous not in report:
                require(
                    files(Path(row["previous_library"])) == files(original(key)), "library mismatch"
                )
                (old,) = [
                    r
                    for r in read(PRIOR / "run-plan.json")["sequential_runs"]
                    if r["run_ref"] == ORIGINS[key]
                ]
                old_disp = read(PRIOR / "operator/execution/results.json")["dispositions"]
                (d,) = [r for r in old_disp if r["run_ref"] == old["run_ref"]]
                c = read(PRIOR / "private" / f"{key}-case.json")
                report[previous] = export(dest, previous, old, d, dict(c, instance=c["prior"]))
        report[label] = export(dest, label, row, disp, read(PRIVATE / f"{key}-case.json"), previous)
    save(dest / "reconciliation.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    args.output.mkdir()
    build(args.output, args.preview)
