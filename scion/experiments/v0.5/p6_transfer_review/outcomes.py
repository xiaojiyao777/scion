"""Join formal destinations and already completed public pairs only after both ballots."""

import json
from collections import Counter, defaultdict

from packets import REVIEW, allocation
from pilot_plan import ROOT
from reconcile import reconcile
from tools.p6_loop_evidence import read, require


def objective(x):
    if "total_distance" in x:
        return (x["fleet_violation"], x["total_distance"])
    return (x["subcategory_splits"], x["total_cost"])


def outcomes():
    aligned = reconcile()
    runs = allocation()
    pairs = read(REVIEW, "replay/summary.json")["records"]
    blocks = defaultdict(dict)
    allocation_costs = defaultdict(Counter)
    screening = Counter()
    results = {}
    arm_comparisons = defaultdict(Counter)
    groups = defaultdict(dict)
    for label, (row, disposition) in runs.items():
        ref = row["run_ref"]
        run = read(ROOT, "runs/" + ref + "/campaign_summary.json")
        formal = run["steps"][-1].get("protocol_result")
        arm = row["role"]
        this = [p for p in pairs.values() if p["slot"] == ref]
        result = {
            "review": label,
            "formal": "not_entered",
            "research": aligned["rows"][label]["votes"],
        }
        for key in (
            "physical_calls",
            "input_tokens",
            "output_tokens",
            "outer_wall_seconds",
        ):
            allocation_costs[arm][key] += disposition["costs"][key]
        if formal:
            require(
                formal["stage"] == "screening" and formal["failed_pairs"] == 0, "screen"
            )
            result.update(
                formal=formal["gate_outcome"],
                decision=run["steps"][-1]["decision"],
                wins_ties_losses=[
                    formal["screening_pair_" + n] for n in ("wins", "ties", "losses")
                ],
            )
            screening[result["formal"]] += 1
            targets = {
                (pos, i) for pos in range(1, 2 if arm == "prior" else 5) for i in (1, 2)
            }
            require(
                len(this) == len(targets)
                and {(p["position"], p["repeat"]) for p in this} == targets,
                "missing review pairs",
            )
            for p in this:
                arm_comparisons[arm][p["comparison"]] += 1
                if arm != "prior":
                    blocks[(p["block"], p["case"], p["repeat"])][arm] = objective(
                        p["candidate"]["objective"]
                    )
        else:
            require(
                not this and disposition["disposition"] == "research_concluded",
                "unexpected public comparison",
            )
        results[ref] = result
        groups[row["pair"]][arm] = ref
    differences = defaultdict(Counter)
    for (block, case, rep), arms in blocks.items():
        require(set(arms) == {"with", "empty"}, "unmatched arms")
        a, b = arms["with"], arms["empty"]
        differences[block]["better" if a < b else "worse" if b < a else "equal"] += 1
    return {
        "formal": screening,
        "slots": results,
        "research_usage": allocation_costs,
        "groups": groups,
        "vs_baseline": arm_comparisons,
        "with_vs_empty_exploratory": differences,
    }


if __name__ == "__main__":
    print(json.dumps(outcomes(), indent=2, sort_keys=True))
