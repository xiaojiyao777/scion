"""Fixed P6 A and B allocations. Preparation does not contact the provider."""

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
sys.path.extend([str(HERE.parent / d) for d in ("p6_pursuit", "p6_focus")])
import pursuit as previous
from focus import LOCAL, REFERENCE

base = previous.base
read, save, files = base.read, base.save, base.files
REV = "5da6657059d3caeb30744d52a2b65549c9eee76a"
STUDY = os.environ.get("FOCUS_STUDY", "a")
if STUDY not in ("a", "b"):
    raise ValueError("FOCUS_STUDY must be a or b")
SEED = {"a": 2026121302, "b": 2026121303}[STUDY]
PRIOR = previous.PRIOR if STUDY == "a" else previous.ROOT
ORIGINS = previous.ORIGINS if STUDY == "a" else {"cv": "slot-06", "wh": "slot-01"}
ROOT = base.STUDIES / f"v05-p6-focus-{STUDY}-sol62-20261213"
PRIVATE, OP, SOURCE = ROOT / "private", ROOT / "operator", ROOT / "source"
EXEC = OP / "execution"
PAIRS = ("cv-variant", "cv-original", "wh-variant", "wh-original") if STUDY == "a" else ("cv", "wh")
ROLES = ("implicit", "named") if STUDY == "a" else ("empty", "with")
QUESTIONS = {
    "cv": "松岚这份订单仍需在 0.25 秒内交付，车队不变。现有求解器把时间花在了值得的地方吗？怎样安排计算更可能缩短最终路线？哪些判断还有风险？",
    "wh": "Elara 这批订单仍需在 2 秒内交付。若最多能用 6,000 次搜索提案，起始种子为 1，如何用这份工作量取得稳定的装载质量？依据是什么，什么条件下建议会失效？",
}


def archive():
    data = subprocess.check_output(
        ["git", "archive", REV, "--", *base.SOURCES], cwd=HERE.parents[3]
    )
    return tarfile.open(fileobj=io.BytesIO(data))


def original(pair):
    return PRIOR / "runs" / ORIGINS[pair.split("-")[0]] / "public_research/continuity"


def library(pair):
    return ROOT / "previous" / pair.split("-")[0] / "continuity"


def fixture(pair):
    return ROOT / "fixtures" / pair / "current"


def inputs():
    return {
        p: body.replace(bytes(previous.ROOT), bytes(ROOT))
        for p, body in files(previous.ROOT / "inputs").items()
        if p != Path("public.json")
    }


def cases():
    result = {}
    for pair in PAIRS:
        key = pair.split("-")[0]
        problem = {"cv": "cvrp", "wh": "warehouse"}[key]
        src = previous.fixture(key)
        path = src / "tree" / base.FIXTURES[problem]
        if pair.endswith("-original"):
            path = original(pair).parent / LOCAL
        text = read(src / "question.json")["current_question"]
        if STUDY == "b":
            text = QUESTIONS[key] + "\n" + REFERENCE
            assert read(path) == read(original(pair).parent / LOCAL)
        result[pair] = {
            "id": pair,
            "problem": problem,
            "key": key,
            "instance": read(path),
            "question": text,
        }
    return result


def spec(case):
    src = previous.fixture(case["key"])
    return (
        (src / "problem-v1.yaml")
        .read_bytes()
        .replace(bytes(src / "tree"), bytes(fixture(case["id"]) / "tree"))
    )


def make_row(pair, role, seq):
    c = cases()[pair]
    template = next(
        r
        for r in read(previous.ROOT / "run-plan.json")["sequential_runs"]
        if r["pair"] == c["key"] and r["role"] == "empty"
    )
    row = json.loads(
        json.dumps(template)
        .replace(str(previous.fixture(c["key"])), str(fixture(pair)))
        .replace(str(previous.ROOT), str(ROOT))
        .replace(template["run_ref"], f"slot-{seq:02}")
    )
    text = c["question"] + ("\n" + REFERENCE if role == "named" else "")
    row.update(
        sequence=seq,
        role=role,
        pair=pair,
        imported=role != "empty",
        previous_library=None,
        question=text,
    )
    opts = row["argv"]
    opts[opts.index("--public-research") + 1] = str(ROOT / "inputs/grouped.json")
    opts[opts.index("--research-input") + 1] = str(ROOT / "questions" / (row["run_ref"] + ".json"))
    if row["imported"]:
        row["previous_library"] = str(library(pair))
        opts[-1:-1] = ["--research-materials", str(library(pair))]
    return row


def plan():
    pairs, roles = list(PAIRS), list(ROLES)
    rng = random.Random(SEED)
    rng.shuffle(pairs)
    rng.shuffle(roles)
    rows = []
    for pair in pairs:
        for role in roles:
            rows.append(make_row(pair, role, len(rows) + 1))
        roles.reverse()
    return {
        "study": ROOT.name,
        "scope": {
            "a": "identifying current orders",
            "b": "research revision with or without a natural predecessor",
        }[STUDY],
        "framework_git_revision": REV,
        "order_seed": SEED,
        "model_policy": read(previous.ROOT / "run-plan.json")["model_policy"],
        "ceiling": {k: v * len(rows) for k, v in base.BUDGET.items()},
        "sequential_runs": rows,
    }


def labels(rows):
    # Non-overlapping sets, with interleaved numbers and no order information for reviewers.
    pool = random.Random(23150519).sample(range(100, 1000), 12)
    return {
        str(n): r["run_ref"]
        for n, r in zip(pool[:8] if STUDY == "a" else pool[8:], rows, strict=True)
    }


def prepare():
    ROOT.mkdir(mode=0o700)
    for path in (PRIVATE, OP, SOURCE, ROOT / "tmp"):
        path.mkdir()
    with archive() as src:
        src.extractall(SOURCE, filter="data")
    shutil.copyfile(previous.OP / "serial_carrier.py", OP / "serial_carrier.py")
    for name, body in inputs().items():
        path = ROOT / "inputs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    for key in ORIGINS:
        src = original(key)
        assert not (src.parent / "material_failure.json").exists()
        assert (
            read(src.parent.parent / "status.json")["run_result"]["stop_reason"]
            == "research_concluded"
        )
        raw = files(src)
        shutil.copytree(src, library(key))
        assert files(library(key)) == raw
    for pair, case in cases().items():
        loc = fixture(pair)
        tree = loc / "tree"
        problem = case["problem"]
        shutil.copytree(SOURCE / base.TREES[problem], tree)
        path = tree / base.FIXTURES[problem]
        path.unlink()
        save(path, case["instance"])
        (loc / "problem-v1.yaml").write_bytes(spec(case))
        save(PRIVATE / f"{pair}-case.json", case)
    rows = plan()["sequential_runs"]
    for row in rows:
        save(
            ROOT / "questions" / (row["run_ref"] + ".json"),
            {"current_question": row["question"], "observations": []},
        )
    save(PRIVATE / "review/map.json", labels(rows))
    print(ROOT, [(r["pair"], r["role"]) for r in rows])


def prior_batch_allows(terminal):
    """Only a fully started, normally closed A can precede the B probe."""
    return terminal["stop_reason"] is None and terminal["started"] == 8


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] != ["prepare"] or not os.environ.get("FOCUS_STUDY"):
        raise SystemExit("set FOCUS_STUDY and run live.py prepare")
    os.umask(0o077)
    prepare()
