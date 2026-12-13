"""Six fresh sessions on two open questions. No provider traffic in this module."""

import io
import json
import os
import random
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRANSFER = HERE.parent / "p6_transfer"
INQUIRY = HERE.parent / "p6_inquiry"
sys.path.extend([str(TRANSFER), str(INQUIRY)])
import study as base

PRIOR = base.STUDIES / "v05-p6-continuation-sol62-20261213"
ROOT = PRIOR.with_name("v05-p6-pursuit-sol62-20261213")
PRIVATE = ROOT / "private"
OP = ROOT / "operator"
EXEC = OP / "execution"
SOURCE = ROOT / "source"
REV = "092d253076b964179b4855667ae0a45023dbeab5"
SEED = 2026121301
ORIGINS = {"cv": "slot-01", "wh": "slot-04"}
read, save, files = base.read, base.save, base.files


def archive():
    data = subprocess.check_output(
        ["git", "archive", REV, "--", *base.SOURCES], cwd=HERE.parents[3]
    )
    return tarfile.open(fileobj=io.BytesIO(data))


def original(key):
    return PRIOR / "runs" / ORIGINS[key] / "public_research/continuity"


def library(key):
    return ROOT / "previous" / key / "continuity"


def inputs():
    expected = {}
    for name, data in files(PRIOR / "inputs").items():
        if name != Path("public.json"):
            expected[name] = data.replace(bytes(PRIOR), bytes(ROOT))
    for grouped in (False, True):
        config = read(PRIOR / "inputs/public.json")
        config.update(link_research_notes=True, group_source_rows=grouped)
        filename = "grouped.json" if grouped else "public.json"
        expected[Path(filename)] = (json.dumps(config, indent=2) + "\n").encode()
    return expected


def prepare():
    ROOT.mkdir(mode=0o700)
    for directory in (PRIVATE, OP, SOURCE, ROOT / "tmp"):
        directory.mkdir()
    with archive() as src:
        src.extractall(SOURCE, filter="data")
    shutil.copyfile(PRIOR / "operator/serial_carrier.py", OP / "serial_carrier.py")
    for name, body in inputs().items():
        dest = ROOT / "inputs" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(body)
    for key in ORIGINS:
        assert not (original(key).parent / "material_failure.json").exists()
        assert (
            read(original(key).parent.parent / "status.json")["run_result"]["stop_reason"]
            == "research_concluded"
        )
        raw = files(original(key))
        shutil.copytree(original(key), library(key))
        assert raw == files(library(key))


def cases():
    from cases import build

    return {
        key: dict(build(key), id=key, problem=problem)
        for key, problem in (("cv", "cvrp"), ("wh", "warehouse"))
    }


def fixture(key):
    return ROOT / "fixtures" / key / "current"


def spec(case):
    return (
        (PRIOR / "fixtures" / case["id"] / "current/problem-v1.yaml")
        .read_bytes()
        .replace(
            bytes(PRIOR / "fixtures" / case["id"] / "current/tree"),
            bytes(fixture(case["id"]) / "tree"),
        )
    )


def stage():
    for k, case in cases().items():
        loc = fixture(k)
        tree = loc / "tree"
        problem = case["problem"]
        shutil.copytree(SOURCE / base.TREES[problem], tree)
        path = tree / base.FIXTURES[problem]
        path.unlink()
        save(path, case["instance"])
        (loc / "problem-v1.yaml").write_bytes(spec(case))
        save(loc / "question.json", {"current_question": case["question"], "observations": []})
        save(PRIVATE / f"{k}-case.json", case)
    rng = random.Random(1740719)
    save(
        PRIVATE / "review/map.json",
        {
            str(i): row["run_ref"]
            for i, row in zip(
                rng.sample(range(100, 1000), 6), plan()["sequential_runs"], strict=True
            )
        },
    )


def make_row(key, role, seq):
    template = next(
        r
        for r in read(PRIOR / "run-plan.json")["sequential_runs"]
        if r["pair"] == key and r["role"] == "empty"
    )
    row = json.loads(
        json.dumps(template)
        .replace(str(PRIOR), str(ROOT))
        .replace(template["run_ref"], f"slot-{seq:02d}")
    )
    row.update(sequence=seq, role=role, imported=role != "empty", previous_library=None)
    if row["imported"]:
        row["previous_library"] = str(library(key))
        row["argv"][-1:-1] = ["--research-materials", str(library(key))]
    if role == "group":
        opts = row["argv"]
        opts[opts.index("--public-research") + 1] = str(ROOT / "inputs/grouped.json")
    return row


def plan():
    rng = random.Random(SEED)
    keys, roles = sorted(ORIGINS), ["empty", "group", "plain"]
    rng.shuffle(keys)
    rng.shuffle(roles)
    rows = []
    for k in keys:
        for role in roles:
            rows.append(make_row(k, role, len(rows) + 1))
        roles.reverse()
    return {
        "study": ROOT.name,
        "scope": "two natural libraries, shared plain comparison within problem, investigation only",
        "framework_git_revision": REV,
        "order_seed": SEED,
        "model_policy": read(PRIOR / "run-plan.json")["model_policy"],
        "ceiling": {k: v * len(rows) for k, v in base.BUDGET.items()},
        "sequential_runs": rows,
    }


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["stage"]:
        stage()
    else:
        raise SystemExit("prepare | stage")
