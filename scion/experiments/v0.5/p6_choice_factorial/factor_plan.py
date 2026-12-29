"""Two public orders, fresh campaigns. No historical imports or live requests here."""

import json
import sys
from importlib import import_module, util
from pathlib import Path
from random import Random
from types import ModuleType

import inquiry_plan
from pilot_plan import BASE, PYTHON, encode, require, save

HERE = Path(__file__).resolve().parent
ROOT = BASE / "v05-p6-choice-factorial-sol62-20261229"
CHECK = BASE / "v05-p6-factorial-stage-20261229"
REVIEW = BASE / "v05-p6-factorial-review-20261229"
REV = "a975c07efa85c0d55997f631c04fedeb546a3c5f"
SEED = 20261229
GIB = 2**30


def private_module(path):
    """Reuse a script with study-local bindings without changing any older study."""
    spec = util.spec_from_file_location("_choice_" + path.stem, path)
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def limits():
    name = "_p6_choice_limits"
    package = ModuleType(name)
    package.__path__ = [str(HERE.parent / "p6_transfer_pilot/limits")]
    sys.modules[name] = package
    p = import_module(name + ".policy")
    p.SLOTS = 8
    p.BUDGET.update(
        physical_calls=64, outer_wall_seconds=1800, public_storage_bytes=GIB // 4
    )
    p.CEILING = {k: v * p.SLOTS for k, v in p.BUDGET.items()}
    p.RULES.update(
        prelaunch_free_bytes=6 * GIB,
        min_free_bytes=3 * GIB,
        per_slot_reserve_bytes=3 * GIB // 4,
        total_generation_ceiling=513,
    )
    p.ENVELOPE.update(provider_call_cap=64, outer_hardwall_sec=1800)
    return p, import_module(name + ".settle")


policy, settle = limits()
template = private_module(Path(inquiry_plan.__file__))
template.REV = REV
ARMS = ("00", "10", "01", "11")


def allocation():
    arms = list(ARMS)
    Random(SEED).shuffle(arms)
    for left, right in zip(arms, reversed(arms), strict=True):
        yield "cv", left
        yield "wh", right


def questions(root):
    if root != ROOT:
        return {
            k: template.transfer.question(v, False) for k, v in template.BLOCKS.items()
        }
    from p6_choice_factorial.cvrp.layout import QUESTION as cv
    from p6_choice_factorial.warehouse.cases import QUESTION as wh

    suffix = (
        "本次订单是当前公开材料中的 materials/000001.input。"
        "研究方向、如何取证和是否提交算法实现由你决定。也可以说明依据并结束研究。"
    )
    return {"cv": cv + suffix, "wh": wh + suffix}


def orders(root):
    if root == ROOT:
        from p6_choice_factorial.cvrp.layout import instance
        from p6_choice_factorial.warehouse.cases import instances

        return {"cv": instance(), "wh": instances()["A"]}
    old = template.CHECK / "carrier02/fixtures"
    return {
        k: json.loads((old / k / "prior/tree/data/research/01.json").read_bytes())
        for k in template.BLOCKS
    }


def plan(root):
    schedule = template.plan(root)
    questions_by_key = questions(root)
    rows = []
    for n, (key, arm) in enumerate(allocation(), 1):
        row = next(
            r
            for r in template.rows(root)
            if r["role"] == "prior" and r["pair"].startswith(key + "-")
        )
        ref = f"slot-{n:02}"
        campaign = str(root / "runs" / ref)
        row.update(
            sequence=n,
            run_ref=ref,
            pair=key + "-" + arm,
            arm=arm,
            question=questions_by_key[key],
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
            "--public-research": root / f"inputs/{arm}.json",
            "--code-research-limits": root / f"inputs/limits-{arm[0]}.json",
        }.items():
            argv[argv.index(opt) + 1] = str(value)
        rows.append(row)
    schedule.update(
        scope="P6 voluntary research diagnostic only",
        review_seed=SEED,
        sequential_runs=rows,
        ceiling=dict(policy.CEILING),
        rules=dict(policy.RULES),
    )
    policy.check_plan(schedule)
    return schedule


def expected(root):
    cases = orders(root)
    groups = {
        k: {"problem": template.BLOCKS[k], "prior": [v], "current": [v]}
        for k, v in cases.items()
    }
    # Inherit the archived solver, formal exclusions and native problem adapters.
    # Only one initial fixture is released. The old study's current and imported
    # conditions, questions and allocation are not part of this study.
    for path, data in template.expected(root, groups):
        parts = path.relative_to(root).parts
        if parts[0] == "source" or (parts[0] == "fixtures" and parts[2] == "prior"):
            yield path, data
        elif parts[0] == "inputs":
            if len(parts) > 2:
                yield path, data
            elif parts[1] == "base.json":
                opts = json.loads(data)
                opts["budget"]["max_storage_bytes"] = policy.BUDGET[
                    "public_storage_bytes"
                ]
                opts.update(matched_observations=True)
                for arm in ARMS:
                    extra = {"paired_observations": True} if arm[1] == "1" else {}
                    yield root / f"inputs/{arm}.json", encode(opts | extra)
            elif parts[1] == "limits.json":
                basic = json.loads(data) | {"max_turns": 24}
                yield root / "inputs/limits-0.json", encode(basic)
                yield (
                    root / "inputs/limits-1.json",
                    encode(basic | {"max_decision_note_chars": 800}),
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
    Random(f"review/choice/{SEED}").shuffle(refs)
    yield root / "private/mapping.json", encode({"review_order": refs})


def verify(root):
    import launch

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
    for path, data in expected(root):
        save(path, data)
    return verify(root)
