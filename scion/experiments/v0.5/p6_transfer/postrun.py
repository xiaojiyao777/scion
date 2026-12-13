"""Reconcile the frozen study's native traces, recorded work, retained trees and costs.

Read-only with respect to the study. Do not infer a research outcome from a tool call.
"""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from review import EXEC, REVIEW
from study import ROOT, files, read, save

STARTED = {
    "subject": "started_subjects",
    "checker": "started_checkers",
    "analysis": "started_analyses",
}


def measured(row, disposition, timeline, *, execution=EXEC, current=None):
    name = row["run_ref"]
    directory = Path(row["campaign_dir"])
    events = read(timeline)["events"]
    result = {
        "pair": row["pair"],
        "imported": row["imported"],
        "disposition": disposition["disposition"],
        "stop": disposition["terminal_reason"],
        "events": len(events),
    }
    if disposition["disposition"] == "not_run":
        assert not events
        return result
    n = name.removeprefix("slot-")
    closed = read(execution / f"{n}.json")
    assert closed["disposition"] == disposition
    proof = closed["evidence"]
    assert proof["trace_budget_matches"] and proof["terminal_projection_matches"]
    assert not proof["metric_refs"]
    summary = read(directory / "campaign_summary.json")
    terminal = summary["run_result"]
    assert terminal == read(directory / "status.json")["run_result"]
    assert terminal["run_intent"] == "investigation"
    assert terminal["stop_reason"] == result["stop"]
    assert not any(terminal["protocol_stage_counts"].values())
    assert terminal["evaluated_rounds"] == terminal["formal_stage_limit"] == 0
    assert not summary["n_experiments"] and summary["champion_version"] == 1
    if result["stop"] == "research_concluded":
        assert (directory / "public_research" / terminal["conclusion_ref"]).is_file()
        assert events[-1]["response"]["action"] == "conclude_research"
    retained = read(execution / f"{n}.source.json")
    capture = read(Path(retained["source_capture_ref"]))
    assert not capture["missing"] and not capture["stage_candidate_refs"]
    assert {item["role"] for item in capture["copied"]} == {"initial_champion", "terminal_champion"}
    initial = files(Path(row["initial_tree_ref"]))
    for item in capture["copied"]:
        assert files(Path(item["original_ref"])) == files(Path(item["retained_ref"])) == initial
    cost = disposition["costs"]
    cap = row["budget"]
    assert cost["formal_evaluated_rounds"] == 0
    for k in ("outer_wall_seconds", "physical_calls", "public_storage_bytes"):
        assert 0 <= cost[k] <= cap[k]
    assert len(events) == proof["trace_count"] == cost["physical_calls"]
    assert summary["proposal_runtime"]["provider_calls"]["budget_admitted"] == len(events)

    profile = Counter()
    trace_failures = []
    for e, path in zip(events, disposition["trace_refs"], strict=True):
        t = read(Path(path))
        assert t["response"] == e["response"]
        if not t["ok"]:
            trace_failures.append(e["id"])
        for key in ("input_tokens", "output_tokens"):
            profile[key] += (t.get("llm_usage") or {}).get(key, 0)
        index = t["structured_context"]["research_material_index"]
        profile["index_bytes"] += len(json.dumps(index, separators=(",", ":")).encode())
        profile["user_prompt_bytes"] += len(t["user_prompt"].encode())
    for k in ("input_tokens", "output_tokens"):
        assert profile[k] == cost[k]
    public = directory / "public_research"
    records = sorted(public.glob("observation-*/record.json"))
    work = Counter()
    observations = []
    if current is None:
        current = read(ROOT / "private/references.json")[row["pair"]]["current"]
    for path in records:
        rec = read(path)
        leaf = path.parent
        for kind, key in STARTED.items():
            work[key] += int(rec["usage"].get(kind, {}).get("started", False))
        item = {
            "observation": leaf.name,
            **{k: rec[k] for k in ("mode", "execution", "capture", "data", "reason_code")},
        }
        if rec["mode"] == "subject_run":
            req = read(leaf / "input/request.json")
            item.update(
                same_instance=req["instance"] == current,
                seed=req["seed"],
                args=req["public_args"],
                role=rec["source_condition"]["role"],
            )
            if rec["data"] == "valid":
                check = read(leaf / "checker.result")
                assert check["feasibility"] == check["consistency"] == "pass"
                item["objective"] = check["recomputed_objective"]
            if (
                rec["execution"] == "completed"
                and rec["data"] == "valid"
                and item["same_instance"]
                and item["role"] == "current"
            ):
                work["current_valid"] += 1
        observations.append(item)
    checkpoint = proof["public_usage_checkpoints"]
    for k, v in STARTED.items():
        assert work[v] == cost[v] == checkpoint[v] <= cap[f"public_{k}_runs"]
    for k in ("cpu_seconds", "wall_seconds"):
        assert checkpoint["research_" + k] <= cap["public_" + k]
    failures = [
        {"arrival": e["id"], "feedback": a}
        for e in events
        for a in e["arrived"] + e["other_results"]
        if a.get("ok") is False
    ]
    counts = Counter((e.get("response") or {}).get("action", "no_response") for e in events)
    result.update(
        cost=cost,
        public_checkpoint=checkpoint,
        retained_trees=len(capture["copied"]),
        run_validity=terminal["run_validity"],
        actions=counts,
        tool_refusals=failures,
        generation_errors=trace_failures,
        prompt=profile,
        work=work,
        observations=observations,
    )
    return result


def calculate(packet, preview):
    data = read(ROOT / "run-plan.json")
    record = read(EXEC / ("dispositions-progress.json" if preview else "results.json"))
    labels = {s: l for l, s in read(REVIEW / "map.json").items()}
    report = {}
    for row, disp in zip(data["sequential_runs"], record["dispositions"], strict=True):
        name = row["run_ref"]
        assert name == disp["run_ref"]
        if disp["terminal_reason"] == "awaiting preceding frozen slot":
            assert preview
            continue
        report[name] = measured(row, disp, packet / "process" / labels[name] / "timeline.json")
    totals = {}
    for arm in (True, False, None):
        cells = [v for v in report.values() if arm is None or v["imported"] is arm]
        active = [v for v in cells if "cost" in v]
        aggregate = Counter()
        for entry in active:
            aggregate.update({k: v for k, v in entry["cost"].items() if v is not None})
            aggregate.update({k: v for k, v in entry["prompt"].items() if k.endswith("_bytes")})
            aggregate["current_valid"] += entry["work"]["current_valid"]
            aggregate["provider_errors"] += len(entry["generation_errors"])
            aggregate["tool_refusals"] += len(entry["tool_refusals"])
            aggregate.update(x["mode"] + "_" + x["execution"] for x in entry["observations"])
        key = "all" if arm is None else ("imported" if arm else "empty")
        totals[key] = {"rows": len(cells), "started": len(active), **aggregate}
    if not preview:
        terminal = read(EXEC / "batch-terminal.json")
        assert len(report) == len(labels) == 8
        assert totals["all"]["started"] == terminal["started"]
        assert (
            totals["all"]["physical_calls"] == terminal["admitted_dispatch_accounting_upper_bound"]
        )
        for k in ("outer_wall_seconds", "physical_calls", "public_storage_bytes"):
            assert totals["all"][k] <= data["ceiling"][k]
    return {"slots": report, "totals": totals, "issues": record["study_issues"]}


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    save(args.output, calculate(args.packet, args.preview))
