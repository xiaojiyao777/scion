"""Read-only diagnostics of the two delivery problems. No score or replay."""

import argparse
import json
from pathlib import Path

from tools.p6_loop_evidence import measure, read, require, timeline

from .exercise import ORDERS


def delivery(root):
    """Include the four completed checks before the failed configuration audit."""
    result = {}
    for batch, problems in (
        ("contrast-03", ("cv",)),
        ("contrast-04", ("cv", "wh")),
        ("second-01", ("cv",)),
    ):
        orders = ORDERS[:1] if batch == "contrast-03" else ORDERS
        for problem in problems:
            for order in orders:
                name = f"{batch}/{problem}-{order}"
                log = timeline(root / name / "campaign")
                runs = [measure(log, n) for n in (2, 4, 6, 7)]
                require(
                    len(log.turns) == 8
                    and sum(len(t.public_delta) for t in log.turns.values()) == 11,
                    "unexpected session",
                )
                require(
                    all(r.receipt == r.turn.number + 1 for r in runs), "missing checker"
                )
                require(
                    not any(
                        t.response.get("action") == "read_research" and t.number != 1
                        for t in log.turns.values()
                    ),
                    "unexpected direct read",
                )
                require(
                    all(
                        log.receipt(
                            r.turn,
                            r.checker_ref.removesuffix("checker.result")
                            + "subject.result",
                        )
                        is None
                        for r in runs
                    ),
                    "unexpected subject",
                )
                result[name] = [r.objective for r in runs]
    return result


def pair(root):
    rows = {}
    paths = []
    for order in ORDERS:
        log = timeline(root / ("cv-" + order) / "campaign")
        run = measure(log, (2, 4, 6, 7)[order.index("F")])
        ref = run.checker_ref.removesuffix("checker.result") + "subject.result"
        require(
            run.receipt == run.turn.number + 1 and log.receipt(run.turn, ref) is None,
            "unexpected delivery",
        )
        diag = read(log.public, ref)["diagnostics"]
        first = diag["solver_algorithm_objective_probes"][0]
        require(first["name"] == "initial_before_local_search", "initial probe missing")
        progress = diag["solver_algorithm_solution_progress"]
        events = diag["solver_algorithm_alns_iteration_trace"]
        paths.append([{k: v for k, v in e.items() if "_ms_" not in k} for e in events])
        rows[order] = {
            "construction": first["total_distance"],
            "after_initial_search": progress["initial_total_distance"],
            "iterations": len(events),
            "last_reason": events[-1]["acceptance_reason"],
            "first_improvement": next((e for e in events if e["best_improved"]), None),
            "checked": run.objective["total_distance"],
        }
    rows["common_iterations_before_divergence"] = next(
        (i for i, (a, b) in enumerate(zip(*paths, strict=False)) if a != b),
        min(map(len, paths)),
    )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                "checker_only": delivery(args.folder),
                "delivery_paths": {
                    name: pair(args.folder / name)
                    for name in ("contrast-04", "second-01")
                },
            },
            indent=2,
        )
    )
