"""Isolated six-slot continuation pilot. No production imports or model calls here."""

import os
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRANSFER = HERE.parent / "p6_transfer"
sys.path.insert(1, str(TRANSFER))
import study as base

PREVIOUS = base.ROOT
ROOT = PREVIOUS.with_name("v05-p6-continuation-sol62-20261213")
SOURCE = ROOT / "source"
PRIVATE = ROOT / "private"
OP = ROOT / "operator"
EXEC = OP / "execution"
read, save, files = base.read, base.save, base.files


def cases():
    import cv
    import wh

    items = {c["id"]: c for c in [cv.case(), wh.case()]}
    assert set(items) == {"cv", "wh"}
    for c in items.values():
        assert c["prior"] != c["current"] and c["question"] and c["reference"]
        assert {p["stage"] for p in c["probes"]} == {"prior", "current"}
        assert len(c["probes"]) >= 3
    return items


def fixture(c, stage):
    return ROOT / "fixtures" / c["id"] / stage


def prepare():
    SOURCE.mkdir()
    with base.archive() as archive:
        archive.extractall(SOURCE, filter="data")
    assert files(SOURCE) == files(PREVIOUS / "source")
    (ROOT / "tmp").mkdir()
    OP.mkdir()
    shutil.copyfile(PREVIOUS / "operator/serial_carrier.py", OP / "serial_carrier.py")
    for path, data in files(PREVIOUS / "inputs").items():
        dest = ROOT / "inputs" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(data.replace(bytes(PREVIOUS), bytes(ROOT)))


def stage_case(c):
    for stage in ("prior", "current"):
        loc = fixture(c, stage)
        problem = c["problem"]
        tree = loc / "tree"
        shutil.copytree(SOURCE / base.TREES[problem], tree)
        development = tree / base.FIXTURES[problem]
        development.unlink()
        save(development, c[stage])
        spec = (base.P6 / "inputs" / problem / "problem-v1.yaml").read_bytes()
        with (loc / "problem-v1.yaml").open("xb") as f:
            f.write(spec.replace(bytes(base.P6 / "source" / base.TREES[problem]), bytes(tree)))
        save(loc / "question.json", {"current_question": c["question"], "observations": []})
    save(PRIVATE / f"{c['id']}-case.json", c)


def make_row(c, seq, role, prior_campaign=None):
    stage = "prior" if role == "prior" else "current"
    imported = role == "with"
    # Use the same native investigation flags and per-campaign limits. Relocate paths only.
    template = base.make_row(dict(c, condition=stage), seq, False, stage)
    row = {**template, "role": role, "imported": imported}
    for key in ("cwd", "campaign_dir", "operator_source_retention_root", "initial_tree_ref"):
        row[key] = row[key].replace(str(PREVIOUS), str(ROOT))
    row["argv"] = [v.replace(str(PREVIOUS), str(ROOT)) for v in row["argv"]]
    row["environment"] = {
        k: v.replace(str(PREVIOUS), str(ROOT)) for k, v in row["environment"].items()
    }
    if imported:
        prior = Path(prior_campaign) / "public_research/continuity"
        row["argv"][-1:-1] = ["--research-materials", str(prior)]
        row["previous_library"] = str(prior)
    return row


def plan():
    questions = cases()
    rng = random.Random(base.SEED)
    groups = sorted(questions)
    rng.shuffle(groups)
    first = rng.getrandbits(1)
    rows = []
    for n, key in enumerate(groups):
        c = questions[key]
        previous = make_row(c, len(rows) + 1, "prior")
        rows.append(previous)
        # Balance position of the treatment across the two series.
        for role in ("with", "empty") if n ^ first else ("empty", "with"):
            rows.append(make_row(c, len(rows) + 1, role, previous["campaign_dir"]))
    return {
        "study": ROOT.name,
        "scope": "natural predecessor and two fresh follow-ups per question, zero formal stages",
        "framework_git_revision": base.REV,
        "order_seed": base.SEED,
        "model_policy": read(PREVIOUS / "run-plan.json")["model_policy"],
        "ceiling": {k: v * len(rows) for k, v in base.BUDGET.items()},
        "sequential_runs": rows,
    }


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["fixtures"]:
        for case in cases().values():
            stage_case(case)
    else:
        raise SystemExit("prepare | fixtures")
