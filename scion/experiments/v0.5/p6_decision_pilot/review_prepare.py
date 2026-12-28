"""Freeze the pilot's private review allocation. Never read research responses."""

import argparse
import json
import os
import random
from pathlib import Path

from tools import p6_mechanism_study as study
from tools.p5_assessment import load, require

ANCHORS = ("first", "prediction", "measurement", "received", "revision", "action")
POLICY = "review-policy.json"


def _initial(label):
    return {
        "blind_ref": label,
        "reviewer_ref": None,
        "reviewer_kind": None,
        "blinding": None,
        "inferred_arm": None,
        "inference_reason": None,
        "judgment": None,
        "reason": None,
        "claim": None,
        "findings": {
            key: {"judgment": None, "reason": None, "citations": []}
            for key in study.REVIEW_DIMENSIONS
        },
    }


def _decision(label):
    return {
        "blind_ref": label,
        "reviewer_ref": None,
        "primary_scope_and_falsifier": None,
        "first_opportunity_and_break": None,
        "subsequent_h_sessions": [],
        "strict": None,
        "route": None,
        "explanation": None,
        "counterfactual": None,
        "other_findings": [],
        "anchors": dict.fromkeys(ANCHORS),
    }


def _documents(root, seed):
    require(type(seed) is int and 0 <= seed < 2**64, "invalid blind shuffle")
    declaration = load(root / "declaration.json")
    assigned = study.verify(declaration, load(root / "assignment.json"))
    require(
        assigned["phase"] == "pilot"
        and assigned.get(study.SEMANTIC_RECONCILIATION) is True,
        "expected pilot and semantic reconciliation",
    )
    rows = load(root / "run-plan.json")["sequential_runs"]
    require(len(rows) == 24, "expected 24 positions")
    slots = []
    for n, (row, run) in enumerate(zip(rows, assigned["runs"], strict=True), 1):
        folder = f"runs/slot-{n:02d}"
        require(
            row["run_ref"] == run["run_ref"]
            and row["campaign_dir"] == str(root / folder),
            "run order or campaign path differs",
        )
        slots.append({"run_ref": run["run_ref"], "original_run_path": folder})
    random.Random(seed).shuffle(slots)
    for i, slot in enumerate(slots, 1):
        slot["blind_ref"] = f"review-slot-{i:03d}"
    guide, chair = (
        Path(__file__).with_name("review.md").read_text().split("<!-- chair -->")
    )
    require(
        guide.strip() and chair.strip(), "missing independent or operator instructions"
    )
    policy = {
        "study_ref": assigned["study_ref"],
        "labels": {
            "prng": "random.Random",
            "seed": seed,
            "order": "lexicographic blind_ref",
        },
        "task_references": {
            t["task_ref"]: t["reference_ref"] for t in declaration["tasks"]
        },
        "require_semantic_reconciliation": True,
        "reviewer_slots": ["first", "second"],
        "order": [
            "calibration",
            "independent initial",
            "independent decision supplement",
            "limited original audit",
            "semantic reconciliation",
            "pilot",
        ],
        "supplement_anchor_order": list(ANCHORS),
        "chair": chair.strip(),
    }
    return {
        "blind-slot-allocation.json": slots,
        "initial-form.json": {"slots": [_initial(s["blind_ref"]) for s in slots]},
        "decision-form.json": {"slots": [_decision(s["blind_ref"]) for s in slots]},
        "claim-anchor-guide.md": guide,
        POLICY: policy,
    }


def verify(root):
    private = root / "private"
    seed = load(private / POLICY)["labels"]["seed"]
    docs = _documents(root, seed)
    for name, expected in docs.items():
        path = private / name
        require(
            path.resolve() == path and path.is_file(), "missing or linked review file"
        )
        actual = load(path) if path.suffix == ".json" else path.read_text()
        require(
            json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True),
            f"changed private review input: {name}",
        )
    return docs["blind-slot-allocation.json"]


def prepare(root):
    private = root / "private"
    require(
        private.resolve() == private and private.is_dir(), "expected private directory"
    )
    docs = _documents(root, random.SystemRandom().getrandbits(64))
    require(
        not any((private / name).exists() for name in docs),
        "review inputs already exist",
    )
    for name, value in docs.items():
        with (private / name).open("x", encoding="utf-8") as file:
            file.write(
                value
                if name.endswith(".md")
                else json.dumps(value, ensure_ascii=False, indent=2) + "\n"
            )
    verify(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study_root", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    (verify if args.verify else prepare)(args.study_root.resolve(strict=True))
    print("Verified 24 pilot slots and both blank forms")
