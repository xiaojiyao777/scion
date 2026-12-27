"""Read back the frozen allocation, originals, physical counts and unedited output."""

import json
import subprocess
from collections import Counter
from pathlib import Path

import custody
from evidence import projected
from freeze import designs
from limits import check_slot, tally
from packets import allocation
from pilot_plan import REPO, ROOT
from tools.p6_loop_evidence import read, require, same, tree


def audit():
    op = ROOT / "operator"
    logs = op / "execution"
    end = read(logs, "batch-terminal.json")
    health = read(logs, "health.json")
    names = read(ROOT, "private/mapping.json")["review_order"]
    require(names == [r["run_ref"] for r, d in allocation().values()], "labels")
    program = tree(op, "program")
    # The launcher saved its complete program before any model call.
    # Later maintenance of the working checkout does not change that snapshot.
    source = "7b8787d2e81ed29b9d64c5e891277bd5685c301b:scion/experiments/v0.5/p6_transfer_live"
    names = subprocess.check_output(
        ["git", "ls-tree", "--name-only", source], cwd=REPO, text=True
    ).splitlines()
    expected = {
        name: subprocess.check_output(["git", "show", source + "/" + name], cwd=REPO)
        for name in names
        if name.endswith((".py", ".sh"))
    }
    require(program == expected, "launch program drift")
    require(tree(ROOT, "private/design") == designs(), "study")
    original = read(ROOT, "private/preparation.json")
    require(
        same(projected(ROOT, "pilot"), original["study"]), "source or public exposures"
    )
    official = custody.audit_pilot(ROOT)
    require(
        not official["issues"]
        and all(
            not s["issues"] and not s["failed_ordinals"] for s in official["slots"]
        ),
        "native records",
    )
    totals = Counter()
    rows = read(ROOT, "run-plan.json")["sequential_runs"]
    ds = read(logs, "results.json")["dispositions"]
    for r, d in zip(rows, ds, strict=True):
        saved = read(logs, f"{r['sequence']:02}.json")
        record, proof, _, fault = check_slot(
            r, saved["exit_code"], d["costs"]["outer_wall_seconds"]
        )
        require(
            not fault and same(record, d) and same(proof, saved["evidence"]),
            "accounting",
        )
        work = Path(r["campaign_dir"])
        for ref, n in saved["retention"]["copies"].items():
            base = tree(work, ref)
            require(
                len(base) == n
                and base == tree(Path(r["operator_source_retention_root"]), ref),
                "source copy",
            )
        raw = saved["observed_workspaces"]
        count = official["slots"][r["sequence"] - 1]["counts"]["records"]
        totals["records"] += count
        require(count == raw["requests"], "formal count")
        for key, info in raw["copies"].items():
            require(
                Path(info["original"]) == work / "candidate_workspaces" / key,
                "original path",
            )
            require(
                Path(info["copy"]) == op / "observed-workspaces" / r["run_ref"] / key,
                "private copy",
            )
            require(
                tree(work, "candidate_workspaces/" + key)
                == tree(op / "observed-workspaces" / r["run_ref"], key),
                "observed workspace",
            )
            for action in info["requests"]:
                require(
                    read(work, "formal_execution/" + action + "/request.json")[
                        "workspace"
                    ]
                    == info["original"],
                    "early binding",
                )
            totals["observed_candidates"] += 1
        for trace in record["trace_refs"]:
            t = read(work, Path(trace).relative_to(work))
            require(t["model"] == "gpt-6.2-sol" and t["attempt_index"] == 0, "route")
            totals["ok" if t["ok"] else "failed"] += 1
        require(
            len(record["trace_refs"]) == d["costs"]["physical_calls"], "trace count"
        )
    recomputed = tally(ds, health, end["elapsed_seconds"])
    require(all(same(end[k], v) for k, v in recomputed.items()), "batch tally")
    return {
        "status": end["status"],
        "dispositions": end["dispositions"],
        "totals": dict(totals),
        "charges": end["costs"],
        "ceilings": end["generation_upper_bound"],
        "custody": official["custody"],
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
