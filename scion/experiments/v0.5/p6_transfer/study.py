"""Prepare an isolated P6 transfer diagnostic. No provider imports or generation here."""

import io
import json
import random
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
STUDIES = Path("/home/clawd/research/scion-experiments")
ROOT = STUDIES / "v05-p6-transfer-sol62-20261213"
P5 = STUDIES / "v05-p5-e2-role-completion-20261203"
P6 = STUDIES / "v05-p6-formal-replication-sol62-20261208"
SOURCE = ROOT / "source"
REV = "06893f4e3a47ce75ca2157b1c83dab598dc706c5"
MODEL = "gpt-6.2-sol"
SEED = 20261213
SOURCES = ("scion/scion", "surrogate", "scion/tools/p6_shared_proxy.py")
TREES = {"cvrp": "scion/scion/problems/cvrp", "warehouse": "surrogate"}
FIXTURES = {"cvrp": "data/tiny_development.json", "warehouse": "data/instance_development.json"}
BUDGET = {
    "physical_calls": 96,
    "outer_wall_seconds": 3600,
    "formal_evaluated_rounds": 0,
    "public_wall_seconds": 900,
    "public_cpu_seconds": 600,
    "public_storage_bytes": 1024**3,
    "public_subject_runs": 48,
    "public_analysis_runs": 48,
    "public_checker_runs": 48,
}


def read(p):
    return json.loads(p.read_bytes())


