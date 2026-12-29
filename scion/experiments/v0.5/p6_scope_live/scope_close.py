"""Read final ledgers and prepare independent initial readings once. No provider."""

import json
import os
import sys
from pathlib import Path

from limits.fixtures import PROBE
from p6_scope_review.packets import review
from scope_batch import native
from scope_plan import BASE, CHECK, ROOT, plan, require, settle, verify
from scope_preflight import SEALED, sources
from tools.p6_loop_evidence import read, same, tree

WORK = BASE / "v05-p6-scope-review-20261229"


def audit(root):
    require(root == ROOT or root.parent == CHECK, "wrong study")
    status = native.snapshot(root)
    require(
        status["status"] in ("complete", "incomplete") and "active" not in status,
        "not terminal",
    )
    log = root / "operator/execution"
    end = read(log, "batch-terminal.json")
    rows = read(log, "results.json")["dispositions"]
    schedule = plan(root)
    verify(root)
    if root == ROOT:
        require(
            same(schedule, read(SEALED, "preparation.json")["schedule"])
            and tree(SEALED, "source") == sources(),
            "different frozen study",
        )
        probe = None
        if (log / "probe-started.json").is_file():
            probe = read(log, "health.json") if (log / "health.json").is_file() else {}
        if end["started"]:
            require(
                status["route"] and status["probe"], "missing successful supply checks"
            )
    else:
        require(read(root, "scripted.json")["real_requests"] == 0, "not scripted")
        probe = PROBE
    computed = settle.tally(rows, probe, end["elapsed_seconds"], end["stop_reason"])
    require(
        same(
            computed,
            {
                k: v
                for k, v in end.items()
                if k not in {"signal", "finished_utc", "error_type"}
            },
        ),
        "terminal disagreement",
    )
    checked = []
    for row, d in zip(schedule["sequential_runs"], rows, strict=True):
        position = row["sequence"]
        if position > end["started"]:
            require(same(d, settle.no_run(row, end["stop_reason"])), "unexpected unrun")
            continue
        logged = read(log, f"{position:02}.json")
        require(same(d, logged["disposition"]), "different slot disposition")
        if d["evidence_status"] != "usable":
            require(
                position == end["started"] and end["status"] == "incomplete",
                "unaccounted stop",
            )
            continue
        again, evidence, metrics, stop = settle.check_slot(
            row, logged["exit_code"], d["costs"]["outer_wall_seconds"]
        )
        require(
            not stop and same(again, d) and same(evidence, logged["evidence"]),
            "slot ledger disagreement",
        )
        p = native.allocation(root, row)
        p.disposition = d
        native._account(p, row, evidence, metrics)
        retained = logged["retention"]
        require(
            not retained["issues"] and not logged["observed_workspaces"]["issues"],
            "retention",
        )
        report = {
            "visible_turns": {"hypothesis": 0, "code": 0},
            "copies": retained["copies"],
            "p4_trees": 0,
        }
        for folder, count in report["copies"].items():
            original = native.retention._tree(native.child(p.output, folder))
            stored = native.retention._tree(
                native.child(Path(row["operator_source_retention_root"]), folder)
            )
            require(
                len(original) == count and original == stored, "different source copy"
            )
        native.retention._sources(p, metrics, report)
        native._visibility(p, row, native._config(p, row), report)
        require(
            all(same(v, retained[k]) for k, v in report.items()), "different access"
        )
        checked.append(row["run_ref"])
    return {
        "verified": checked,
        "terminal": end["status"],
        "stop": end["stop_reason"],
        "dispositions": end["dispositions"],
        "generation_upper_bound": end["generation_upper_bound"],
    }


if __name__ == "__main__":
    os.umask(0o077)
    require(
        sys.argv[1:] in (["--status"], ["--audit"], ["--initial"]), "invalid action"
    )
    if sys.argv[1] == "--status":
        print(json.dumps(native.snapshot(ROOT), indent=2))
    else:
        print(json.dumps(audit(ROOT), indent=2))
        if sys.argv[1] == "--initial":
            review("initial", ROOT, WORK)
