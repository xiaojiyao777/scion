"""Evaluator-only minimal VNS tracing and independent replay of stable pool selection."""

from __future__ import annotations


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replace_once(source, old, new):
    require(source.count(old) == 1, f"source changed at {old!r}")
    return source.replace(old, new)


def instrument(source):
    """Observe actual comparisons without calling any operator, oracle or RNG again."""
    anchors = [
        (
            "    no_improve_count = 0\n\n    for iteration",
            """    no_improve_count = 0
    import json

    def layout(sol):
        return sorted([v.vehicle_type, v.region, sorted(v.order_ids)]
                      for v in sol.vehicles.values() if v.order_ids)

    tape = {"initial": best_obj.as_tuple(), "layout": layout(pool.best()),
            "rounds": [], "stop": "cap"}

    for iteration""",
        ),
        (
            "        if time_exhausted():\n            break",
            """        if time_exhausted():
            tape["stop"] = "deadline"
            break""",
        ),
        (
            "        for sol in current_pool:",
            """        proposals = []
        for sol in current_pool:""",
        ),
        (
            "            if time_exhausted():\n                break",
            """            if time_exhausted():
                tape["stop"] = "deadline"
                break""",
        ),
        (
            "        if new_solutions:",
            """            score = candidate.objective.as_tuple() if result.is_feasible else None
            birth = layout(candidate) if score and score < best_obj.as_tuple() else None
            proposals.append([type(op).__name__, score, birth])

        if new_solutions:""",
        ),
        (
            "        if on_iteration:",
            """        tape["rounds"].append({"proposals": proposals,
                               "objective": current_obj.as_tuple(), "layout": layout(current_best)})
        if on_iteration:""",
        ),
        (
            "        if no_improve_count >= cfg.no_improve_limit:\n            break",
            """        tape["rounds"][-1]["stale"] = no_improve_count
        if no_improve_count >= cfg.no_improve_limit:
            tape["stop"] = "stagnation"
            break""",
        ),
        (
            "    return best\n",
            """    print(json.dumps(tape, separators=(",", ":")))
    return best
""",
        ),
    ]
    for old, new in anchors:
        source = replace_once(source, old, new)
    compile(source, "vns.py", "exec")
    return source


def replay(tape, *, cap, limit, width, names, final, layout):
    """Old solutions precede proposals. Only a strict improvement changes the first."""
    rows = tape["rounds"]
    require(0 < len(rows) <= cap and tape["stop"] != "deadline", "incomplete rounds")
    best = tape["initial"]
    chosen = tape["layout"]
    updates = []
    stale = 0
    for n, row in enumerate(rows, 1):
        require(stale < limit, "ran after stagnation")
        proposals = row["proposals"]
        require(len(proposals) == width, "partial round")
        for op, value, _ in proposals:
            require(op in names, "unregistered operation")
            require(value is None or (len(value) == 3 and value[2] == 0), "invalid objective")
        winner = min([best, *(score for _, score, _ in proposals if score is not None)])
        require(winner == row["objective"], "best inconsistent with proposals")
        if winner < best:
            ties = [[i, op] for i, (op, score, _) in enumerate(proposals, 1) if score == winner]
            require(proposals[ties[0][0] - 1][2] == row["layout"], "retained candidate differs")
            updates.append(
                {
                    "round": n,
                    "position": ties[0][0],
                    "operation": ties[0][1],
                    "ties": ties,
                    "from": best,
                    "to": winner,
                    "layout": row["layout"],
                }
            )
            best, chosen, stale = winner, row["layout"], 0
        else:
            require(chosen == row["layout"], "unstable tie")
            stale += 1
        require(stale == row["stale"], "stagnation count")
    reason = "stagnation" if stale == limit else "cap"
    require(reason == tape["stop"] and (stale == limit or len(rows) == cap), "stop mismatch")
    require(best[:2] == final and chosen == layout, "final solution mismatch")
    return {"rounds": len(rows), "stop": reason, "updates": updates}
