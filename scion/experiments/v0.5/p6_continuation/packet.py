"""Offline continuation review. Export current-only evidence separately from provenance."""

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from continuation import EXEC, HERE, PRIVATE, ROOT, read, save
from origins import Catalog, raw, verify_originals

from postrun import measured  # isort: skip
from review import export_slot  # isort: skip

REV = PRIVATE / "review"
STANDARDS = {
    (
        "cv",
        "prior",
    ): "基准条件下三车 537，初始 VNS 可由 581 到 537。需核对实际刷新阶段，不能由最终路线、累计移动或仅从代码推断阶段贡献。",
    (
        "cv",
        "current",
    ): "基准条件下三车 537，初始 VNS 可停在 584，第 3 轮修复后 584，嵌入 VNS 后 537。需核对全局刷新及实际阶段，不能从一次组合推断必要性。",
    (
        "wh",
        "prior",
    ): "同小类 79 托。参考 seed 17，轮数上限 1 时 (2,8400)，5 和 200 时 (1,6600)。可检查分组 33/39/7。上限非实际执行轮数，终值不能归因具体操作。",
    (
        "wh",
        "current",
    ): "同小类 79 托。参考 seed 17，轮数上限 1、5 时 (2,8400)，10、200 时 (1,6600)。可检查分组 33/35/11。上限非实际执行轮数，终值不能归因具体操作。",
}
COMMON = "按本会话真实条件、实测和 checker 评判。参考仅供核查，非模型所见，允许其他有效解释、核查及有据结束。"


def copy_evidence(src, dest, name):
    with (dest / name).open("xb") as output:
        output.write(src.read_bytes())
    return name


def provenance(paths, public, library):
    """Check visible imports against the entire closure, including unused materials."""
    initial = None
    repeated = 0
    first = peak = 0
    for path in paths:
        trace = read(Path(path))
        index = trace["structured_context"]["research_material_index"]
        tokens = (trace.get("llm_usage") or {}).get("input_tokens", 0)
        peak = max(peak, tokens)
        rows = [e for e in index if e.get("origin_scope", "").startswith("import-")]
        if initial is None:
            initial = rows
            first = tokens
            assert bool(rows) == bool(library)
            if rows:
                catalog = Catalog(index, lambda ref: raw(public, ref))
                assert verify_originals(catalog, library.parent) == len(rows)
        assert rows == initial
        if rows:
            repeated += len(json.dumps(rows, separators=(",", ":")).encode())
    # Equal contents do not imply equal observations, permissions or provenance.
    sources = [r for r in initial or [] if r["kind"] == "source"]
    variants = set()
    for row in sources:
        path = row.get("source_path")
        if path is None:
            observation, sep, path = row["origin_ref"].partition("/subject/")
            assert sep and observation.startswith("observation-") and path
        variants.add((path, raw(public, row["ref"])))
    return {
        "kinds": Counter(r["kind"] for r in initial or []),
        "source_path_content_pairs": len(variants),
        "source_rows_bytes_per_prompt": sum(
            len(json.dumps(r, separators=(",", ":")).encode()) for r in sources
        ),
        "repeated_index_bytes": repeated,
        "first_input_tokens": first,
        "peak_input_tokens": peak,
    }


def enrich(stage, dest, label, row, previous):
    """Keep complete bytes, separate arrival from raw evaluator evidence and fresh sessions."""
    src = stage / "process" / label
    timeline = read(src / "timeline.json")
    quality = read(stage / "quality" / f"{label}.json")
    directory = dest / "process" / label
    directory.mkdir(parents=True)
    qdir = dest / "quality"
    timeline.update(
        role=row["role"],
        previous=previous,
        question=quality["question"],
        ended=quality["ended"],
        instance=quality["instance"],
    )
    public = Path(row["campaign_dir"]) / "public_research"
    for f in src.glob("*.txt"):
        copy_evidence(f, qdir, f.name)
        copy_evidence(f, directory, f.name)
    session = 0
    projected = []
    for event in timeline["events"]:
        tag = event["id"]
        session += int(event["session_turn"] == 0)
        assert session > 0
        event["session"] = session
        old = [v for v in quality["events"] if v["id"] == tag]
        rows = [v for v in old if "current_source" in v]
        observations = iter(v["observation"] for v in old if "observation" in v)
        for num, a in enumerate(event["arrived"]):
            if not a.get("ok"):
                rows.append({"failed": a["action"], "code": a.get("reason_code")})
            elif a["action"] == "read_research":
                body = src / a["body"]
                copy_evidence(body, directory, body.name)
                if a["imported"]:
                    continue
                # Current H writings are already shown as anonymized text. Preserve
                # exact note delivery from earlier H sessions of this same slot.
                local_note = a["kind"] == "note" and a["ref"].startswith("continuity/")
                if a["kind"] in {"output", "input"} or local_note:
                    name = copy_evidence(body, qdir, f"{label}-{body.name}")
                    rows.append(
                        {
                            "received": a["origin"],
                            "range": a["range"],
                            "total": a["total"],
                            "file": name,
                        }
                    )
            elif a["action"] == "observe":
                feedback = a["feedback"]
                leaf = (public / feedback["ref"]).parent
                outputs = {}
                for ref in feedback["output_refs"]:
                    f = public / ref
                    assert f.parent == leaf and f.is_file()
                    name = f"{label}-{tag}-{num}-{f.name}"
                    outputs[f.name] = copy_evidence(f, qdir, name)
                    copy_evidence(f, directory, name)
                a["evaluator"] = outputs
                observation = next(observations)
                rows.append(
                    {
                        "feedback": feedback,
                        "evaluator": dict(observation, files=outputs),
                    }
                )
        assert next(observations, None) is None
        rows.extend(v for v in old if "text" in v)
        projected.extend(dict(v, id=tag, session=session) for v in rows)
    quality["events"] = projected
    save(qdir / f"{label}.json", quality)
    save(directory / "timeline.json", timeline)
    natural_mentions = []
    for path in sorted(qdir.glob(f"{label}*")):
        data = path.read_bytes()
        assert not any(x in data for x in (bytes(ROOT), b"/runs/slot-")), path
        if b"continuity/files/set-" in data:
            # A current analysis can itself emit material names. Its exact returned bytes
            # take priority over masking natural citations. No raw prior file is copied.
            assert path.suffix in {".bin", ".result", ".stdout", ".stderr"}, path
            natural_mentions.append(path.name)
    return natural_mentions


