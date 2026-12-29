"""Chair only, after the two reviews. Replay from the immutable campaign records."""

import json
from collections import Counter

from factor_plan import REVIEW, ROOT, plan, settle, verify
from p6_choice_factorial import packets
from tools.p6_cross_role import sessions
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read, require, same


def inspect(root, row, disposition, evidence):
    ref = row["run_ref"]
    costs = disposition["costs"]
    again, trace, metrics, fault = settle.check_slot(
        row, evidence["exit_code"], costs["outer_wall_seconds"]
    )
    require(
        not fault
        and same(again, disposition)
        and same(trace, evidence["evidence"])
        and same(disposition, evidence["disposition"]),
        "settlement drift",
    )
    retained = evidence["retention"]
    counts = retained["custody"]["counts"]
    require(
        not retained["issues"]
        and not evidence["observed_workspaces"]["issues"]
        and not retained["custody"]["issues"]
        and counts["originals"] == counts["expected"]
        and not counts["missing"],
        "incomplete custody",
    )
    campaign = root / "runs" / ref
    usage = read(campaign, "public_research/session-000002-index.json")["usage"]
    require(
        all(
            usage[k] == costs[k]
            for k in ("started_subjects", "started_checkers", "started_analyses")
        ),
        "public cost mismatch",
    )
    log = timeline(campaign)
    (c,) = sessions(log)
    require(not c["gaps"], "cross-role audit")
    exact = [pair for pair in c["pairs"] if pair["matched"]]
    turns = [t for t in log.turns.values() if t.phase == "code"]
    reads = sorted(
        {
            t.number
            for t in turns
            if any(
                item.get("action") == "read_research"
                and item.get("complete")
                and item["ref"] in t.handoff
                for item in t.public_delta
            )
        }
    )
    dev = [
        (t.number - 1, item["outcome"], item["falsifier_outcome"])
        for t in turns
        for item in t.state_delta
        if item["action"] == "test_patch" and item.get("ok")
    ]
    probes = [t.number for t in turns if t.response.get("action") == "observe"]
    failed_analysis = [
        t.number - 1
        for t in log.turns.values()
        for item in t.public_delta
        if item.get("reason_code") == "ANALYSIS_ERROR"
    ]
    (record,) = metrics
    (step,) = read(campaign, "campaign_summary.json")["steps"]
    require(
        record["stage"] == "screening"
        and record["complete"]
        and record["attempted_pairs"] == record["valid_pairs"]
        and not record["failed_pairs"],
        "screening",
    )
    return {
        "ref": ref,
        "arm": row["arm"],
        "calls": costs["physical_calls"],
        "usage": usage,
        "originals": counts["originals"],
        "C": len(turns),
        "note_offered": sum("decision_note" in t.options for t in turns),
        "notes": [t.number for t in turns if "decision_note" in t.response],
        "pair_offered": sum("first_role" in t.options for t in turns),
        "paired": [
            t.number for t in turns if t.response.get("mode") == "compare_sources"
        ],
        "handoff_reads": reads,
        "matched_draft": sorted({p["draft"] for p in exact}),
        "matched_both_received_by_C": sorted(
            {p["draft"] for p in exact if p["both_by_boundary"]}
        ),
        "dev": dev,
        "probes": probes,
        "analysis_errors": failed_analysis,
        "revise_errors": [
            t.number - 1
            for t in turns
            for d in t.state_delta
            if d["action"] == "revise" and d.get("ok") is False
        ],
        "screen": record["gate_outcome"],
        "decision": step["decision"],
        "files": step["changed_files"],
        "case_comparison": dict(
            Counter(case["comparison"] for case in record["case_level_results"])
        ),
        "pair_comparison": dict(
            Counter(pair["comparison"] for pair in record["pairs"])
        ),
    }


def replay(root, work):
    log = root / "operator/execution"
    terminal = read(log, "batch-terminal.json")
    records = read(log, "results.json")["dispositions"]
    replayed = settle.tally(
        records, read(log, "health.json"), terminal["elapsed_seconds"]
    )
    require(
        replayed["status"] == "complete"
        and all(same(terminal[k], v) for k, v in replayed.items()),
        "batch changed",
    )
    verify(root)
    _, _, sources = packets.collect(root)
    require(
        same(sources, read(work, "chair/index.json"))
        and sorted(read(work, "chair/compare.json")) == packets.LABELS,
        "reviews not settled",
    )
    rows = [
        inspect(root, row, d, read(log, f"{row['sequence']:02}.json"))
        for row, d in zip(plan(root)["sequential_runs"], records, strict=True)
    ]
    usage = Counter()
    for row in rows:
        usage.update(row["usage"])
    return {"end": terminal, "usage": dict(usage), "rows": rows}


if __name__ == "__main__":
    print(json.dumps(replay(ROOT, REVIEW), ensure_ascii=False, indent=2))
