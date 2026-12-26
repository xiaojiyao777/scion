"""Recompute the frozen diagnostic contrasts from two independent post-review forms."""

import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

from loop_study import ROOT
from tools.p6_loop_evidence import read, require

RECORDS = ROOT.parent / "v05-p6-loop-review-20261226/records"
ITEMS = "DVREITJ"
CONDITIONS = "ABCD"


def bounds(left, right, aligned):
    choices = {"yes", "no", "unknown", "not_applicable", "not_run"}
    require(left in choices and right in choices, "unknown verdict")
    if left == right == "yes" and aligned:
        return (1, 1)
    if left == right and left in ("no", "not_applicable"):
        return (0, 0)
    return (0, 1)


def contrasts(grid):
    require(
        set(grid) == {"cv", "wh"}
        and all(set(row) == set(CONDITIONS) for row in grid.values()),
        "partial grid",
    )
    results = {}
    for before, after in pairwise(CONDITIONS):
        pairs = {}
        for problem, row in grid.items():
            x, y = row[before], row[after]
            pairs[problem] = (y[0] - x[0], y[0] - x[1], y[1] - x[0])
        results[after + "-" + before] = {
            "by_problem": pairs,
            "directions": dict(Counter(row[0] for row in pairs.values())),
            "estimate_low_high": [
                sum(col) / 2 for col in zip(*pairs.values(), strict=True)
            ],
        }
    return results


def report():
    for phase in ("initial", "final"):
        require((RECORDS / phase / "sealed-utc").is_file(), "unsealed")
    mapping = read(ROOT, "private/review/map.json")
    assigned = read(ROOT, "run-plan.json")["sequential_runs"]
    require(
        len(mapping) == len(assigned) == 8
        and sorted(mapping.values()) == [row["run_ref"] for row in assigned],
        "wrong mapping",
    )
    forms = {}
    for who in ("north", "south"):
        for phase in ("initial", "final"):
            votes = read(RECORDS, phase + "/" + who + "-verdict.json")
            require(
                set(votes) == set(mapping)
                and all(set(r) == set(ITEMS) for r in votes.values()),
                "partial reviews",
            )
            forms[who, phase] = {mapping[k]: v for k, v in votes.items()}
    # This list is supplied by the host after comparing the actual citations and meanings.
    witnesses = read(Path(__file__).parent, "aligned.json")
    require(set(witnesses) == set(mapping.values()), "missing reconciliation")
    out = {}
    changes = Counter()
    matrix = {k: {"cv": {}, "wh": {}} for k in ITEMS}
    for row in assigned:
        ref = row["run_ref"]
        a, b = [forms[who, "final"][ref] for who in ("north", "south")]
        aligned = witnesses[ref]
        require(
            set(aligned) <= {k for k in ITEMS if a[k] == b[k] == "yes"}
            and all(isinstance(v, str) and v.strip() for v in aligned.values()),
            "invalid alignment",
        )
        for who in ("north", "south"):
            for k in ITEMS:
                x, y = [forms[who, phase][ref][k] for phase in ("initial", "final")]
                bounds(x, y, False)
                if x != y:
                    changes[who + " " + k + " " + x + "->" + y] += 1
        out[ref] = {}
        for k in ITEMS:
            value = bounds(a[k], b[k], k in aligned)
            matrix[k][row["pair"]][row["arm"]] = value
            out[ref][k] = [a[k], b[k], value]
    return {
        "votes": out,
        "changes": changes,
        "bounds": {
            k: [sum(col) for col in zip(*(r[k][2] for r in out.values()), strict=True)]
            for k in ITEMS
        },
        "contrasts": {k: contrasts(matrix[k]) for k in "DV"},
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
