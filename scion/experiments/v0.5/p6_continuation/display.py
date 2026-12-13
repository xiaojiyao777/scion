"""Evaluator-only, byte-exact replay of the previous diagnostic's real H inputs."""

import argparse
import base64
import json
from collections import Counter
from pathlib import Path

from tools.p6_material_reuse import column_size, encode, file_bytes, load, require

TRANSFER = Path("/home/clawd/research/scion-experiments/v05-p6-transfer-sol62-20261213")


def project(item, original):
    """Try one text representation for precisely the range already delivered."""
    start, end = item["offset"], item["next_offset"]
    require(item["ok"] and item["encoding"] == "base64", "unknown delivery")
    require(0 <= start <= end <= item["total_bytes"] == len(original), "range")
    raw = base64.b64decode(item["data"], validate=True)
    require(raw == original[start:end], "unmatched bytes")
    try:
        text = raw.decode("utf8")
    except UnicodeError:
        return item
    if any(not (c.isprintable() or c in "\r\n\t") for c in text):
        return item
    out = dict(item, encoding="utf-8", data=text)
    restored = json.loads(encode(out))
    restored["encoding"] = "base64"
    restored["data"] = base64.b64encode(restored["data"].encode()).decode()
    require(encode(item) == encode(restored), "not reversible")
    return out


def replay(root):
    plan = load(root / "run-plan.json")
    logs = root / "operator/execution"
    assigned = load(logs / "results.json")["dispositions"]
    summary = load(logs / "batch-terminal.json")
    per_row = {}
    for r, d in zip(plan["sequential_runs"], assigned, strict=True):
        name = r["run_ref"]
        require(name == d["run_ref"], "allocation mismatch")
        count = Counter()
        history = []
        for path in d["trace_refs"]:
            t = load(Path(path))
            require(t["ok"] and t["request_kind"] == "hypothesis_research_turn", "other request")
            ctx = t["structured_context"]
            prompt = t["user_prompt"]
            pub, index = ctx["public_observation"], ctx["research_material_index"]
            for key in ("public_observation", "research_material_index"):
                require('"' + key + '":' + encode(ctx[key]) in prompt, "unverified serialization")
            count["requests"] += 1
            count["prompt_bytes"] += len(prompt.encode())
            count["index_bytes"] += len(encode(index))
            count["column_bytes"] += column_size(index)
            if ctx["hypothesis_research"]["turn_index"] == 0:
                history = []
            items = pub["tool_results"]
            require(items[: len(history)] == history, "changed history")
            catalog = {row["ref"]: row for row in index}
            for i, item in enumerate(items):
                if item.get("action") != "read_research" or not item.get("ok"):
                    continue
                ref = item["ref"]
                content = file_bytes(root / "runs" / name / "public_research", ref)
                require(catalog[ref]["bytes"] == len(content), "index length")
                view = project(item, content)
                count["delivered_bytes"] += len(encode(item))
                count["as_text_ascii_json_bytes"] += len(encode(view))
                count["as_text_utf8_json_bytes"] += len(
                    json.dumps(view, ensure_ascii=False, separators=(",", ":")).encode()
                )
                count["read_feedbacks"] += 1
                if i >= len(history):
                    count["issued_reads"] += 1
                    count["text_safe"] += int(view["encoding"] == "utf-8")
                    if catalog[ref].get("origin_scope", "").startswith("import-"):
                        count["old_reads"] += 1
                        count["old_text_safe"] += int(view["encoding"] == "utf-8")
            history = items
        per_row[name] = count
    total = sum(per_row.values(), Counter())
    require(
        total["requests"] == summary["admitted_dispatch_accounting_upper_bound"],
        "unreconciled calls",
    )
    return {"slots": per_row, "totals": total}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    report = replay(TRANSFER)
    with args.output.open("x") as fp:
        json.dump(report, fp, indent=2)
    print(report["totals"])
