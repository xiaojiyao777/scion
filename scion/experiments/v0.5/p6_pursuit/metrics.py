"""Offline, allocation-preserving contrasts for the six pursuit investigations."""

import argparse
import base64
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pursuit import EXEC, HERE, PRIVATE, ROOT, files, library, original, read, save
from replay_index import HEADER, verify_prompt
from scion.observation.material_prompt import render_public_data
from tools.p6_material_reuse import encode, require

sys.path.append(str(HERE.parent / "p6_continuation"))
from origins import Catalog, delivered, raw, verify_originals

FIELDS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_tokens": "cache_read_input_tokens",
    "reasoning_tokens": "reasoning_output_tokens",
}
ROLES = ("empty", "plain", "group")


def source(row):
    scope = row.get("origin_scope", "")
    if scope.startswith("import-"):
        return "imported"
    return "previous_H" if scope.startswith("session-") else "local"


def rendering(prompt, ctx, grouped):
    """Hold the actual request fixed except for the public H data representation."""
    entries = verify_prompt(prompt, ctx, group_source_rows=grouped)
    extra = {key: ctx[key] for key in ("public_observation", "research_material_index")}
    plain, group = [render_public_data(extra, group_source_rows=flag) for flag in (False, True)]
    prefix = prompt.removesuffix(group if grouped else plain)
    verify_prompt(prefix + (plain if grouped else group), ctx, group_source_rows=not grouped)
    packed = json.loads(group.partition(HEADER)[2])["research_material_index"]
    delta = len(plain.encode()) - len(group.encode())
    require(delta >= 0, "negative saving")
    return {
        "actual_bytes": len(prompt.encode()),
        "plain_bytes": len((prefix + plain).encode()),
        "group_bytes": len((prefix + group).encode()),
        "saved_bytes": delta,
        "changed": int(delta > 0),
        "plain_index_bytes": len(encode(entries)),
        "group_index_bytes": len(encode(packed)),
    }


def receipt(entry, item, public, session, tag):
    ref = item["ref"]
    require(entry.get("availability") != "unavailable" and entry["ref"] == ref, "unavailable")
    data = raw(public, ref)
    start, end = item["offset"], item["next_offset"]
    require(0 <= start <= end <= len(data) == item["total_bytes"] == entry["bytes"], "bounds")
    require(item["complete"] is (end == len(data)), "end marker")
    require(
        item["encoding"] == "base64"
        and base64.b64decode(item["data"], validate=True) == data[start:end],
        "wrong bytes",
    )
    return {
        "session": session,
        "tag": tag,
        "ref": ref,
        "kind": entry["kind"],
        "scope": source(entry),
        "range": [start, end],
        "size": len(data),
    }


def coverage(receipts, imported):
    segments = defaultdict(list)
    counts = Counter()
    directly_read = set()
    for r in receipts:
        lo, hi = r["range"]
        scope = r["scope"]
        counts[scope + "_pieces"] += 1
        counts[scope + "_bytes"] += hi - lo
        if lo == hi:
            counts[scope + "_empty_pieces"] += 1
            continue
        if scope == "imported":
            directly_read.add(r["ref"])
        segments[(scope, r["session"], r["ref"], r["kind"], r["size"])].append((r["tag"], lo, hi))
    complete = []
    for (scope, session, ref, kind, size), parts in segments.items():
        tag = delivered(parts, size)
        counts[scope + ("_whole" if tag else "_partial")] += 1
        if tag:
            complete.append(
                {"ref": ref, "session": session, "arrived": tag, "kind": kind, "scope": scope}
            )
    counts["imported_without_direct_bytes"] = len(imported - directly_read)
    return dict(counts), complete


def tokens(turns, costs):
    result = {}
    for field, key in FIELDS.items():
        values = [t["usage"].get(key) for t in turns]
        known = [v for v in values if type(v) is int and v >= 0]
        complete = len(known) == len(turns) == costs["physical_calls"]
        total = sum(known) if complete else None
        require(total == costs[field], "usage differs from ledger " + field)
        result[field] = {
            "total": total,
            "known_calls": len(known),
            "known_sum": sum(known),
            "peak": max(known) if complete and known else None,
        }
    return result