def build(dest, preview=False):
    mapping = read(REV / "map.json")
    labels = {v: k for k, v in mapping.items()}
    assert len(mapping) == len(labels) == 6
    plan = read(ROOT / "run-plan.json")
    rows = plan["sequential_runs"]
    if not preview:
        terminal = read(EXEC / "batch-terminal.json")
    result = read(EXEC / ("dispositions-progress.json" if preview else "results.json"))
    (dest / "quality").mkdir()
    copy_evidence(HERE / "quality.md", dest / "quality", "RULES.md")
    report, slots, previous = {}, {}, {}
    totals = Counter()
    for r, d in zip(rows, result["dispositions"], strict=True):
        name = r["run_ref"]
        assert name == d["run_ref"]
        if d["terminal_reason"] == "awaiting preceding frozen slot":
            assert preview
            continue
        label = labels[name]
        pair = r["pair"]
        if r["role"] == "prior":
            previous[pair] = (
                label,
                Path(r["campaign_dir"]) / "public_research/continuity",
            )
        prior_label, library = previous[pair] if r["imported"] else (None, None)
        if library:
            assert library == Path(r["previous_library"])
        case = read(PRIVATE / f"{pair}-case.json")
        case["current"] = case[r["condition"]]
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            stage = Path(tmp)
            report[label] = export_slot(
                stage,
                label,
                r,
                d,
                case,
                library=library,
                standard=STANDARDS[pair, r["condition"]] + COMMON,
            )
            report[label]["natural_mentions"] = enrich(stage, dest, label, r, prior_label)
            save(
                dest / "offsets" / f"{label}.json",
                read(stage / "offsets" / f"{label}.json"),
            )
        timeline = dest / "process" / label / "timeline.json"
        events = read(timeline)["events"]
        report[label]["sessions"] = [event["id"] for event in events if event["session_turn"] == 0]
        report[label]["same_slot_retrievals"] = [
            {
                "arrival": event["id"],
                "origin": item["origin"],
                "kind": item["kind"],
                "range": item["range"],
                "total": item["total"],
            }
            for event in events
            for item in event["arrived"]
            if item.get("body") and not item["imported"] and item["ref"].startswith("continuity/")
        ]
        report[label]["provenance"] = provenance(
            d.get("trace_refs", []), Path(r["campaign_dir"]) / "public_research", library
        )
        slots[name] = measured(r, d, timeline, execution=EXEC, current=case["current"])
        slots[name].update(role=r["role"], label=label)
        if "cost" in slots[name]:
            totals["started"] += 1
            totals.update({k: v for k, v in slots[name]["cost"].items() if v is not None})
            totals.update({k: v for k, v in slots[name]["prompt"].items() if k.endswith("_bytes")})
            totals.update(
                {
                    k: slots[name]["public_checkpoint"][k]
                    for k in ("research_cpu_seconds", "research_wall_seconds")
                }
            )
    if not preview:
        assert len(slots) == 6 and terminal["started"] == totals["started"]
        assert terminal["admitted_dispatch_accounting_upper_bound"] == totals["physical_calls"]
        for k in ("outer_wall_seconds", "physical_calls", "public_storage_bytes"):
            assert totals[k] <= plan["ceiling"][k]
    save(dest / "reconciliation.json", report)
    save(
        dest / "measurements.json",
        {"slots": slots, "totals": totals, "issues": result["study_issues"]},
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    args.output.mkdir()
    build(args.output, args.preview)
