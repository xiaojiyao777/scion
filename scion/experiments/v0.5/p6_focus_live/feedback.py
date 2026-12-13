"""Post-hoc B audit. Reconstruct input limits and refusals without running research code."""

import argparse
import base64
import os
from types import SimpleNamespace

from live import EXEC, PRIVATE, ROOT, STUDY, read, save
from scion.observation.service import ObservationService
from scion.problem.public_input import PublicInputError
from tools.p6_material_reuse import file_bytes, require


def lengths(blobs, budget):
    # Mirror the session's conversion. Capture the actual service payload *before* execution.
    inputs = {
        name: {"encoding": "base64", "data": base64.b64encode(body).decode("ascii")}
        for name, body in blobs.items()
    }
    stub = SimpleNamespace(budget=SimpleNamespace(**budget), _observe=lambda **kw: kw["raw_input"])
    raw = ObservationService.analyze(stub, binding=None, script="", inputs=inputs, limits=None)
    problem = None
    try:
        require(ObservationService._decode(stub, raw) == inputs, "transport mismatch")
    except PublicInputError as exc:
        problem = exc.reason_code
    return {
        "references": len(inputs),
        "decoded_bytes": sum(map(len, blobs.values())),
        "encoded_bytes": len(raw),
        "limit": budget["max_input_bytes"],
        "decode_error": problem,
    }


def inspect(paths, public):
    rows = []
    for i, path in enumerate(paths[:-1], 1):
        t = read(path)
        act = t["response"]
        analysis = act.get("action") == "observe" and act.get("mode") == "analysis"
        if not analysis and not act.get("evidence_refs"):
            continue
        ctx = t["structured_context"]
        next_ctx = read(paths[i])["structured_context"]
        entry = {e["ref"]: e for e in ctx["research_material_index"]}
        before = ctx["public_observation"]
        (item,) = next_ctx["public_observation"]["tool_results"][len(before["tool_results"]) :]
        require(item["action"] == act["action"], "mismatched action")
        result = {
            "request": f"T{i:03}",
            "received": f"T{i + 1:03}",
            "ok": item["ok"],
            "reason": item.get("reason_code"),
            "input_tokens": t["llm_usage"]["input_tokens"],
        }
        if analysis:
            refs = act["input_refs"]
            require(len(set(refs)) == len(refs), "duplicate input")
            require(entry[act["script_ref"]]["kind"] == "script", "missing script")
            blobs = {r: file_bytes(public, r) for r in refs}
            require(all(len(b) == entry[r]["bytes"] for r, b in blobs.items()), "index drift")
            sizes = lengths(blobs, before["limits"])
            require(sizes["decoded_bytes"] <= sizes["limit"], "raw cap")
            if not item["ok"]:
                require(
                    item["reason_code"] == "INPUT_INVALID"
                    and sizes["decode_error"] == "INPUT_SIZE_LIMIT",
                    "different refusal",
                )
            else:
                require(sizes["decode_error"] is None, "accepted despite decoder error")
            result.update(sizes)
        else:
            missing = [ref for ref in act["evidence_refs"] if ref not in entry]
            require(bool(missing) == (item.get("reason_code") == "REF_NOT_VISIBLE"), "visibility")
            result["missing_from_material_index"] = missing
        rows.append(result)
    return rows


def audit():
    require(STUDY == "b" and read(EXEC / "batch-terminal.json")["started"] == 4, "B only")
    rows = read(EXEC / "results.json")["dispositions"]
    out = {}
    for row in rows:
        folder = ROOT / "runs" / row["run_ref"]
        paths = sorted((folder / "llm_traces").glob("*.json"))
        require([str(p) for p in paths] == row["trace_refs"], "trace paths")
        out[row["run_ref"]] = inspect(paths, folder / "public_research")
    return out


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    target = PRIVATE / "feedback-audit.json"
    data = audit()
    if args.check:
        require(read(target) == data, "audit differs")
    else:
        save(target, data)
    for name, rows in data.items():
        bad = [r for r in rows if not r["ok"]]
        print(
            name,
            [
                (r["request"], r.get("decoded_bytes"), r.get("encoded_bytes"), r["reason"])
                for r in bad
            ],
            sum(r["input_tokens"] for r in bad),
        )
