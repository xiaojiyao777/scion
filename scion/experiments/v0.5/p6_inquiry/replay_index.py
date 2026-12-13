"""Read only the two closed P6 cohorts. No provider calls or material execution."""

import argparse
import base64
import json
import os
from collections import Counter
from pathlib import Path

from scion.observation.material_prompt import GUIDE, HEADER, render_public_data
from scion.proposal.context_snapshot import validate_public_research_projection
from tools.p6_material_reuse import encode, file_bytes, load, require

ROOT = Path("/home/clawd/research/scion-experiments")
STUDIES = {"continuation": (6, 343), "transfer": (8, 239)}


def expand(index):
    """Independent reader of the prompt format. Never resolves or opens any paths."""
    result = []
    for item in index:
        if "shared" not in item:
            result.append(item)
            continue
        require(set(item) == {"shared", "columns", "rows", "field_order"}, "unknown group")
        shared, columns, order = item["shared"], item["columns"], item["field_order"]
        require(shared.get("kind") == "source" and {"ref", "bytes"} <= set(columns), "not source")
        require(not set(shared).intersection(columns), "column collision")
        require(set(shared) | set(columns) == set(order), "field mismatch")
        require(len(order) == len(set(order)) == len(columns) + len(shared), "duplicate keys")
        require(bool(item["rows"]), "empty group")
        for row in item["rows"]:
            fields = {**shared, **dict(zip(columns, row, strict=True))}
            result.append({key: fields[key] for key in order})
    return result


def verify_prompt(prompt, context, *, group_source_rows):
    """Compare the public H data actually presented with its ungrouped trace."""
    validate_public_research_projection(context, phase="hypothesis")
    extra = {k: context[k] for k in ("public_observation", "research_material_index")}
    prefix, sep, tail = prompt.rpartition(HEADER)
    require(bool(sep), "missing public data")
    shown = json.loads(tail)
    grouped = any("shared" in row for row in shown["research_material_index"])
    require(prefix.endswith(GUIDE) == grouped, "guide mismatch")
    shown["research_material_index"] = expand(shown["research_material_index"])
    require(encode(shown) == encode(extra), "trace differs from expanded prompt")
    expected = render_public_data(extra, group_source_rows=group_source_rows)
    require(prompt.endswith(expected), "unexpected rendering")
    return shown["research_material_index"]


def check_turn(trace, public, history):
    require(trace["ok"] and trace["request_kind"] == "hypothesis_research_turn", "unknown call")
    ctx = trace["structured_context"]
    prompt = trace["user_prompt"]
    prefix, sep, tail = prompt.rpartition(HEADER)
    require(bool(sep), "missing public data")
    extra = json.loads(tail)
    require(set(extra) == {"public_observation", "research_material_index"}, "not H data")
    require(all(encode(extra[k]) == encode(ctx[k]) for k in extra), "trace differs from prompt")
    validate_public_research_projection(extra, phase="hypothesis")
    original = render_public_data(extra, group_source_rows=False)
    require(prefix + original == prompt, "legacy rendering changed")
    trial = render_public_data(extra, group_source_rows=True)
    guide, sep, data = trial.partition(HEADER)
    require(guide in ("", GUIDE) and sep and len(trial) <= len(original), "invalid rendering")
    packed = json.loads(data)["research_material_index"]
    entries = verify_prompt(prefix + trial, ctx, group_source_rows=True)
    stats = Counter(
        requests=1,
        changed=int(trial != original),
        prompt_bytes=len(prompt.encode()),
        grouped_prompt_bytes=len((prefix + trial).encode()),
        index_bytes=len(encode(entries)),
        grouped_index_bytes=len(encode(packed)),
        entries=len(entries),
        source_rows=sum(row["kind"] == "source" for row in entries),
        groups=sum("shared" in row for row in packed),
    )
    by_ref = {row["ref"]: row for row in entries}
    tools = extra["public_observation"]["tool_results"]
    if not ctx["hypothesis_research"]["turn_index"]:
        history = []
        stats["sessions"] += 1
    require(tools[: len(history)] == history, "rewritten feedback")
    for item in tools[len(history) :]:
        if not item.get("ok"):
            stats["refusals"] += 1
        elif item["action"] == "observe":
            stats["observations"] += 1
            stats["incomplete_observations"] += int(item["execution"] != "completed")
            require(all(ref in by_ref for ref in item["output_refs"]), "missing output")
        elif item["action"] == "read_research":
            entry = by_ref[item["ref"]]
            require(entry.get("availability") != "unavailable", "unavailable read")
            content = file_bytes(public, entry["ref"])
            start, end = item["offset"], item["next_offset"]
            require(
                0 <= start <= end <= len(content) == entry["bytes"] == item["total_bytes"], "size"
            )
            require(item["complete"] == (end == len(content)), "end marker")
            require(
                item["encoding"] == "base64"
                and base64.b64decode(item["data"], validate=True) == content[start:end],
                "bytes",
            )
            stats["reads"] += 1
            stats["partial"] += int(start != 0 or end != len(content))
            stats["imported"] += int(entry.get("origin_scope", "").startswith("import-"))
    return stats, tools


def replay(study):
    count, calls = STUDIES[study]
    root = ROOT / f"v05-p6-{study}-sol62-20261213"
    execution = root / "operator/execution"
    terminal = load(execution / "batch-terminal.json")
    plan = load(root / "run-plan.json")["sequential_runs"]
    rows = load(execution / "results.json")["dispositions"]
    require(len(rows) == terminal["started"] == count and not terminal["stop_reason"], "cohort")
    slots = {}
    for assignment, row in zip(plan, rows, strict=True):
        name = row["run_ref"]
        campaign = root / "runs" / name
        require(
            name == assignment["run_ref"] and campaign == Path(assignment["campaign_dir"]), "slot"
        )
        paths = [Path(x) for x in row["trace_refs"]]
        require(len(paths) == row["costs"]["physical_calls"], "physical calls")
        require(paths == sorted((campaign / "llm_traces").glob("*.json")), "incomplete traces")
        values, history = Counter(), []
        for path in paths:
            step, history = check_turn(load(path), campaign / "public_research", history)
            values.update(step)
        slots[name] = values
    total = sum(slots.values(), Counter())
    require(
        total["requests"] == calls == terminal["admitted_dispatch_accounting_upper_bound"], "calls"
    )
    require(total["grouped_prompt_bytes"] < total["prompt_bytes"], "no aggregate reduction")
    return {"slots": slots, "totals": total}


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("path", type=Path)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    result = {key: replay(key) for key in STUDIES}
    if args.check:
        require(result == load(args.path), "replay mismatch")
    else:
        with args.path.open("x") as fp:
            json.dump(result, fp, indent=2)
            fp.write("\n")
    for key, data in result.items():
        print(key, data["totals"])