def inspect_traces(paths, public, key, role):
    turns, reads = [], []
    actions, results, sizes = Counter(), Counter(), Counter()
    previous, originals = [], None
    session = 0
    for i, path in enumerate(paths, 1):
        trace = read(path)
        require(
            trace["request_kind"] == "hypothesis_research_turn" and trace["model"] == "gpt-6.2-sol",
            "unexpected dispatch",
        )
        tag = f"T{i:03d}"
        ctx, prompt = trace["structured_context"], trace["user_prompt"]
        pub, entries = ctx["public_observation"], ctx["research_material_index"]
        size = rendering(prompt, ctx, role == "group")
        sizes.update(size)
        current = [e for e in entries if source(e) == "imported"]
        if originals is None:
            originals = current
            require(bool(current) == (role != "empty"), "wrong arm")
            if current:
                catalog = Catalog(current, lambda ref: raw(public, ref))
                verify_originals(catalog, original(key).parent)
                closed = read(original(key) / "index.json")["entries"]
                require(
                    [e["reference_origins"][-1]["ref"] for e in current]
                    == [e["ref"] for e in closed],
                    "import order",
                )
        require(encode(current) == encode(originals), "import drift")
        if ctx["hypothesis_research"]["turn_index"] == 0:
            previous = []
            session += 1
        require(session > 0, "missing first H")
        result = pub["tool_results"]
        require(result[: len(previous)] == previous, "feedback drift")
        action = (trace.get("response") or {}).get("action")
        usage = trace.get("llm_usage") or {}
        turns.append(
            {
                "tag": tag,
                "session": session,
                "ok": trace["ok"],
                "error": trace.get("error_type"),
                "action": action,
                "usage": {f: usage.get(f) for f in FIELDS.values()},
                **size,
            }
        )
        if not trace["ok"]:
            continue
        actions[action or "unknown"] += 1
        index = {e["ref"]: e for e in entries}
        for item in result[len(previous) :]:
            if not item.get("ok"):
                results["public_refusals"] += 1
            elif item["action"] == "read_research":
                reads.append(receipt(index[item["ref"]], item, public, session, tag))
            elif item["action"] == "observe":
                req = json.loads(raw(public, item["request_ref"]))
                refs = req["input_refs"] if req["mode"] == "analysis" else [req["input_ref"]]
                results[req["mode"] + "_" + item["execution"]] += 1
                if any(source(index[ref]) == "imported" for ref in refs):
                    results[req["mode"] + "_with_imported_input"] += 1
            elif item["action"] == "write_research" and item["kind"] == "note":
                results["notes"] += 1
                deps = item.get("dependencies", [])
                if deps:
                    results["linked_notes"] += 1
                    results["linked_to_import"] += int(
                        any(source(index[r]) == "imported" for r in deps)
                    )
        previous = result
    imported = {e["ref"] for e in originals or []}
    counts, whole = coverage(reads, imported)
    return {
        "sessions": session,
        "traces": len(turns),
        "failures": sum(not t["ok"] for t in turns),
        "actions": dict(actions),
        "results": dict(results),
        "turns": turns,
        "imported_rows": len(imported),
        "reads": reads,
        "coverage": counts,
        "whole": whole,
        "prompt": dict(sizes),
        "saved_fraction": sizes["saved_bytes"] / sizes["plain_bytes"] if turns else None,
    }


def slot(row, disp, proof):
    directory = Path(row["campaign_dir"])
    public = directory / "public_research"
    paths = [Path(x) for x in disp.get("trace_refs", [])]
    require(paths == sorted((directory / "llm_traces").glob("*.json")), "missing traces")
    require(proof["trace_count"] == len(paths), "trace ledger")
    if paths:
        cfg = read(public / "configuration.json")
        require(
            cfg["public_observation_enabled"]
            and cfg["research_materials_enabled"]
            and cfg["link_research_notes"]
            and cfg["group_source_rows"] is (row["role"] == "group"),
            "configuration drift",
        )
    stats = inspect_traces(paths, public, row["pair"], row["role"])
    stats["tokens"] = tokens(stats["turns"], disp["costs"])
    stats["complete"] = bool(
        paths
        and proof["trace_budget_matches"]
        and proof["terminal_projection_matches"]
        and disp["terminal_reason"] == "research_concluded"
        and disp["disposition"] == "no_candidate"
        and disp["costs"]["formal_evaluated_rounds"] == 0
        and disp["evidence_status"] == "usable"
    )
    return stats


