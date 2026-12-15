"""Reconstruct the last pre-polish incumbent from the two actual screened CVRP schedulers."""

import json
from collections import Counter
from pathlib import Path

from packets import study
from tools.p6_material_reuse import require


def incumbent(record):
    require(
        record["solver_algorithm_active"] and record["solver_algorithm_solution_valid"],
        "inactive solver",
    )
    progress = record["solver_algorithm_solution_progress"]
    events = record["solver_algorithm_alns_iteration_trace"]
    require(
        len(events) == record["solver_algorithm_search_iterations"],
        "incomplete ALNS trace",
    )
    start = progress["initial_total_distance"]
    best = start
    for i, event in enumerate(events, 1):
        require(
            event["iteration"] == i
            and event["best_improved"] == (event["acceptance_reason"] == "new_best"),
            "iteration",
        )
        if event["best_improved"]:
            value = event["candidate_after_polish_distance"]
            require(event["accepted"] and value < best, "invalid incumbent")
            best = value
    final = progress["final_total_distance"]
    require(
        final == record["solver_algorithm_total_distance"] and final <= best,
        "final mismatch",
    )
    return {
        "initial": start,
        "iterations": len(events),
        "before_tail": best,
        "final": final,
        "tail_reduction": best - final,
    }


def audit(h):
    result = {}
    sealed = h.read(h.PRIVATE / "review/packets/formal-audit.json")
    for slot, call in [
        ("slot-01", "_polish_full_triples"),
        ("slot-02", "_three_route_polish"),
    ]:
        base = h.ROOT / "runs" / slot
        (attempt,) = [a for a in sealed[slot]["attempts"] if a["stage"]]
        raw = h.read(base / attempt["stage"]["metrics"])
        require(
            raw["valid_pairs"] == raw["total_pairs"] == len(raw["pairs"]) == 20,
            "coverage",
        )
        tree = base / attempt["screened_tree"]
        require(attempt["history_patch_matches_screened_files"], "screened code")
        scheduler = Path("policies/baseline_modules/scheduler.py")
        text = (tree / scheduler).read_text()
        base_text = (base / "champions/champion_v1" / scheduler).read_text()
        require(
            text[: text.rindex("repair_weights.update()")]
            == base_text[: base_text.rindex("repair_weights.update()")]
            and text.rindex("repair_weights.update()")
            < text.index(call + "(best,")
            < text.index("best.stop_reason", text.rindex("repair_weights.update()")),
            "unreviewed scheduler or exit",
        )
        rows = []
        for p in raw["pairs"]:
            a = incumbent(p["champion_runtime"])
            b = incumbent(p["candidate_runtime"])
            require(
                a["tail_reduction"] == 0
                and p["metric_deltas"]["fleet_violation"] == 0
                and a["final"] - b["final"] == p["metric_deltas"]["total_distance"],
                "pair",
            )
            rows.append(
                {
                    "case": Path(p["case"]).name,
                    "seed": p["seed"],
                    "comparator": a,
                    "candidate": b,
                    "comparison": p["comparison"],
                }
            )
        result[slot] = {
            "pairs": dict(Counter(p["comparison"] for p in rows)),
            "cases": dict(Counter(c["comparison"] for c in raw["case_level_results"])),
            "improving_tails": sum(p["candidate"]["tail_reduction"] > 0 for p in rows),
            "rows": rows,
        }
    return result


if __name__ == "__main__":
    with study() as h:
        print(json.dumps(audit(h), indent=2))
