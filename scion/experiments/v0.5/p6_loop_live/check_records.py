"""Audit only. Match all public process starts, history reads and replay programs."""

import json
from collections import Counter
from pathlib import Path

from loop_study import OFFLINE, ROOT
from replay_loop import OUTPUT, cells
from tools.p6_loop_evidence import read, require, same, timeline, tree
from tools.p6_research_loop import _origin, _original_file


def launched(record, public):
    mode = record["mode"]
    names = ("analysis",) if mode == "analysis" else ("subject", "checker")
    usage = record["usage"]
    require(set(usage) == {"total_wall_seconds", *names}, "different process list")
    require(all(usage[k]["started"] is True for k in names), "missing start")
    actual = {
        "started_subjects": int(mode == "subject_run"),
        "started_checkers": int(mode == "subject_run"),
        "started_analyses": int(mode == "analysis"),
    }
    require(sum(actual.values()) == len(names), "unknown mode")
    cpu = sum(usage[k]["cpu_seconds"] for k in names)
    wall = usage["total_wall_seconds"]
    for k, value in {**actual, "cpu_seconds": cpu, "wall_seconds": wall}.items():
        require(same(public["usage"][k], value), "usage differs")
    for k in ("mode", "reason_code", "data", "execution", "capture"):
        require(same(record[k], public[k]), "result differs")
    return dict(actual, cpu=cpu, wall=wall)


def prior_reads(log, row):
    imports = (
        {"import-000001": Path(row["previous_library"])} if row["imported"] else {}
    )
    rows = read(log.public, "continuity/index.json")["entries"]
    index = {"continuity/" + r["ref"]: r for r in rows}
    origins = Counter()
    for (session, ref), n in log.delivered.items():
        if not ref.startswith("continuity/"):
            continue
        turn = log.at(n)
        require(turn.session == session and turn.phase == "hypothesis", "wrong reader")
        kind = turn.index[ref]["kind"]
        if kind in ("output", "note"):
            where = _origin(log, turn, ref, imports)
        else:
            where = _original_file(log, turn, ref, imports, index)
        origins[where + "." + kind] += 1
    return origins


def abandoned_attempt():
    """Check the recorded negative case without publishing its audit-only reason."""
    root = ROOT / "runs/slot-06"
    turns = sorted((root / "llm_traces").glob("*.json"))
    stop = read(root, str(turns[37].relative_to(root)))["response"]
    require(stop["action"] == "abandon" and stop["reason"], "different stop")
    index = read(root, "public_research/session-000002-index.json")
    require(
        [e["ref"] for e in index["entries"]] == ["materials/000001.input"], "C2 output"
    )
    later = turns[38:92]
    require(len(later) == 54, "missing subsequent H")
    for path in later:
        raw = read(root, str(path.relative_to(root)))
        ctx = raw["structured_context"]
        require(
            "hypothesis_research" in ctx
            and ctx["experiment_history"] == {"indexed": True, "record_count": 0},
            "unexpected H history",
        )
        request = json.dumps(
            [
                raw[k]
                for k in (
                    "structured_context",
                    "user_prompt",
                    "system_blocks",
                    "tool_schema",
                )
            ],
            ensure_ascii=False,
        )
        require(
            all(
                t not in request
                for t in (
                    stop["reason"],
                    "CODE_RESEARCH_ABANDONED",
                    "receives no validator",
                    "VNS calls the real oracle",
                    "excludes imports from oracle",
                )
            ),
            "audit text reached H",
        )
    return {"C2_public_notes": 0, "H3_checked_requests": len(later)}


def check():
    plan = read(ROOT, "run-plan.json")["sequential_runs"]
    total, origins = Counter(), Counter()
    for row in plan:
        ref = row["run_ref"]
        log = timeline(ROOT / "runs" / ref)
        origins.update(prior_reads(log, row))
        turns = [t for t in log.turns.values() if t.response["action"] == "observe"]
        paths = sorted(log.public.glob("observation-*"))
        count = Counter()
        for i, (turn, path) in enumerate(zip(turns, paths, strict=True), 1):
            require(path.name == f"observation-{i:06}", "order")
            require(same(turn.response, read(path, "public_request.json")), "request")
            record = read(path, "record.json")
            require(record["mode"] == turn.response["mode"], "mode")
            count.update(launched(record, read(path, "public.json")))
            if record["reason_code"] != "COMPLETED":
                count[f"failure.{record['reason_code']}"] += 1
        result = read(ROOT, f"operator/execution/{row['sequence']:02}.json")
        cp = result["evidence"]["public_usage_checkpoints"]
        costs = result["disposition"]["costs"]
        for key in ("started_subjects", "started_analyses", "started_checkers"):
            require(count[key] == costs[key] == cp[key], "missing charge")
        for key in ("wall", "cpu"):
            require(count[key] <= cp["research_" + key + "_seconds"] + 1e-6, "time")
        total.update(count)
    comparisons = 0
    for row, name, side, _ in cells(plan):
        ref = row["run_ref"]
        original = OFFLINE / "hc" / ref / "campaign/public_research/observation-000001"
        retained = OUTPUT / f"{ref}-{name}-{side}/records/observation-000001"
        for key in ("runner", "checker"):
            require(tree(original, key) == tree(retained, key), "program mismatch")
        comparisons += 1
    require(comparisons == 56 and len(plan) == 8, "coverage")
    return {
        "usage": total,
        "delivered_history": origins,
        "replay_program_pairs": comparisons,
        "slot-06": abandoned_attempt(),
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
