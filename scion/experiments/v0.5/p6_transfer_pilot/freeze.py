"""Offline only. Recheck two separate rehearsals before preparing one fresh allocation."""

import json
import os
import re
import subprocess
import sys

from evidence import projected, rehearsal
from limits import storage_stop
from pilot_plan import CHECK, HERE, REPO, REV, ROOT, prepare, require, save
from tools.p6_loop_evidence import read, same, tree

# Repository paths only. Do not include private reviewer data, credentials or earlier runs.
DIRECTORIES = (HERE, HERE.parent / "p7_research_custody")
SCION = REPO / "scion"
REFERENCES = (
    HERE.parent / "p6_loop_live/rubric.md",
    SCION / "design/v0.5/v0.5-p6-transfer-decision.md",
    SCION / "design/v0.5/v0.5-p7-prospective-isolation.md",
    SCION / "design/v0.5/v0.5-p4-material-continuity.md",
    SCION / "tools/p6_loop_evidence.py",
    SCION / "tools/p6_research_loop.py",
    SCION / "tools/p7_synthetic_cases.py",
    SCION / "tools/generate_cvrp_history_matched_cases.py",
)


def designs():
    files = set(REFERENCES)
    for folder in DIRECTORIES:
        files.update(p for p in folder.rglob("*") if p.suffix in {".py", ".sh", ".md"})
    return {str(p.relative_to(REPO)): p.read_bytes() for p in sorted(files)}


def committed(snapshots, revision):
    require(
        type(revision) is str and re.fullmatch("[0-9a-f]{40}", revision),
        "invalid study revision",
    )
    for name, data in snapshots.items():
        require(
            subprocess.check_output(["git", "show", revision + ":" + name], cwd=REPO)
            == data,
            "study sources differ from commit",
        )


def rehearsals():
    closed = rehearsal(CHECK / "dry04", False)
    screened = rehearsal(CHECK / "formal02", True)
    require(
        closed["audited"]["started_subject"]
        == closed["audited"]["started_checker"]
        == 36
        and closed["audited"]["handoff_analysis_inputs"] == 12
        and screened["audited"]["originals"] == 76
        and screened["audited"]["screen_pairs"] == 32,
        "incomplete exercise",
    )
    return closed, screened


def check_preparation(root):
    require(
        root == ROOT
        and not any(
            (root / name).exists() or (root / name).is_symlink()
            for name in ("runs", "operator")
        ),
        "already active",
    )
    original = read(root, "private/preparation.json")
    require(
        original["runtime"] == REV
        and original["stage"] == "prepared"
        and type(original["dispatches"]) is int
        and original["dispatches"] == 0
        and original["pilot_started"] is False
        and original["p7_admission"] is False
        and original["custody"] == "unverified",
        "unexpected status",
    )
    require(same(original["study"], projected(root, "pilot")), "preflight changed")
    snapshots = designs()
    require(tree(root, "private/design") == snapshots, "study files changed")
    committed(snapshots, original["study_commit"])
    closed, screened = rehearsals()
    require(
        same(original["rehearsal"], closed)
        and same(original["formal_rehearsal"], screened),
        "rehearsal mismatch",
    )
    require(not storage_stop(root, "prelaunch"), "insufficient storage")
    return original


def freeze():
    require(not ROOT.exists(), "never replace a prepared or incomplete allocation")
    require(not storage_stop(CHECK, "prelaunch"), "insufficient storage")
    snapshots = designs()
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    committed(snapshots, revision)
    require(
        not subprocess.check_output(
            [
                "git",
                "diff",
                "--name-only",
                REV,
                "--",
                "scion/scion",
                "surrogate",
                "scion/tools/p6_shared_proxy.py",
            ],
            cwd=REPO,
        ),
        "different runtime",
    )
    closed, screened = rehearsals()
    prepare(ROOT, "pilot")
    for name, data in snapshots.items():
        save(ROOT / "private/design" / name, data)
    save(
        ROOT / "private/preparation.json",
        {
            "runtime": REV,
            "study_commit": revision,
            "stage": "prepared",
            "dispatches": 0,
            "study": projected(ROOT, "pilot"),
            "rehearsal": closed,
            "formal_rehearsal": screened,
            "p7_admission": False,
            "custody": "unverified",
            "pilot_started": False,
        },
    )
    return check_preparation(ROOT)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] in (["--prepare"], ["--check"]), "choose --check or --prepare")
    result = freeze() if sys.argv[1] == "--prepare" else check_preparation(ROOT)
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "runtime",
                    "study_commit",
                    "stage",
                    "dispatches",
                    "study",
                    "p7_admission",
                )
            },
            indent=2,
        )
    )
