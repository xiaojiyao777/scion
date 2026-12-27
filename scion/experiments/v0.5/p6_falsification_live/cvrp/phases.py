"""Read-only diagnostic supplement. The analyst's traces do not enter H or C."""

import argparse
import json
from pathlib import Path

from p6_discrimination.exercise import ORDERS
from tools.p6_loop_evidence import measure, read, require, timeline


def diagnostics(root):
    rows = []
    for seq in ORDERS:
        log = timeline(root / ("cv-" + seq) / "campaign")
        require(
            sum(len(t.public_delta) for t in log.turns.values()) == 11,
            "unexpected public results",
        )
        for code, n in zip(seq, (2, 4, 6, 7), strict=True):
            m = measure(log, n)
            ref = m.checker_ref.removesuffix("checker.result")
            require(
                m.receipt == n + 1
                and log.receipt(m.turn, ref + "subject.result") is None,
                "unexpected readback",
            )
            diag = read(log.public, ref + "subject.result")["diagnostics"]
            usage = read(log.public, ref + "record.json")["usage"]
            first = diag["solver_algorithm_objective_probes"][0]
            require(first["name"] == "initial_before_local_search", "missing objective")
            events = diag["solver_algorithm_alns_iteration_trace"]
            change = next((e for e in events if e["best_improved"]), None)
            rows.append(
                {
                    "sequence": seq,
                    "code": code,
                    "turn": n,
                    "checker_received": m.receipt,
                    "initial": first["total_distance"],
                    "after_local": diag["solver_algorithm_solution_progress"][
                        "initial_total_distance"
                    ],
                    "checked": m.objective["total_distance"],
                    "iterations": len(events),
                    "first_improvement": change,
                    "wall": usage["total_wall_seconds"],
                    "cpu": usage["subject"]["cpu_seconds"]
                    + usage["checker"]["cpu_seconds"],
                }
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    root = parser.parse_args().folder.absolute()
    print(
        json.dumps(
            {
                name: diagnostics(root / name)
                for name in ("contrast-01/author", "contrast-01/successor", "lantai-01")
            },
            indent=2,
        )
    )
