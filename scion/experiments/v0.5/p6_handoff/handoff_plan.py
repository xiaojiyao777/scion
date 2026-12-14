"""Fresh P6 pairs, independent of the two closed B investigations."""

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
REPO = HERE.parents[3]
sys.path.extend(
    [str(HERE.parent), str(HERE.parent / "p6_transfer"), str(HERE.parent / "p6_focus_live")]
)
import study as base

ROOT = base.STUDIES / "v05-p6-handoff-sol62-20261214"
PRIOR = base.STUDIES / "v05-p6-focus-b-sol62-20261213"
OFFLINE = base.STUDIES / "v05-p6-handoff-offline-20261214"
OP, PRIVATE, SOURCE = ROOT / "operator", ROOT / "private", ROOT / "source"
EXEC = OP / "execution"
REV = "f86dd4d2b0934cb8475b466d1ba9321614b604c9"
SEED = 2026121401
read, save, files = base.read, base.save, base.files
ORIGINS = {"cv": "slot-03", "wh": "slot-02"}
PROBLEMS = {"cv": "cvrp", "wh": "warehouse"}
ARGS = {"cv": {"time_limit_sec": 0.25}, "wh": {"time_limit_sec": 2, "max_iterations": 150}}
BUDGET = dict(base.BUDGET, physical_calls=144, formal_evaluated_rounds=1)
LOCAL = "materials/000001.input"
PROMPTS = {
    "cv": "这批订单保持车队和载重约束，目标是缩短总路线。主条件为 seed=29，求解入口 time_limit_sec=0.25，指算法预算。",
    "wh": "这批订单按原目标先减少同小类的分车，再降低运输成本。主条件为 seed=29，求解入口 time_limit_sec=2、max_iterations=150，保持原有解池宽度和最多 6,000 次搜索提案。",
}
TASK = (
    "在这个预算下，你能让当前完整求解器做得更好吗？我们希望得到可供正式评价的算法实现，"
    "并了解它相对原算法在相同订单、种子和求解预算下的实际表现，还有哪些条件会让你的判断失效。"
    "研究方向、如何取证和是否提交由你决定。如果证据不足或不值得继续，也可以说明依据并结束研究。"
)


def original(key):
    return PRIOR / "runs" / ORIGINS[key] / "public_research/continuity"


def library(key):
    return ROOT / "previous" / key / "continuity"


def fixture(key):
    return ROOT / "fixtures" / key / "current"


def cases():
    result = {}
    for key, problem in PROBLEMS.items():
        loc = OFFLINE / key
        cfg = read(loc / "spec.json")
        assert cfg["seed"] == 29 and cfg["public_args"] == ARGS[key]
        question = f"{cfg['name']}。{PROMPTS[key]}{TASK}"
        result[key] = {
            "key": key,
            "problem": problem,
            "name": cfg["name"],
            "seed": cfg["seed"],
            "public_args": cfg["public_args"],
            "instance": read(loc / "input.json"),
            "unaddressed": question,
            "question": question + f"\n本题所说的订单是本次公开材料索引中 ref 为 {LOCAL} 的输入。",
        }
    return result


def archive():
    data = subprocess.check_output(["git", "archive", REV, "--", *base.SOURCES], cwd=REPO)
    return tarfile.open(fileobj=io.BytesIO(data))


def inputs():
    return {
        path: raw.replace(bytes(PRIOR), bytes(ROOT))
        for path, raw in files(PRIOR / "inputs").items()
    }


def spec(key):
    return (
        (PRIOR / "fixtures" / key / "current/problem-v1.yaml")
        .read_bytes()
        .replace(bytes(PRIOR), bytes(ROOT))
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
        .replace(template["run_ref"], f"slot-{seq:02}")
    )
    row.update(
        sequence=seq,
        role=role,
        imported=role == "with",
        budget=BUDGET.copy(),
        question=cases()[key]["question"],
    )
    argv = row["argv"]
    argv[argv.index("--provider-call-cap") + 1] = str(BUDGET["physical_calls"])
    argv[argv.index("--formal-stage-limit") + 1] = str(BUDGET["formal_evaluated_rounds"])
    if row["imported"]:
        row["previous_library"] = str(library(key))
        argv[-1:-1] = ["--research-materials", str(library(key))]
    return row


def allocation():
    pairs, roles = list(PROBLEMS), ["empty", "with"]
    rng = random.Random(SEED)
    rng.shuffle(pairs)
    rng.shuffle(roles)
    result = []
    for pair in pairs:
        result.extend((pair, role) for role in roles)
        roles.reverse()
    return result


def plan():
    rows = [make_row(k, role, i) for i, (k, role) in enumerate(allocation(), 1)]
    return {
        "study": ROOT.name,
        "scope": "fresh orders, earlier H research vs empty, open H/C and a single formal stage",
        "framework_git_revision": REV,
        "order_seed": SEED,
        "model_policy": read(PRIOR / "run-plan.json")["model_policy"],
        "ceiling": {k: v * len(rows) for k, v in BUDGET.items()},
        "sequential_runs": rows,
    }


def labels():
    numbers = random.Random(783553).sample(range(100, 1000), 4)
    return {str(n): f"slot-{i:02}" for i, n in enumerate(numbers, 1)}


def prepare():
    data = cases()
    ROOT.mkdir(mode=0o700)
    for path in (OP, PRIVATE, SOURCE, ROOT / "tmp"):
        path.mkdir()
    with archive() as src:
        src.extractall(SOURCE, filter="data")
    shutil.copyfile(PRIOR / "operator/serial_carrier.py", OP / "serial_carrier.py")
    for rel, raw in inputs().items():
        dest = ROOT / "inputs" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    for k, case in data.items():
        previous = original(k)
        assert (
            read(previous.parent.parent / "status.json")["run_result"]["stop_reason"]
            == "research_concluded"
        )
        assert not (previous.parent / "material_failure.json").exists()
        assert case["instance"] != read(previous.parent / LOCAL)
        files(previous)
        shutil.copytree(previous, library(k))
        tree = fixture(k) / "tree"
        shutil.copytree(SOURCE / base.TREES[case["problem"]], tree)
        path = tree / base.FIXTURES[case["problem"]]
        path.write_bytes((OFFLINE / k / "input.json").read_bytes())
        (fixture(k) / "problem-v1.yaml").write_bytes(spec(k))
        save(PRIVATE / f"{k}-case.json", case)
    for row in plan()["sequential_runs"]:
        save(
            ROOT / "questions" / (row["run_ref"] + ".json"),
            {"current_question": row["question"], "observations": []},
        )
    save(PRIVATE / "review/map.json", labels())
    print(ROOT, allocation())


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] != ["prepare"]:
        raise SystemExit("use prepare with normal assertions")
    os.umask(0o077)
    prepare()
