"""Describe the two execution periods after the frozen P6 audit. No new grades."""

import json
import sys
from collections import Counter, defaultdict
from math import isclose
from pathlib import Path
from statistics import mean

ARMS = "ABC"
STRATA = ("cvrp/diagnostic", "cvrp/open", "warehouse/diagnostic", "warehouse/open")


def describe(rows):
    """Keep one matched triple per block and weight the four strata equally."""
    groups = defaultdict(dict)
    for row in rows:
        group = groups[row["block_ref"]]
        arm = row["arm"]
        if arm in group or arm not in set(ARMS) or row["stratum"] not in STRATA:
            raise ValueError("unexpected stratum or non-unique treatment")
        group[arm] = row
    cells = {s: [] for s in STRATA}
    for group in groups.values():
        if (
            set(group) != set(ARMS)
            or len({(r["stratum"], r["task_ref"]) for r in group.values()}) != 1
        ):
            raise ValueError("not a matched triple")
        cells[group["A"]["stratum"]].append(group)
    if not all(cells.values()):
        raise ValueError("cannot estimate all four strata")

    def counts(blocks, arm):
        members = [b[arm] for b in blocks]
        return {
            "assigned": len(members),
            "supported": sum(r["Y"] for r in members),
            "unknown": sum(r["missing_for_sensitivity"] for r in members),
        }

    def rate(arm, unknown_as_one=False):
        return mean(
            mean(
                b[arm]["Y"] or int(unknown_as_one and b[arm]["missing_for_sensitivity"])
                for b in blocks
            )
            for blocks in cells.values()
        )

    contrasts = {}
    for left, right in ("BA", "CB"):
        contrasts[f"{left}-{right}"] = {
            "effect": rate(left) - rate(right),
            "sensitivity_bounds": [
                rate(left) - rate(right, True),
                rate(left, True) - rate(right),
            ],
            "paired_signs": dict(
                Counter(b[left]["Y"] - b[right]["Y"] for b in groups.values())
            ),
        }
    return {
        "blocks": len(groups),
        "by_arm": {
            a: dict(**counts(groups.values(), a), equal_strata_rate=rate(a))
            for a in ARMS
        },
        "by_stratum": {s: {a: counts(bs, a) for a in ARMS} for s, bs in cells.items()},
        "contrasts": contrasts,
    }


def report(assignment, first, second, analysis):
    """Fail if the historical interruption or any executed row was lost in projection."""
    planned = assignment["runs"]
    a, b = first["dispositions"], second["dispositions"]
    runs = analysis["runs"]
    if (
        len(planned) != 300
        or len({r["run_ref"] for r in planned}) != 300
        or len(a) != 300
        or len(b) != 135
        or len(runs) != 300
        or first["study_issues"] != ["operator_interrupt"]
        or second["study_issues"]
        or "operator_interrupt" not in analysis["study_issues"]
        or any(
            r["disposition"] != "not_run"
            or r.get("terminal_ref")
            or r.get("trace_refs")
            for r in a[165:]
        )
    ):
        raise ValueError("unexpected segment boundary or interruption record")
    audit = analysis["review_audit"]
    if audit["method"] != "original_byte_audit_and_semantic_reconciliation":
        raise ValueError("requires the native review audit")
    for p, original, executed, row, check in zip(
        planned, a, a[:165] + b, runs, audit["runs"], strict=True
    ):
        if (
            any(row[k] != value for k, value in p.items())
            or original["run_ref"] != row["run_ref"]
            or executed["run_ref"] != row["run_ref"]
            or executed["disposition"] == "not_run"
            or row["actual"] != executed
            or check["run_ref"] != row["run_ref"]
            or any(
                check[k] != row[k] for k in ("Y", "Y_reason", "missing_for_sensitivity")
            )
            or (
                (
                    not check["both_archives_checked"]
                    or row["Y_reason"] == "missing_semantic_reconciliation"
                )
                and (row["Y"] != 0 or row["missing_for_sensitivity"] is not True)
            )
        ):
            raise ValueError("mismatched allocation, execution or reviewed row")
    full = describe(runs)
    for key, summary in full["contrasts"].items():
        native = analysis["contrasts"][key]
        if (
            native["classification"] != "incomplete"
            or not isclose(native["effect"], summary["effect"], abs_tol=1e-12)
            or any(
                not isclose(x, y, abs_tol=1e-12)
                for x, y in zip(
                    native["sensitivity_bounds"],
                    summary["sensitivity_bounds"],
                    strict=True,
                )
            )
        ):
            raise ValueError("inconsistent with native segmented analysis")
    return {
        "scope": "Descriptive period splits only. Original operator interruption retained.",
        "study_issues": analysis["study_issues"],
        "first": describe(runs[:165]),
        "second": describe(runs[165:]),
        "all_assigned": full,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            report(*(json.loads(Path(f).read_bytes()) for f in sys.argv[1:])), indent=2
        )
    )