def first(disp, keep_import):
    from exercise import normalized

    trace = read(Path(disp["trace_refs"][0]))
    return normalized(
        {
            "context": trace["structured_context"],
            "prompt": trace["user_prompt"],
            "system": trace["system_blocks"],
            "tool": trace["tool_schema"],
        },
        keep_import=keep_import,
    )


def values(s):
    return {
        **s["costs"],
        "first_input_tokens": s["turns"][0]["usage"]["input_tokens"],
        "peak_input_tokens": s["tokens"]["input_tokens"]["peak"],
        "prompt_bytes": s["prompt"]["actual_bytes"],
        "first_prompt_bytes": s["turns"][0]["actual_bytes"],
        "imported_pieces": s["coverage"].get("imported_pieces", 0),
        "imported_whole": s["coverage"].get("imported_whole", 0),
    }


def contrast(left, right):
    result = {"slots": [left["run_ref"], right["run_ref"]], "matched_first": None, "delta": None}
    if all(s.get("traces") and not s.get("audit_error") for s in (left, right)):
        keep_import = left["role"] == "group"
        result["matched_first"] = first(left, keep_import) == first(right, keep_import)
        if result["matched_first"] and left["complete"] and right["complete"]:
            a, b = values(left), values(right)
            result["delta"] = {k: a[k] - b[k] if None not in (a[k], b[k]) else None for k in a}
    return result


def measure():
    plan = read(ROOT / "run-plan.json")
    rows = read(EXEC / "results.json")["dispositions"]
    terminal = read(EXEC / "batch-terminal.json")
    require(Counter(d["disposition"] for d in rows) == terminal["dispositions"], "dispositions")
    slots, by_case = {}, defaultdict(dict)
    started = charged = 0
    for row, disp in zip(plan["sequential_runs"], rows, strict=True):
        name, key, role = row["run_ref"], row["pair"], row["role"]
        require(
            name == disp["run_ref"] and name not in slots and role not in by_case[key], "allocation"
        )
        require(
            row["imported"] == (role != "empty")
            and Path(row["campaign_dir"]) == ROOT / "runs" / name,
            "assignment",
        )
        s = slots[name] = by_case[key][role] = dict(disp, pair=key, role=role, audit_error=None)
        if disp["disposition"] == "not_run":
            require(
                not disp.get("trace_refs") and not any(disp["costs"].values()), "not run with usage"
            )
            continue
        started += 1
        record = read(EXEC / (name.removeprefix("slot-") + ".json"))
        require(record["disposition"] == disp, "record mismatch")
        proof = record["evidence"]
        s.update(
            checkpoint=proof["public_usage_checkpoints"],
            invoice=proof["provider_currency_cost"],
            missing_invoice=proof["missing_currency_cost_reason"],
        )
        charged += (
            disp["costs"]["physical_calls"]
            if proof["trace_budget_matches"]
            else row["budget"]["physical_calls"]
        )
        try:
            if row["imported"]:
                require(
                    Path(row["previous_library"]) == library(key)
                    and files(library(key)) == files(original(key)),
                    "changed prior",
                )
            s.update(slot(row, disp, proof))
        except (ValueError, OSError, KeyError, TypeError, IndexError, AssertionError) as exc:
            s["audit_error"] = f"{type(exc).__name__}: {exc}"
    require(
        set(by_case) == {"cv", "wh"} and all(set(b) == set(ROLES) for b in by_case.values()),
        "matrix",
    )
    require(
        started == terminal["started"]
        and charged == terminal["admitted_dispatch_accounting_upper_bound"],
        "dispatch accounting",
    )
    comparisons = {
        key: {
            "plain-empty": contrast(b["plain"], b["empty"]),
            "group-plain": contrast(b["group"], b["plain"]),
        }
        for key, b in by_case.items()
    }
    health = EXEC / "health.json"
    return {
        "terminal": terminal,
        "slots": slots,
        "contrasts": comparisons,
        "probe": read(health) if health.exists() else None,
    }


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    report = measure()
    path = PRIVATE / "metrics.json"
    if args.check:
        require(report == read(path), "replay mismatch")
    else:
        save(path, report)
    for name, s in report["slots"].items():
        print(name, s["terminal_reason"], s.get("audit_error"), s.get("coverage"), s.get("prompt"))
    print(report["contrasts"])
