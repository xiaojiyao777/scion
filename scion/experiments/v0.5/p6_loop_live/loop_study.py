"""The new eight-slot allocation. No model traffic or mutation of prior studies."""

import json
import os
import random
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import loop_orders

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "p6_handoff"))
import handoff_plan as h

REV = "3eaf9c2ea599de6070f0a465d0d6d766667243cb"
ROOT = h.base.STUDIES / "v05-p6-loop-sol62-20261226"
OFFLINE = h.base.STUDIES / "v05-p6-loop-check-20261226"
SEED = 2026122601
ORIGINAL_INPUTS, ORIGINAL_PLAN = h.inputs, h.plan


def allocation():
    # Reverse the order across problems. The average position of each arm is 4.5.
    arms = list("ABCD")
    random.Random(SEED).shuffle(arms)
    return [pair for a, b in zip(arms, arms[::-1], strict=True) for pair in (("cv", a), ("wh", b))]


def labels():
    values = random.Random(126261803).sample(range(100, 1000), 8)
    return {str(v): f"slot-{n:02d}" for n, v in enumerate(values, 1)}


def config(common, arm):
    assert arm in ("A", "B", "C", "D")
    return dict(
        common,
        early_code_abandon=True,
        code_evidence_guidance=True,
        bounded_subject_diagnostics=True,
        script_readback=False,
        checker_readback=arm != "A",
        read_research_set=arm == "D",
    )


def inputs():
    data = ORIGINAL_INPUTS()
    common = json.loads(data[Path("grouped.json")])
    for arm in "ABCD":
        data[Path(f"arm-{arm}.json")] = (
            json.dumps(config(common, arm), indent=2, allow_nan=False) + "\n"
        ).encode()
    return data


def plan():
    result = ORIGINAL_PLAN()
    result["scope"] = "Two public orders. B-A checker delivery, C-B imported history, D-C navigation."
    for row, (key, arm) in zip(result["sequential_runs"], allocation(), strict=True):
        assert row["pair"] == key and row["imported"] == (arm in ("C", "D"))
        row.update(arm=arm, guidance=True)
        argv = row["argv"]
        pos = argv.index("--public-research") + 1
        assert argv[pos] == str(ROOT / "inputs/grouped.json")
        argv[pos] = str(ROOT / "inputs" / f"arm-{arm}.json")
    return result


@contextmanager
def study():
    """Reuse the native H/C CLI builder with new paths, inputs and order."""
    with patch.multiple(
        h,
        ROOT=ROOT,
        OP=ROOT / "operator",
        EXEC=ROOT / "operator/execution",
        SOURCE=ROOT / "source",
        PRIVATE=ROOT / "private",
        OFFLINE=OFFLINE,
        REV=REV,
        SEED=SEED,
        cases=loop_orders.cases,
        inputs=inputs,
        allocation=lambda: [
            (key, "with" if arm in ("C", "D") else "empty") for key, arm in allocation()
        ],
        plan=plan,
        labels=labels,
    ):
        yield h


def prepare():
    assert not ROOT.exists() and not OFFLINE.exists()
    OFFLINE.mkdir(mode=0o700)
    for key, case in loop_orders.cases().items():
        assert case["seed"] == 29 and case["public_args"] == h.ARGS[key]
        assert case["question"].endswith(f"ref 为 {h.LOCAL} 的输入。")
        h.save(OFFLINE / key / "input.json", case["instance"])
    for name in ("loop_study.py", "loop_orders.py"):
        (OFFLINE / name).write_bytes((HERE / name).read_bytes())
    h.prepare()
    h.save(OFFLINE / "allocation.json", plan())


if __name__ == "__main__":
    os.umask(0o077)
    if not __debug__ or sys.argv[1:] != ["prepare"]:
        raise SystemExit("expected prepare with normal assertions")
    with study():
        prepare()