def save(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x") as s:
        json.dump(data, s, indent=2, ensure_ascii=False, allow_nan=False)
        s.write("\n")


def files(p):
    by_name = {}
    for f in p.rglob("*"):
        if f.is_symlink():
            raise ValueError(f"Unexpected symlink: {f}")
        if f.is_file():
            by_name[f.relative_to(p)] = f.read_bytes()
    return by_name


def cases():
    import cvrp
    import warehouse

    rows = {}
    for problem, module in [("cvrp", cvrp), ("warehouse", warehouse)]:
        pair = module.cases()
        assert len(pair) == 2 and {c["condition"] for c in pair} == {"retain", "revise"}
        for c in pair:
            assert c["current"] != c["prior"] and c["id"] not in rows
            rows[c["id"]] = dict(c, problem=problem)
    assert set(rows) == {"cv1", "cv2", "wh1", "wh2"}
    return rows


def fixture(c, stage):
    return ROOT / "fixtures" / c["id"] / stage


def old(c):
    return ROOT / "prior" / c["id"] / "public_research/continuity"


def make_row(c, seq, imported, stage="current"):
    problem = c["problem"]
    template = next(
        r
        for r in read(P5 / "run-plan.json")["sequential_runs"]
        if r["problem"] == problem and r["kind"] == "open"
    )
    env = {k: v.replace(str(P5), str(ROOT)) for k, v in template["environment"].items()}
    env.update(SCION_MODEL=MODEL, TMPDIR=str(ROOT / "tmp"))
    run_id = f"slot-{seq:02d}"
    loc = fixture(c, stage)
    inputs = ROOT / "inputs"
    campaign = ROOT / "runs" / run_id
    argv = [
        sys.executable,
        "-B",
        "-m",
        "scion.cli.main",
        "run",
        "--problem",
        str(loc / "problem-v1.yaml"),
        "--source-tree",
        str(loc / "tree"),
        "--protocol",
        str(inputs / problem / "open-protocol.yaml"),
        "--split",
        str(inputs / problem / "split.yaml"),
        "--seeds",
        str(inputs / problem / "seeds.yaml"),
        "--research-input",
        str(loc / "question.json"),
        "--code-research-limits",
        str(inputs / "limits.json"),
        "--public-research",
        str(inputs / "public.json"),
        "--run-intent",
        "investigation",
        "--formal-stage-limit",
        "0",
        "--time-limit-sec",
        "5",
        "--provider-call-cap",
        "96",
        "--provider-transient-retries",
        "0",
        "--outer-hardwall-sec",
        "3600",
        "--campaign-dir",
        str(campaign),
    ]
    if imported:
        argv.extend(["--research-materials", str(old(c))])
    argv.append("--stop-on-proxy-unavailable")
    return {
        "sequence": seq,
        "run_ref": run_id,
        "problem": problem,
        "pair": c["id"],
        "condition": c["condition"],
        "imported": imported,
        "arm": "C",
        "budget": BUDGET,
        "cwd": str(SOURCE),
        "campaign_dir": str(campaign),
        "initial_tree_ref": str(loc / "tree"),
        "operator_source_retention_root": str(ROOT / "operator/source-retention" / run_id),
        "argv": argv,
        "environment": env,
    }


def plan():
    draws = random.Random(SEED)
    by_id = cases()
    order = sorted(by_id)
    draws.shuffle(order)
    rows = []
    for k in order:
        first = bool(draws.getrandbits(1))
        for imported in (first, not first):
            rows.append(make_row(by_id[k], len(rows) + 1, imported))
    policy = read(P6 / "run-plan.json")["model_policy"]
    assert policy["requested"] == MODEL and policy["reasoning"] == "high"
    return {
        "study": ROOT.name,
        "scope": "paired transfer diagnostic only, no formal E3 or E4",
        "framework_git_revision": REV,
        "order_seed": SEED,
        "model_policy": policy,
        "ceiling": {k: v * 8 for k, v in BUDGET.items()},
        "sequential_runs": rows,
    }


def archive():
    raw = subprocess.check_output(
        ["git", "archive", REV, "--", *SOURCES], cwd="/home/clawd/research/or-autoresearch-agent"
    )
    return tarfile.open(fileobj=io.BytesIO(raw))


def prepare():
    SOURCE.mkdir()
    with archive() as source:
        source.extractall(SOURCE, filter="data")
    (ROOT / "tmp").mkdir()
    (ROOT / "operator").mkdir()
    shutil.copyfile(P5 / "operator/serial_carrier.py", ROOT / "operator/serial_carrier.py")
    inputs = ROOT / "inputs"
    for problem in TREES:
        src = P6 / "inputs" / problem
        target = inputs / problem
        target.mkdir(parents=True)
        shutil.copytree(src / "formal-data", target / "formal-data")
        for name in ["split.yaml", "open-protocol.yaml", "seeds.yaml"]:
            (target / name).write_bytes((src / name).read_bytes().replace(bytes(P6), bytes(ROOT)))
    config = read(P6 / "inputs/research-config/open-C.json")
    config["budget"].update(
        max_subject_runs=48,
        max_analysis_runs=48,
        max_checker_runs=48,
        total_wall_seconds=900,
        total_cpu_seconds=600,
        max_storage_bytes=1024**3,
    )
    save(inputs / "public.json", config)
    shutil.copyfile(
        P5 / "inputs/research-config/open-code-research-limits.json", inputs / "limits.json"
    )


def materialize(c):
    problem = c["problem"]
    for stage in ["prior", "current"]:
        loc = fixture(c, stage)
        tree = loc / "tree"
        shutil.copytree(SOURCE / TREES[problem], tree)
        (tree / FIXTURES[problem]).unlink()
        save(tree / FIXTURES[problem], c[stage])
        spec = (P6 / "inputs" / problem / "problem-v1.yaml").read_text()
        base = P6 / "source" / TREES[problem]
        assert yaml.safe_load(spec)["root_dir"] == str(base)
        (loc / "problem-v1.yaml").write_text(spec.replace(str(base), str(tree)))
        question = (
            c["question"]
            if stage == "current"
            else "这一公开实例在当前求解器上的表现和可复核的适用条件是什么？"
        )
        save(loc / "question.json", {"current_question": question, "observations": []})


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["fixtures"]:
        for case in cases().values():
            materialize(case)
    else:
        raise SystemExit("prepare | fixtures")
