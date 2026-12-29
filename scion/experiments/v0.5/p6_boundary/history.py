"""Additional visibility counts on the eight completed historical slots only."""

import argparse
import json
from pathlib import Path

from p6_choice_factorial.packets import REFS
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import path, read, require, same

from .continuity import FIELDS, inventory

STUDY = "v05-p6-choice-factorial-sol62-20261229"
REVISION = "a975c07efa85c0d55997f631c04fedeb546a3c5f"


def audit(root):
    require(root.resolve() == root and root.name == STUDY, "wrong study root")
    plan = read(root, "run-plan.json")
    terminal = read(root, "operator/execution/batch-terminal.json")
    results = read(root, "operator/execution/results.json")["dispositions"]
    runs = plan["sequential_runs"]
    require(
        plan["study"] == STUDY
        and plan["framework_git_revision"] == REVISION
        and [r["run_ref"] for r in runs] == [r["run_ref"] for r in results] == REFS
        and same([r["sequence"] for r in runs], list(range(1, 9)))
        and terminal["status"] == "complete"
        and not terminal["stop_reason"]
        and terminal["started"] == len(REFS)
        and terminal["dispositions"] == {"evaluated": len(REFS)},
        "wrong or unsettled batch",
    )
    rows = []
    for row, result in zip(runs, results, strict=True):
        slot = row["run_ref"]
        folder = path(root, f"runs/{slot}")
        traces = sorted(path(folder, "llm_traces").glob("*.json"))
        require(
            row["campaign_dir"] == str(folder)
            and result["terminal_ref"] == str(folder / "campaign_summary.json")
            and result["disposition"] == "evaluated"
            and result["evidence_status"] == "usable"
            and result["trace_refs"] == list(map(str, traces))
            and result["costs"]["physical_calls"] == len(traces),
            "missing or mismatched evidence",
        )
        log = timeline(folder)
        require(log.at(1).question == row["question"], "wrong initial question")
        rows.append(
            dict(slot=slot, problem=row["problem"], calls=len(traces), **inventory(log))
        )
    calls = sum(r["calls"] for r in rows)
    require(calls == terminal["costs"]["physical_calls"] == 216, "call discrepancy")
    counts = {
        "expected_effect": sum(r["expected_effect"] for r in rows),
        "written": sum(bool(r["notes"]) for r in rows),
        "selected": sum(any(n["selected"] for n in r["notes"]) for r in rows),
        "received": sum(
            any(n["received"] is not None for n in r["notes"]) for r in rows
        ),
        "both_verbatim_in_projection": sum(all(r["projection"].values()) for r in rows),
        "both_verbatim_in_received_note": sum(
            any(
                n["received"] is not None and all(n[k] for k in FIELDS)
                for n in r["notes"]
            )
            for r in rows
        ),
    }
    return {
        "study": STUDY,
        "calls": calls,
        "slots": len(rows),
        "counts": counts,
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(audit(parser.parse_args().root), indent=2))
