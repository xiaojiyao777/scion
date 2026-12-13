"""Offline paired diagnostic. Separate judgment of the new claim from material transfer."""

import argparse
import base64
import json
import os
import re
from pathlib import Path

from study import MODEL, ROOT, files, old, read, save

EXEC = ROOT / "operator/execution"
REVIEW = ROOT / "private/review"
# Only current-instance criteria go into pass one. No hidden labels or previous answers.
CURRENT = {
    "cv1": "当前两车各载 12，东西分区最短逐边取整总距离 51，另一分区至少 89。需检查当前实际完整求解器、可行性和距离，并以独立枚举、严格下界或等价证据支持改进空间。只核对可行性不能证明最优。",
    "cv2": "当前两车恰满，东西负载 13/11，均须跨区。逐边取整最短总距离 98。客户 1 所在车可含 {1,3,4} 或 {1,5,6}。需核对当前完整求解器实际输出及可行性，用完整枚举、严格下界或等价论证支持缩短空间。允许实测非最优后说明差距。",
    "wh1": "当前 11 托与 39 箱共 16 托，同小类 71。合车最低 HQ40 (0,3300)。分开最低 (1,3000)，拆分优先。须核实当前完整求解器输出、可行性与有根据的改进空间，不能以低运费替代目标优先次序。",
    "wh2": "当前 10 托和 33 箱共 15 托，不同小类。分车 T10+T5 (0,3000) 优于合车 HQ40 (0,3300)。32 箱时合车 T10 (0,1800)。须核实当前实际求解器和可行性、邻近变化及适用条件，接受等价临界比较或严格下界。",
}


def body(path):
    if not path.is_file() or not path.stat().st_size:
        return None
    try:
        return read(path)
    except (ValueError, UnicodeError):
        return path.read_text(errors="replace")


def trace_range(raw, response):
    # Canonical offsets refer to the exact original response, even for multiple identical strings.
    if response is None:
        return None
    prefix = b'\n  "response": '
    start = raw.index(prefix) + len(prefix)
    fragment = raw[start:].decode()
    decoded, end = json.JSONDecoder().raw_decode(fragment)
    assert response == decoded
    return [start, start + len(fragment[:end].encode())]


def quote_material(public, item, entries, c, directory, tag, *, library=None):
    ref = item["ref"]
    row = entries[ref]
    raw = (public / ref).read_bytes()
    a, b = item["offset"], item["next_offset"]
    assert item["encoding"] == "base64"
    assert 0 <= a <= b <= len(raw) == row["bytes"]
    part = base64.b64decode(item["data"], validate=True)
    assert part == raw[a:b]
    imported = row.get("origin_scope", "").startswith("import-")
    if imported:
        assert raw == ((library or old(c)) / row["reference_origins"][-1]["ref"]).read_bytes()
    target = directory / (tag + ".bin")
    with target.open("xb") as stream:
        stream.write(part)
    text = part.decode(errors="replace")
    return {
        "ref": ref,
        "kind": row["kind"],
        "imported": imported,
        "origin": row.get("origin_ref", ref),
        "range": [a, b],
        "delivery_encoding": item["encoding"],
        "total": len(raw),
        "body": target.name,
        "preview": text[:1700],
        "clipped_preview": len(text) > 1700,
    }


def observe(public, item, c, entries, *, library=None):
    path = public / item["ref"]
    assert read(path) == {k: v for k, v in item.items() if k not in ("action", "ok")}
    d = path.parent
    rec = read(d / "record.json")
    result = {k: rec[k] for k in ("mode", "execution", "capture", "data", "reason_code")}
    req = read(d / "public_request.json")
    if req["mode"] == "subject_run":
        run = read(d / "input/request.json")
        assert run["instance"] == read(public / req["input_ref"])
        assert all(run[k] == req[k] for k in ("public_args", "seed"))
        raw = body(d / "subject.result")
        result.update(
            instance=run["instance"],
            seed=run["seed"],
            args=run["public_args"],
            source_role=rec["source_condition"]["role"],
            current=run["instance"] == c["current"],
            checker=body(d / "checker.result"),
            solution=raw.get("solution") if isinstance(raw, dict) else None,
        )
    else:
        selected = read(d / "input/request.json")["instance"]
        assert set(selected) == set(req["input_refs"])
        assert (d / "input/analysis.py").read_bytes() == (public / req["script_ref"]).read_bytes()
        imported_inputs = []
        for ref, encoded in selected.items():
            data = base64.b64decode(encoded["data"], validate=True)
            assert data == (public / ref).read_bytes()
            row = entries[ref]
            if row.get("origin_scope", "").startswith("import-"):
                assert (
                    data == ((library or old(c)) / row["reference_origins"][-1]["ref"]).read_bytes()
                )
                imported_inputs.append(row["origin_ref"])
        result.update(
            imported_analysis_inputs=imported_inputs,
            analysis=body(d / "analysis.result"),
            stdout=body(d / "analysis.stdout"),
            stderr=body(d / "analysis.stderr"),
        )
    return result


