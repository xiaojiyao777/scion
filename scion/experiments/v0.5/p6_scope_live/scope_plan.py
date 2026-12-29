"""Six public investigations, one base per problem, no campaign reuse."""

import json
import sys
from importlib import import_module
from pathlib import Path
from random import Random
from types import ModuleType

import inquiry_plan
import launch
from factor_plan import BASE, GIB, PYTHON, encode, private_module, require, save

HERE = Path(__file__).resolve().parent
ROOT = BASE / "v05-p6-scope-sol62-20261229"
CHECK = BASE / "v05-p6-scope-stage-20261229"
REV = "7ad499a85c09000bd537d007c277a2e676ea9490"
ALLOCATION = (
    ("cv", "O"),
    ("wh", "X"),
    ("cv", "S"),
    ("wh", "S"),
    ("cv", "X"),
    ("wh", "O"),
)
SEED = 2026122902
template = private_module(Path(inquiry_plan.__file__))
template.REV = REV


def scoped_limits():
    name = "_p6_scope_limits"
    package = ModuleType(name)
    package.__path__ = [str(HERE.parent / "p6_transfer_pilot/limits")]
    sys.modules[name] = package
    p = import_module(name + ".policy")
    p.SLOTS = len(ALLOCATION)
    p.BUDGET.update(
        physical_calls=64, outer_wall_seconds=1800, public_storage_bytes=GIB // 4
    )
    p.CEILING = {k: v * p.SLOTS for k, v in p.BUDGET.items()}
    p.RULES.update(
        prelaunch_free_bytes=19 * GIB // 4,
        min_free_bytes=3 * GIB,
        per_slot_reserve_bytes=3 * GIB // 4,
        total_generation_ceiling=385,
    )
    p.ENVELOPE.update(provider_call_cap=64, outer_hardwall_sec=1800)
    return p, import_module(name + ".settle")


policy, settle = scoped_limits()


def cases(key):
    return import_module(f"p6_scope_live.{template.BLOCKS[key]}.cases")


def plan(root):
    schedule = template.plan(root)
    rows = []
    for i, (key, assignment) in enumerate(ALLOCATION, 1):
        row = next(
            r
            for r in template.rows(root)
            if r["role"] == "prior" and r["pair"].startswith(key + "-")
        )
        ref = f"slot-{i:02}"
        campaign = str(root / "runs" / ref)
        row.update(
            sequence=i,
            run_ref=ref,
            arm="11",
            assignment=assignment,
            pair=f"{key}-{assignment}",
            question=cases(key).question(assignment),
            campaign_dir=campaign,
            operator_source_retention_root=str(
                root / "operator/source-retention" / ref
            ),
            budget=dict(policy.BUDGET),
        )
        argv = row["argv"]
        for opt, value in {
            "--provider-call-cap": policy.BUDGET["physical_calls"],
            "--outer-hardwall-sec": policy.BUDGET["outer_wall_seconds"],
            "--campaign-dir": campaign,
            "--research-input": root / f"questions/{ref}.json",
            "--public-research": root / "inputs/11.json",
            "--code-research-limits": root / "inputs/limits-1.json",
        }.items():
            argv[argv.index(opt) + 1] = str(value)
        rows.append(row)
    schedule.update(
        scope="P6 open discovery and assigned follow-up diagnosis",
        review_seed=SEED,
        sequential_runs=rows,
        ceiling=dict(policy.CEILING),
        rules=dict(policy.RULES),
    )
    policy.check_plan(schedule)
    return schedule


def expected(root):
    groups = {}
    for key, problem in template.BLOCKS.items():
        main = cases(key).instances()["A"]
        groups[key] = {"problem": problem, "prior": [main], "current": [main]}
    for path, body in template.expected(root, groups):
        parts = path.relative_to(root).parts
        if parts[0] == "source" or (parts[0] == "fixtures" and parts[2] == "prior"):
            yield path, body
        elif parts[0] == "inputs":
            if len(parts) > 2:
                yield path, body
            elif parts[1] == "base.json":
                cfg = json.loads(body)
                cfg["budget"]["max_storage_bytes"] = policy.BUDGET[
                    "public_storage_bytes"
                ]
                cfg.update(matched_observations=True, paired_observations=True)
                yield root / "inputs/11.json", encode(cfg)
            elif parts[1] == "limits.json":
                yield (
                    root / "inputs/limits-1.json",
                    encode(
                        dict(
                            json.loads(body), max_turns=24, max_decision_note_chars=800
                        )
                    ),
                )
    schedule = plan(root)
    yield root / "run-plan.json", encode(schedule)
    refs = []
    for row in schedule["sequential_runs"]:
        refs.append(row["run_ref"])
        yield (
            root / f"questions/{refs[-1]}.json",
            encode({"current_question": row["question"], "observations": []}),
        )
    Random(f"review/scope/{SEED}").shuffle(refs)
    yield root / "private/mapping.json", encode({"review_order": refs})


def verify(root):
    require(root == ROOT or root.parent == CHECK, "wrong root")
    require(root.resolve() == root and not root.stat().st_mode & 0o077, "unsafe root")
    listed = set()
    for path, data in expected(root):
        require(path.read_bytes() == data, "drift: " + str(path))
        listed.add(path)
    require(set(launch.static_files(root)) == listed, "unexpected files")
    return len(listed)


def prepare(root):
    require(
        sys.version_info[:2] == (3, 12) and sys.executable == PYTHON and __debug__,
        "interpreter",
    )
    require(root == ROOT or root.parent == CHECK, "wrong root")
    require(not policy.storage_stop(root.parent, "prelaunch"), "storage")
    root.mkdir(mode=0o700)
    (root / "tmp").mkdir()
    for path, body in expected(root):
        save(path, body)
    return verify(root)
