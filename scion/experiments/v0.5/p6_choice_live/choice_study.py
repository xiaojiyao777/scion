"""Use the four-slot carrier with a new independent assignment and source tree."""

import json
import os
import random
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "p6_handoff"))
import handoff_plan as h
import orders

ROOT = h.base.STUDIES / "v05-p6-choice-sol62-20261214"
OFFLINE = h.base.STUDIES / "v05-p6-choice-check-20261214"
REV = "b8b027db144795fc4f12fd31052612365486a525"
SEED = 2026121402
ORIGINAL_INPUTS = h.inputs
ORIGINAL_PLAN = h.plan
CONFIG = {False: "option-0.json", True: "option-1.json"}


def allocation():
    pairs, flags = ["cv", "wh"], [False, True]
    rng = random.Random(SEED)
    rng.shuffle(pairs)
    rng.shuffle(flags)
    return [(k, flag) for i, k in enumerate(pairs) for flag in (flags if not i else flags[::-1])]


def inputs():
    data = ORIGINAL_INPUTS()
    grouped = json.loads(data[Path("grouped.json")])
    for enabled, name in CONFIG.items():
        cfg = dict(grouped, code_evidence_guidance=enabled, early_code_abandon=True)
        data[Path(name)] = json.dumps(cfg, indent=2, allow_nan=False).encode() + b"\n"
    return data


def plan():
    data = ORIGINAL_PLAN()
    data["scope"] = "C evidence guidance, common early abandon and common natural predecessor"
    for row, (key, guide) in zip(data["sequential_runs"], allocation(), strict=True):
        assert row["pair"] == key and row["imported"] and row["role"] == "with"
        row["guidance"] = guide
        argv = row["argv"]
        idx = argv.index("--public-research") + 1
        assert argv[idx] == str(ROOT / "inputs/grouped.json")
        argv[idx] = str(ROOT / "inputs" / CONFIG[guide])
    return data


def labels():
    numbers = random.Random(5936241).sample(range(100, 1000), 4)
    return {str(n): f"slot-{i:02}" for i, n in enumerate(numbers, 1)}


@contextmanager
def study():
    """Scope only the previous study's paths, fixture inputs and allocation functions."""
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
        cases=orders.cases,
        inputs=inputs,
        allocation=lambda: [(k, "with") for k, _ in allocation()],
        plan=plan,
        labels=labels,
    ):
        yield h


def prepare():
    assert not ROOT.exists()
    OFFLINE.mkdir(mode=0o700)
    for key, case in orders.cases().items():
        assert case["public_args"] == h.ARGS[key] and case["seed"] == 29
        assert case["unaddressed"] == f"{case['name']}。{h.PROMPTS[key]}{h.TASK}"
        h.save(OFFLINE / key / "input.json", case["instance"])
    for name in ("rubric.md", "orders.md", "orders.py", "choice_study.py"):
        (OFFLINE / name).write_bytes((HERE / name).read_bytes())
    h.prepare()
    h.save(OFFLINE / "allocation.json", plan())
    print(allocation())


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] != ["prepare"]:
        raise SystemExit("expected prepare with normal assertions")
    os.umask(0o077)
    with study():
        prepare()