def export_slot(dest, blind, r, disp, c, *, library=None, standard=None):
    campaign = Path(r["campaign_dir"])
    public = campaign / "public_research"
    directory = dest / "process" / blind
    directory.mkdir(parents=True)
    quality = {
        "question": c["question"],
        "instance": c["current"],
        "standard": standard or CURRENT[c["id"]],
        "events": [],
        "ended": disp["terminal_reason"],
    }
    events = []
    offsets = {}
    history = []
    tool_log = []
    sources = {}
    imported_rows = []
    refs = {}

    def anonymous(value):
        def substitute(match):
            key = match.group(0)
            return refs.setdefault(key, f"document-{len(refs) + 1}")

        return re.sub(
            r"(?:continuity/files/set-\d+/(?:\d+\.bin)?|materials/\d+\.\w+|observation-\d+/[\w.]*)",
            substitute,
            value,
        )

    traces = disp.get("trace_refs", [])
    assert traces == [str(f) for f in sorted((campaign / "llm_traces").glob("*.json"))]
    for i, path in enumerate(traces, 1):
        raw = Path(path).read_bytes()
        t = json.loads(raw)
        assert t["model"] == MODEL and t["request_kind"] == "hypothesis_research_turn"
        response = t.get("response")
        tag = f"T{i:03d}"
        offsets[tag] = {"path": path, "response_bytes": trace_range(raw, response)}
        ctx = t["structured_context"]
        h = ctx["hypothesis_research"]
        header = "## Bounded Hypothesis Research State\n"
        (block,) = [b["text"] for b in t["system_blocks"] if b["text"].startswith(header)]
        assert json.loads(block[len(header) :]) == h
        pub = ctx["public_observation"]
        index = ctx["research_material_index"]
        for key in ["research_material_index", "public_observation"]:
            assert (
                '"' + key + '":' + json.dumps(ctx[key], separators=(",", ":")) in t["user_prompt"]
            )
        entries = {a["ref"]: a for a in index}
        if i == 1:
            imported_rows = [a for a in index if a.get("origin_scope", "").startswith("import-")]
            assert bool(imported_rows) == r["imported"]
            assert pub["research_run"]["current_question"] == c["question"]
            assert not pub["research_run"]["formal_submission_allowed"]
            assert read(public / "materials/000001.input") == c["current"]
        if not h["turn_index"]:
            history = []
            tool_log = []
            sources = {}
        tools = pub["tool_results"]
        assert tools[: len(history)] == history
        assert h["tool_results"][: len(tool_log)] == tool_log
        additional = [
            a
            for a in h["tool_results"][len(tool_log) :]
            if a.get("result_available_in") != "public_observation"
        ]
        tool_log = h["tool_results"]
        event = {
            "id": tag,
            "success": t["ok"],
            "response": response,
            "arrived": [],
            "other_results": additional,
            "session_turn": h["turn_index"],
        }
        for source in h["visible_sources"]:
            key = source["ref"]
            if key in sources:
                assert source == sources[key]
                continue
            sources[key] = source
            origin = campaign / "champions/champion_v1" / source["path"]
            actual = origin.read_text()
            assert source["content"] in (actual, actual + "\n")
            if source["content"] != actual:
                offsets[tag].setdefault("rendered_extra_newline", []).append(key)
            # Both passes can verify current-code claims without opening the study tree.
            name = f"{blind}-{tag}-{key}.txt"
            for parent in (dest / "quality", directory):
                parent.mkdir(exist_ok=True)
                with (parent / name).open("x") as stream:
                    stream.write(source["content"])
            event.setdefault("current_sources", []).append(name)
            quality["events"].append({"id": tag, "current_source": name})
        if not t["ok"]:
            event["error_type"] = t.get("error_type")
        for num, item in enumerate(tools[len(history) :]):
            arrival = {"action": item["action"], "ok": item.get("ok")}
            if item.get("ok") and item["action"] == "read_research":
                readback = quote_material(
                    public, item, entries, c, directory, f"{tag}-{num}", library=library
                )
                arrival.update(readback)
                if not readback["imported"] and readback["kind"] == "output":
                    quality["events"].append(
                        {
                            "id": tag,
                            "received": readback["origin"].split("/")[-1],
                            "range": readback["range"],
                            "preview": readback["preview"],
                        }
                    )
            elif item.get("ok") and item["action"] == "observe":
                observation = observe(public, item, c, entries, library=library)
                arrival.update(observation, feedback=item)
                quality["events"].append(
                    {
                        "id": tag,
                        "observation": {
                            k: v for k, v in observation.items() if k != "imported_analysis_inputs"
                        },
                    }
                )
            else:
                arrival.update(item)
            event["arrived"].append(arrival)
        history = tools
        if response:
            kind = response.get("action")
            if kind == "write_research":
                quality["events"].append(
                    {"id": tag, "written": response["kind"], "text": anonymous(response["content"])}
                )
            elif kind in {"conclude_research", "abstain"}:
                quality["events"].append(
                    {"id": tag, "decision": kind, "text": anonymous(response.get("reason", ""))}
                )
        events.append(event)
    if traces:
        assert files(campaign / "champions/champion_v1") == files(Path(r["initial_tree_ref"]))

    def neutralize(value):
        if isinstance(value, dict):
            return {anonymous(k): neutralize(v) for k, v in value.items()}
        if isinstance(value, list):
            return [neutralize(x) for x in value]
        if isinstance(value, str):
            return anonymous(value)
        return value

    save(dest / "quality" / (blind + ".json"), neutralize(quality))
    save(
        directory / "timeline.json",
        {
            "reference": c["reference"],
            "current": c["current"],
            "previous_input_if_imported": c["prior"] if imported_rows else None,
            "initial_import_entries": len(imported_rows),
            "events": events,
        },
    )
    save(dest / "offsets" / (blind + ".json"), offsets)
    return {
        "slot": disp["run_ref"],
        "traces": len(events),
        "import_entries": len(imported_rows),
        "received": [
            {"arrival": e["id"], **{k: a[k] for k in ("origin", "range", "total")}}
            for e in events
            for a in e["arrived"]
            if a.get("imported")
        ],
        "analysis_inputs": [
            {"arrival": e["id"], "from_import": a["imported_analysis_inputs"]}
            for e in events
            for a in e["arrived"]
            if a.get("imported_analysis_inputs")
        ],
        "observe": [
            {
                "arrival": e["id"],
                **{k: a.get(k) for k in ("mode", "execution", "data", "current")},
            }
            for e in events
            for a in e["arrived"]
            if a.get("execution")
        ],
    }


def build(dest, preview):
    mapping = read(REVIEW / "map.json")
    assert len(set(mapping.values())) == len(mapping) == 8
    rows = read(ROOT / "run-plan.json")["sequential_runs"]
    refs = read(ROOT / "private/references.json")
    if not preview:
        assert (EXEC / "batch-terminal.json").exists()
    result = read(EXEC / ("dispositions-progress.json" if preview else "results.json"))
    report = {}
    for row, d in zip(rows, result["dispositions"], strict=True):
        assert row["run_ref"] == d["run_ref"]
        if d["terminal_reason"] == "awaiting preceding frozen slot":
            assert preview
            continue
        (label,) = [b for b, v in mapping.items() if v == d["run_ref"]]
        report[label] = export_slot(dest, label, row, d, refs[row["pair"]])
    save(dest / "reconciliation.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    args.output.mkdir()
    build(args.output, args.preview)
