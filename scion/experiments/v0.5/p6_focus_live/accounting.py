"""Evidence-only accounting. Never make scientific judgments from filenames or outcomes."""

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from live import (
    EXEC,
    HERE,
    PRIVATE,
    ROOT,
    STUDY,
    base,
    cases,
    files,
    fixture,
    library,
    plan,
    previous,
    read,
    save,
)
from tools.p6_material_reuse import file_bytes, require

sys.path.append(str(HERE.parent))
from focus import LOCAL, canonical, instance, targets, verify_question
from p6_focus_live.exercise import control, verify_import, verify_local
from p6_pursuit.metrics import FIELDS, coverage, receipt, tokens


def first(row, trace, public, case):
    """Real traces store input_schema and name, without the tool description wrapper."""
    snapshot = {
        "context": trace["structured_context"],
        "prompt": trace["user_prompt"],
        "system": trace["system_blocks"],
        "tool": trace["tool_schema"],
    }
    mock = read(PRIVATE / "exercise" / row["run_ref"] / "first.json")
    require(trace["tool_name"] == mock["tool"]["name"], "tool name")
    mock["tool"] = mock["tool"]["input_schema"]
    text = row["question"]
    require(
        control(snapshot, text, STUDY) == control(mock, text, STUDY),
        "request differs from preflight",
    )
    entries = snapshot["context"]["research_material_index"]
    inputs = targets(entries, public, case["instance"])
    imported = verify_import(public, entries, library(row["pair"]) if row["imported"] else None)
    local = verify_local(public, entries, files(fixture(row["pair"]) / "tree"), imported)
    return {"inputs": inputs, "imported": imported, "local_sources": local}


def solver(public, item, req, case, index, tag):
    """Keep invalid observations in the ledger. Only attribute complete checked results."""
    record = {
        "feedback": tag,
        "ref": item["ref"],
        "input": req["input_ref"],
        "source": req["source_role"],
        "args": req["public_args"],
        "seed": req["seed"],
        "execution": item["execution"],
        "data": item["data"],
    }
    path = (public / item["request_ref"]).parent
    status = read(path / "record.json")
    raw = instance(file_bytes(public, req["input_ref"]))
    record["current"] = canonical(raw) == canonical(case["instance"])
    record["origin"] = index[req["input_ref"]].get("origin_scope")
    if item["execution"] != "completed" or item["data"] != "valid":
        return record
    for key in ("subject", "checker"):
        usage = status["usage"][key]
        require(
            usage["started"] and usage["returncode"] == 0 and usage["reason_code"] == "COMPLETED",
            "execution",
        )
    inp = read(path / "input/request.json")
    require(
        canonical(raw)
        == canonical(read(path / "input/instance.json"))
        == canonical(inp["instance"])
        and all(inp[k] == req[k] for k in ("public_args", "seed")),
        "solver input or settings",
    )
    require(
        inp["source_config"] == ({"operator_selection": "registry"} if case["key"] == "wh" else {}),
        "config",
    )
    reference = (
        previous.ROOT
        / "runs"
        / ("slot-06" if case["key"] == "cv" else "slot-01")
        / "public_research/observation-000001"
    )
    for part in ("subject", "checker", "runner"):
        require(files(path / part) == files(reference / part) != {}, "execution workspace differs")
    solution = read(path / "subject.result")
    require(
        solution["outcome"] == "returned"
        and canonical(read(path / "checker_input/request.json"))
        == canonical({"instance": raw, "solution": solution["solution"]}),
        "different checked solution",
    )
    checked = read(path / "checker.result")
    require(checked["feasibility"] == checked["consistency"] == "pass", "check failed")
    record["objective"] = checked["recomputed_objective"]
    return record


