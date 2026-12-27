"""Read the immutable plan, cost envelopes, physical evidence and all unused positions."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from capture import _tree
from freeze_inquiry import REHEARSAL, designs, projected, reread
from inquiry_plan import ROOT, plan, require
from limits.fixtures import PROBE
from review_inquiry import allocation
from stop_policy import check_slot, no_run, tally
from tools.p6_loop_evidence import read, same, tree


def observed(root, row, report):
    campaign = Path(row["campaign_dir"])
    attempts = sorted((campaign / "formal_execution").glob("execution-*"))
    require(
        not report["issues"] and len(attempts) == report["requests"], "formal inventory"
    )
    copies = root / "operator/observed-workspaces" / row["run_ref"]
    workspaces = defaultdict(list)
    for path in attempts:
        folder = Path(read(path, "request.json")["workspace"])
        if folder == campaign / "champions/champion_v1":
            continue
        require(folder.parent == campaign / "candidate_workspaces", "unexpected source")
        workspaces[folder.name].append(path.name)
    require(
        {p.name for p in copies.glob("*")}
        == workspaces.keys()
        == report["copies"].keys(),
        "capture set",
    )
    missing = 0
    for name, requests in workspaces.items():
        saved = report["copies"][name]
        copy = copies / name
        src = campaign / "candidate_workspaces" / name
        data = _tree(copy)
        files = [v for v in data.values() if v is not None]
        require(
            saved["requests"] == requests
            and saved["copy_matches"]
            and saved["original_present"] == src.exists()
            and (saved["copy"], saved["original"]) == (str(copy), str(src))
            and (len(files), sum(map(len, files))) == (saved["files"], saved["bytes"]),
            "captured version",
        )
        if src.exists():
            require(data == _tree(src), "changed version")
        else:
            missing += 1
    return len(workspaces), missing


def audit(root):
    terminal, assigned = allocation(root)
    logs = root / "operator/execution"
    ds = read(logs, "results.json")["dispositions"]
    if root == ROOT:
        prep = read(root, "private/preparation.json")
        require(same(projected(root, "pilot"), prep["study"]), "allocation changed")
        require(tree(root, "private/design") == designs(), "frozen design changed")
        if (logs / "health.json").is_file():
            probe = read(logs, "health.json")
        else:
            probe = {} if (logs / "probe-started.json").exists() else None
    else:
        require(
            root == REHEARSAL and read(root, "scripted.json")["real_requests"] == 0,
            "rehearsal",
        )
        probe = PROBE
    expected = tally(ds, probe, terminal["elapsed_seconds"], terminal["stop_reason"])
    require(same(expected, {k: terminal[k] for k in expected}), "terminal costs")
    counts = Counter()
    issues = {}
    for row, disposition in zip(plan(root)["sequential_runs"], ds, strict=True):
        ref = row["run_ref"]
        log = f"{row['sequence']:02}.json"
        if disposition["disposition"] == "not_run":
            require(
                same(disposition, no_run(row, terminal["stop_reason"]))
                and not Path(row["campaign_dir"]).exists()
                and not (logs / log).exists(),
                "unrun",
            )
            counts["not_run"] += 1
            continue
        item = read(logs, log)
        if disposition.get("batch_stop") or item["retention"].get("issues"):
            issues[ref] = {
                "stop": disposition.get("batch_stop"),
                "retention": item["retention"].get("issues"),
                "cost_gaps": disposition.get("missing_costs"),
            }
            continue
        record, evidence, metrics, stop = check_slot(
            row, item["exit_code"], disposition["costs"]["outer_wall_seconds"]
        )
        require(
            not stop and same(disposition, record) and same(evidence, item["evidence"]),
            ref + " costs",
        )
        report = reread(root, row, item, record, evidence, metrics)
        copies, absent = observed(root, row, item["observed_workspaces"])
        counts.update(
            {
                "verified": 1,
                "candidate_copies": copies,
                "deleted_originals": absent,
                "imports": int(row["imported"]),
                "imported_refs": report["imported_refs"],
                "visible_turns": sum(report["visible_turns"].values()),
                "p4_trees": report["p4_trees"],
                "formal_requests": item["observed_workspaces"]["requests"],
            }
        )
    require(
        counts["verified"] + counts["not_run"] + len(issues) == len(assigned) == 16,
        "coverage",
    )
    return {
        "scripted": root == REHEARSAL,
        "terminal": terminal,
        "observed": dict(counts),
        "unresolved": issues,
    }


if __name__ == "__main__":
    require(
        sys.argv[1:] in (["--rehearsal"], ["--study"]), "choose one completed queue"
    )
    print(
        json.dumps(audit(REHEARSAL if sys.argv[1] == "--rehearsal" else ROOT), indent=2)
    )
