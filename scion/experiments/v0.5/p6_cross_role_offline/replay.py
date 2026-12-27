"""CR5. Reconstruct all assignments of the sealed falsification batch, read-only."""

import json
import sys
from pathlib import Path

from p6_inquiry_live.review_packets import submission
from tools.p6_cross_role import sessions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import path, read, require, same
from tools.p6_research_loop import acted


def replay(root):
    plan = read(root, "run-plan.json")["sequential_runs"]
    execution = path(root, "operator/execution")
    terminal = read(execution, "batch-terminal.json")
    dispositions = read(execution, "results.json")["dispositions"]
    vacant = [f"slot-{i:02d}" for i in range(9, 17)]
    require(
        len(plan) == len(dispositions) == 16
        and terminal["conditional_schedule_complete"] is True
        and terminal["execution_stop"] is None
        and terminal["status"] == "incomplete"
        and terminal["stop_reason"] == "allocation_incomplete"
        and terminal["no_eligible_publication"] == vacant
        and not (execution / "active-slot.json").exists(),
        "not the expected terminal record",
    )
    slots = []
    for i, (spec, d) in enumerate(zip(plan, dispositions, strict=True), 1):
        ref = f"slot-{i:02d}"
        campaign = root / "runs" / ref
        require(
            spec["sequence"] == i
            and spec["run_ref"] == ref == d["run_ref"]
            and spec["campaign_dir"] == str(campaign),
            "wrong allocation",
        )
        row = {
            "slot": i,
            "problem": spec["problem"],
            "status": d["disposition"],
            "reason": d["terminal_reason"],
            "calls": d["admitted_dispatch_accounting_upper_bound"],
        }
        slots.append(row)
        if ref in vacant:
            require(
                spec["role"] == "current"
                and row["status"] == "not_run"
                and row["reason"] == "no_eligible_publication"
                and row["calls"] == d["formal_stage_upper_bound"] == 0
                and not d["trace_refs"]
                and not campaign.exists(),
                "unexpected execution",
            )
            continue
        require(
            spec["role"] == "prior"
            and d["evidence_status"] == "usable"
            and row["status"] == ("research_concluded" if i in (3, 5) else "evaluated"),
            "missing author",
        )
        traces = sorted(
            str(file) for file in path(campaign, "llm_traces").glob("*.json")
        )
        require(
            same(traces, d["trace_refs"])
            and len(traces) == row["calls"] == d["costs"]["physical_calls"],
            "missing trace",
        )
        log = timeline(campaign)
        row["sessions"] = list(sessions(log))
        if i == 6:
            require(acted(log, log.at(26)) == "abandon", "missing first disposition")
        if row["status"] == "evaluated":
            sent = submission(log)
            row["submission"] = {"turn": sent["turn"], "revision": sent["revision"]}
    require(
        sum(s["calls"] for s in slots) == 372 == terminal["costs"]["physical_calls"],
        "dispatch count",
    )
    return slots


def check(slots):
    c = [s["sessions"] for s in slots[:8]]
    require([len(rows) for rows in c] == [1, 1, 0, 1, 0, 2, 1, 1], "C count")
    require(
        all(not r["gaps"] and r["expected_effect_present"] for rows in c for r in rows),
        "missing evidence",
    )
    selected = [
        m
        for rows in c
        for r in rows
        for m in r["runs"]
        if m.get("selected") and all(m["selected"])
    ]
    require(
        len(selected) == 13 and all(m["read"] == [None] * 3 for m in selected),
        "selection versus delivery",
    )
    require(
        not any(m["role"] == "draft" for m in c[0][0]["runs"]),
        "unexpected slot 01 draft",
    )
    require(
        c[5][0]["last_c"] == 26 and not c[5][0]["pairs"] and c[5][1]["pairs"],
        "pooled slot 06",
    )
    require(
        c[6][0]["pairs"] and not any(p["same_input"] for p in c[6][0]["pairs"]),
        "changed slot 07",
    )
    matched = [
        (i, p)
        for i, rows in enumerate(c, 1)
        for r in rows
        for p in r["pairs"]
        if p["same_input"] and p["same_settings"] and p["same_environment"]
    ]
    require(
        [(i, p["same_limits"]) for i, p in matched]
        == [(2, True), (4, False), (6, False), (8, True)],
        "comparison changed",
    )
    require(
        matched[0][1]["revision"] == 1 and slots[1]["submission"]["revision"] == 2,
        "submitted revision",
    )
    return {
        "assignments": slots,
        "selected_groups": len(selected),
        "fully_read_groups": sum(all(m["read"]) for m in selected),
        "semantic_review_required": True,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            check(replay(Path(sys.argv[1]).resolve())), indent=2, ensure_ascii=False
        )
    )