def inspect(row, disp, case):
    campaign = Path(row["campaign_dir"])
    public = campaign / "public_research"
    paths = sorted((campaign / "llm_traces").glob("*.json"))
    name = f"{row['sequence']:02}"
    stage = read(EXEC / (name + ".json"))
    require(
        stage["disposition"] == disp and [str(p) for p in paths] == disp["trace_refs"],
        "missing trace",
    )
    saved = read(EXEC / (name + ".source.json"))
    require(
        saved["retention_status"] == "recorded"
        and not read(Path(saved["source_capture_ref"]))["missing"],
        "retention",
    )
    require(
        canonical(instance(file_bytes(public, LOCAL))) == canonical(case["instance"]),
        "local target",
    )
    stats = {
        "turns": [],
        "reads": [],
        "measurements": [],
        "notes": [],
        "observations": [],
        "tool_failures": [],
    }
    history = []
    session = 0
    for turn, path in enumerate(paths, 1):
        t = read(path)
        tag = f"T{turn:03}"
        ctx = t["structured_context"]
        require(
            t["model"] == base.MODEL and t["request_kind"] == "hypothesis_research_turn",
            "model or task",
        )
        entries = verify_question(ctx, t["user_prompt"], t["system_blocks"], row["question"], True)
        index = {e["ref"]: e for e in entries}
        if turn == 1:
            stats["first"] = first(row, t, public, case)
            imported = {
                e["ref"]: e for e in entries if e.get("origin_scope", "").startswith("import-")
            }
        require(
            imported
            == {e["ref"]: e for e in entries if e.get("origin_scope", "").startswith("import-")},
            "library changed",
        )
        action = (t.get("response") or {}).get("action")
        stats["turns"].append(
            {
                "tag": tag,
                "ok": t["ok"],
                "action": action,
                "usage": {k: (t.get("llm_usage") or {}).get(k) for k in FIELDS.values()},
            }
        )
        if not t["ok"]:
            continue
        if ctx["hypothesis_research"]["turn_index"] == 0:
            history = []
            session += 1
        feedback = ctx["public_observation"]["tool_results"]
        require(feedback[: len(history)] == history, "feedback history")
        for item in feedback[len(history) :]:
            if not item["ok"]:
                stats["tool_failures"].append({"feedback": tag, "reason": item.get("reason_code")})
            elif item["action"] == "read_research":
                stats["reads"].append(receipt(index[item["ref"]], item, public, session, tag))
            elif item["action"] == "write_research" and item["kind"] == "note":
                stats["notes"].append({"feedback": tag, "session": session, "ref": item["ref"]})
            elif item["action"] == "observe":
                req = read(public / item["request_ref"])
                require(
                    turn > 1 and canonical(req) == canonical(read(paths[turn - 2])["response"]),
                    "different request",
                )
                stats["observations"].append(
                    {
                        "feedback": tag,
                        "session": session,
                        "mode": req["mode"],
                        "execution": item["execution"],
                    }
                )
                if req["mode"] == "subject_run":
                    stats["measurements"].append(solver(public, item, req, case, index, tag))
        history = feedback
    stats["sessions"] = session
    stats["coverage"], stats["whole"] = coverage(stats["reads"], set(imported) if paths else set())
    stats["tokens"] = tokens(stats["turns"], disp["costs"])
    stats["checkpoints"] = stage["evidence"]["public_usage_checkpoints"]
    stats["failed_requests"] = sum(not turn["ok"] for turn in stats["turns"])
    stats["observed_after_note"] = []
    for note in stats["notes"]:
        arrival = next(
            (
                w["arrived"]
                for w in stats["whole"]
                if w["session"] == note["session"] and w["ref"] == note["ref"]
            ),
            None,
        )
        later = [
            x["feedback"]
            for x in stats["observations"]
            if x["session"] == note["session"] and arrival and x["feedback"] > arrival
        ]
        stats["observed_after_note"].append(
            {"first_complete": arrival, "subsequent_feedback": later}
        )
    stats["observed_subject_starts"] = sum(
        bool(read(p)["usage"].get("subject", {}).get("started"))
        for p in public.glob("observation-*/record.json")
    )
    require(stats["observed_subject_starts"] == disp["costs"]["started_subjects"], "subject count")
    return stats


def account():
    require(not (EXEC / "active-slot.json").exists(), "ongoing research")
    terminal = read(EXEC / "batch-terminal.json")
    assignment = read(ROOT / "run-plan.json")
    require(assignment == plan(), "allocation")
    definitions = cases()
    dispositions = read(EXEC / "results.json")["dispositions"]
    require(Counter(r["disposition"] for r in dispositions) == terminal["dispositions"], "terminal")
    slots = {}
    for row, d in zip(assignment["sequential_runs"], dispositions, strict=True):
        name = row["run_ref"]
        require(name == d["run_ref"] and name not in slots, "wrong order")
        result = {k: d[k] for k in ("terminal_reason", "disposition", "costs")}
        result.update(pair=row["pair"], role=row["role"])
        slots[name] = result
        if d["disposition"] == "not_run":
            continue
        try:
            result.update(inspect(row, d, definitions[row["pair"]]))
        except (OSError, ValueError, KeyError, TypeError, AssertionError) as exc:
            result["audit_error"] = str(exc)
    return {"terminal": terminal, "slots": slots}


if __name__ == "__main__":
    os.umask(0o077)
    opts = argparse.ArgumentParser()
    opts.add_argument("--check", action="store_true")
    args = opts.parse_args()
    out = PRIVATE / "accounting.json"
    result = account()
    if args.check:
        require(read(out) == result, "changed accounting")
    else:
        save(out, result)
    for key, row in result["slots"].items():
        print(
            key, row["terminal_reason"], row["costs"].get("physical_calls"), row.get("audit_error")
        )
