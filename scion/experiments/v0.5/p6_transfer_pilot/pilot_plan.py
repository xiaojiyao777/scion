"""Prepare a single immutable allocation. No provider, model probe or live launcher."""

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from random import Random

import yaml
from inputs.orders import BLOCKS, generate, public_inputs, read_batch, write_batch
from limits import BUDGET, CEILING, RULES, check_plan, storage_stop

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASE = Path("/home/clawd/research/scion-experiments")
PARENT = BASE / "v05-p6-loop-sol62-20261226"
ROOT = BASE / "v05-p6-transfer-pilot-sol62-20261226"
CHECK = BASE / "v05-p6-transfer-pilot-check-20261226"
ORIGINAL = "dd8c3615c175ca87fdb5a00843ed888ddc963e38"
PYTHON = "/home/clawd/miniconda3/envs/claw/bin/python"
REV = "bb51440ce0136a5e2538a261e2198eb0cae39ac2"
PROTOTYPES = {CHECK / name for name in ("dry01", "dry02", "dry03", "formal01")}


def revision(root):
    return ORIGINAL if root in PROTOTYPES else REV


TREES = {"cvrp": "scion/scion/problems/cvrp", "warehouse": "surrogate"}
SEED = 2026122619


def encode(value):
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode()


def save(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(body if isinstance(body, bytes) else encode(body))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def allocation():
    rng = Random(SEED)
    first = {p: rng.choice([True, False]) for p in TREES}
    for key, problem in BLOCKS.items():
        yield key, "prior"
        for role in ("with", "empty") if first[problem] else ("empty", "with"):
            yield key, role
        first[problem] = not first[problem]


def presentation(key):
    indices = list(range(4))
    Random(f"presentation/{SEED}/{key}").shuffle(indices)
    return indices


def question(problem, current):
    scope = (
        "配送。保持车队和载重约束，目标是缩短总路线。主条件为 seed=29，求解入口 time_limit_sec=0.25。"
        if problem == "cvrp"
        else "装载。先减少同小类的分车，再降低运输成本。主条件为 seed=29，求解入口 time_limit_sec=2、max_iterations=150，保持原有解池宽度和最多 6,000 次搜索提案。"
    )
    refs = "、".join(f"materials/{i:06}.input" for i in range(1, 5 if current else 2))
    return (
        scope
        + "以上是算法预算。本次研究的订单为当前公开材料中的 "
        + refs
        + "。当前完整求解器表现如何？你的解释和改进在哪些条件下成立？"
        "我们希望得到可供正式评价的算法实现，了解它和原算法在相同订单、种子与预算下的表现。"
        "研究方向、如何取证和是否提交由你决定。如果证据不足或不值得继续，也可以说明依据并结束研究。"
    )


def environment(root, data):
    return {
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": f"{root}/source/scion:{root}/source",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "SCION_MODEL": "gpt-6.2-sol",
        "SCION_REASONING_EFFORT": "high",
        "SCION_BASE_URL": "http://127.0.0.1:8080",
        "SCION_LLM_TIMEOUT_SEC": "180",
        "SCION_LLM_HYPOTHESIS_RESEARCH_TURN_TIMEOUT_SEC": "180",
        "SCION_LLM_CODE_RESEARCH_TURN_TIMEOUT_SEC": "300",
        "SCION_LLM_CODE_RESEARCH_FINALIZE_TIMEOUT_SEC": "300",
        "SCION_PROBLEM_DATA_ROOT": str(data),
        "SCION_WAREHOUSE_DATA_ROOT": str(data),
        "PYTEST_ADDOPTS": "-p no:cacheprovider",
        "TMPDIR": str(root / "tmp"),
    }


def rows(root):
    prior = {}
    for n, (key, role) in enumerate(allocation(), 1):
        problem, ref = BLOCKS[key], f"slot-{n:02}"
        condition = "prior" if role == "prior" else "current"
        fixture = root / "fixtures" / key / condition
        config = root / "inputs" / problem
        campaign = root / "runs" / ref
        if role == "prior":
            prior[key] = str(campaign / "public_research/continuity")
        library = prior[key] if role == "with" else None
        argv = [
            PYTHON,
            "-B",
            "-m",
            "scion.cli.main",
            "run",
            "--problem",
            fixture / "problem-v1.yaml",
            "--source-tree",
            fixture / "tree",
            "--protocol",
            config / "open-protocol.yaml",
            "--split",
            config / "split.yaml",
            "--seeds",
            config / "seeds.yaml",
            "--research-input",
            root / "questions" / f"{ref}.json",
            "--code-research-limits",
            root / "inputs/limits.json",
            "--public-research",
            root / "inputs/public.json",
            "--run-intent",
            "investigation",
            "--formal-stage-limit",
            "1",
            "--time-limit-sec",
            "5",
            "--provider-call-cap",
            "144",
            "--provider-transient-retries",
            "0",
            "--outer-hardwall-sec",
            "3600",
            "--campaign-dir",
            campaign,
        ]
        if library:
            argv.extend(["--research-materials", library])
        argv.extend(["--isolate-formal", "--stop-on-proxy-unavailable"])
        yield {
            "sequence": n,
            "run_ref": ref,
            "pair": key,
            "problem": problem,
            "role": role,
            "arm": role,
            "condition": condition,
            "imported": bool(library),
            "previous_library": library,
            "budget": dict(BUDGET),
            "question": question(problem, condition == "current"),
            "initial_tree_ref": str(fixture / "tree"),
            "campaign_dir": str(campaign),
            "operator_source_retention_root": str(
                root / "operator/source-retention" / ref
            ),
            "argv": list(map(str, argv)),
            "cwd": str(root / "source"),
            "environment": environment(root, config / "formal-data"),
        }


def plan(root):
    result = {
        "study": root.name,
        "scope": "paired transfer diagnostic only",
        "order_seed": SEED,
        "framework_git_revision": revision(root),
        "ceiling": CEILING,
        "rules": RULES,
        "model_policy": {
            "requested": "gpt-6.2-sol",
            "reasoning": "high",
            "endpoint": "http://127.0.0.1:8080",
            "sdk_retries": 0,
            "scion_redispatch": 0,
            "sampling": "omit temperature/top_p",
            "max_output_tokens": None,
            "backend_revision": None,
            "context_limit": None,
            "price": None,
            "credential_env": "SCION_API_KEY",
            "credential_value_saved": False,
            "probe_performed": False,
        },
        "sequential_runs": list(rows(root)),
    }
    check_plan(result)
    return result


def source_files(root):
    data = subprocess.check_output(
        [
            "git",
            "archive",
            revision(root),
            "--",
            "scion/scion",
            "surrogate",
            "scion/tools/p6_shared_proxy.py",
        ],
        cwd=REPO,
    )
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            if entry.isdir():
                continue
            require(
                entry.isfile()
                and not entry.name.startswith("/")
                and ".." not in Path(entry.name).parts,
                "archive path",
            )
            yield Path(entry.name), archive.extractfile(entry).read()


def templates(root):
    for name, source in (("limits", "limits"), ("public", "arm-D")):
        yield (
            root / f"inputs/{name}.json",
            (PARENT / f"inputs/{source}.json").read_bytes(),
        )
    for problem, count in (("cvrp", 25), ("warehouse", 47)):
        inputs = Path("inputs") / problem
        formal = inputs / "formal-data"
        paths = [p for p in (PARENT / formal).rglob("*") if p.is_file()]
        require(len(paths) == count, "unexpected formal input count")
        for path in paths:
            require(not path.is_symlink(), "formal input alias")
            yield root / path.relative_to(PARENT), path.read_bytes()
        for file in ("open-protocol.yaml", "seeds.yaml", "split.yaml"):
            body = (PARENT / inputs / file).read_bytes()
            yield root / inputs / file, body.replace(bytes(PARENT), bytes(root))


def expected(root, orders):
    files = dict(source_files(root))
    for name, data in files.items():
        yield root / "source" / name, data
    yield from templates(root)
    for key, group in orders.items():
        tree = Path(TREES[group["problem"]])
        for phase in ("prior", "current"):
            fixture = root / "fixtures" / key / phase
            spec = yaml.safe_load(
                (PARENT / "fixtures" / key[:2] / "current/problem-v1.yaml").read_bytes()
            )
            spec["root_dir"] = str(fixture / "tree")
            adapter = "OrderAdapter" if phase == "prior" else "OrderSetAdapter"
            spec["adapter"]["import_path"] = (
                f"scion.problems.{spec['id']}.research_orders:{adapter}"
            )
            yield (
                fixture / "problem-v1.yaml",
                yaml.safe_dump(spec, sort_keys=False, allow_unicode=True).encode(),
            )
            for name, data in files.items():
                if name.is_relative_to(tree):
                    yield fixture / "tree" / name.relative_to(tree), data
            for i, index in enumerate(
                [0] if phase == "prior" else presentation(key), 1
            ):
                yield (
                    fixture / f"tree/data/research/{i:02}.json",
                    encode(group[phase][index]),
                )
    schedule = plan(root)
    yield root / "run-plan.json", encode(schedule)
    refs = []
    for row in schedule["sequential_runs"]:
        refs.append(row["run_ref"])
        yield (
            root / "questions" / f"{refs[-1]}.json",
            encode({"current_question": row["question"], "observations": []}),
        )
    Random(f"review/{SEED}").shuffle(refs)
    yield (
        root / "private/mapping.json",
        encode({"review_order": refs, "indices": {k: presentation(k) for k in orders}}),
    )


def verify(root, sequence):
    require(
        (sequence == "rehearsal" and root.parent == CHECK)
        or (sequence == "pilot" and root == ROOT),
        "wrong root",
    )
    require(
        root.resolve() == root and not root.stat().st_mode & 0o077, "exposed study root"
    )
    original = root / "private/batch.json"
    require(
        original.resolve() == original and original.stat().st_nlink == 1,
        "aliased generation",
    )
    batch = read_batch(original)
    orders = public_inputs(batch, sequence)
    listed = set()
    for path, body in expected(root, orders):
        require(
            path.resolve() == path
            and path.stat().st_nlink == 1
            and path.read_bytes() == body,
            f"drift: {path}",
        )
        listed.add(path)
    for name in ("source", "inputs", "fixtures", "questions"):
        for p in (root / name).rglob("*"):
            require(not p.is_symlink() and (p.is_dir() or p in listed), f"extra: {p}")
    return batch


def prepare(root, sequence):
    require(
        (sequence == "rehearsal" and root.parent == CHECK)
        or (sequence == "pilot" and root == ROOT),
        "wrong root",
    )
    require(
        sys.version_info[:2] == (3, 12) and sys.executable == PYTHON,
        "wrong interpreter",
    )
    require(not storage_stop(root.parent, "prelaunch"), "storage")
    root.mkdir(mode=0o700)
    (root / "tmp").mkdir()
    (root / "private").mkdir()
    file = root / "private/batch.json"
    write_batch(file, generate(sequence))
    for path, body in expected(root, public_inputs(read_batch(file), sequence)):
        save(path, body)
    return verify(root, sequence)


if __name__ == "__main__":
    os.umask(0o077)
    require(len(sys.argv) == 2, "supply a fresh rehearsal directory name")
    prepare(CHECK / sys.argv[1], "rehearsal")
