"""One public order per stage. Natural libraries are shared read-only, never pooled."""

import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from random import Random

import pilot_plan as transfer
import yaml
from new_orders import BLOCKS, generate, public_inputs, read_batch, write_batch
from pilot_plan import (
    BASE,
    PARENT,
    PYTHON,
    REPO,
    TREES,
    encode,
    environment,
    require,
    save,
)
from stop_policy import BUDGET, CEILING, RULES, check_plan, storage_stop

HERE = Path(__file__).resolve().parent
ROOT = BASE / "v05-p6-inquiry-sol62-20261227"
CHECK = BASE / "v05-p6-inquiry-check-20261227"
REV = "9a10516f3fc0b1e57592886ab61d4f92af678ce0"
SEED = 2026122701
ARMS = {
    "base": None,
    "match": "matched_observations",
    "guide": "counterevidence_guidance",
    "note": "public_abandon_note",
}
GROUPS = {
    "cv-base": ("base", "match", "guide"),
    "wh-note": ("base", "guide", "match"),
    "cv-note": ("guide", "match", "base"),
    "wh-base": ("match", "guide", "base"),
}


def allocation():
    for key in GROUPS:
        yield key, "prior", key.split("-")[1]
    for i in range(3):
        for key, arms in GROUPS.items():
            yield key, "current", arms[i]


def rows(root):
    prior = {}
    for n, (pair, role, arm) in enumerate(allocation(), 1):
        key = pair[:2]
        problem, ref = BLOCKS[key], f"slot-{n:02}"
        fixture = root / "fixtures" / key / role
        config = root / "inputs" / problem
        campaign = root / "runs" / ref
        if role == "prior":
            prior[pair] = str(campaign / "public_research/continuity")
        library = prior[pair] if role == "current" else None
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
            root / f"inputs/{arm}.json",
            "--run-intent",
            "investigation",
            "--formal-stage-limit",
            "1",
            "--time-limit-sec",
            "5",
            "--provider-call-cap",
            str(BUDGET["physical_calls"]),
            "--provider-transient-retries",
            "0",
            "--outer-hardwall-sec",
            str(BUDGET["outer_wall_seconds"]),
            "--campaign-dir",
            campaign,
        ]
        if library:
            argv.extend(["--research-materials", library])
        argv.extend(["--isolate-formal", "--stop-on-proxy-unavailable"])
        yield {
            "sequence": n,
            "run_ref": ref,
            "pair": pair,
            "problem": problem,
            "role": role,
            "arm": arm,
            "condition": role,
            "imported": bool(library),
            "previous_library": library,
            "budget": dict(BUDGET),
            "question": transfer.question(problem, False),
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
        "scope": "single mechanism inquiry diagnostic only",
        "review_seed": SEED,
        "framework_git_revision": REV,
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
            REV,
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
    for path, body in transfer.templates(root):
        if path != root / "inputs/public.json":
            yield path, body
            continue
        original = json.loads(body)
        flags = [k for k in ARMS.values() if k]
        require(not set(flags).intersection(original), "unexpected template")
        for arm, enabled in ARMS.items():
            options = {k: k == enabled for k in flags} if enabled else {}
            yield root / f"inputs/{arm}.json", encode(original | options)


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
            adapter = "OrderAdapter"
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
            (case,) = group[phase]
            yield fixture / "tree/data/research/01.json", encode(case)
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
        encode({"review_order": refs}),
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
