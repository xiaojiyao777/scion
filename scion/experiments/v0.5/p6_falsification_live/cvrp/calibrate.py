"""Two new public orders, only local scripted H and isolated original solvers."""

import argparse
import json
import os
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest
from p6_counterevidence.exercise import write
from p6_discrimination import exercise
from tools.p6_loop_evidence import read, require, same

from . import cases

FILES = ("p6_discrimination/exercise.py",) + tuple(
    "p6_falsification_live/cvrp/" + f for f in ("design.md", "cases.py", "calibrate.py")
)
SITES = {
    "author": (cases.instances, cases.QUESTION),
    "successor": (cases.followups, cases.B_QUESTION),
}


def assess(root, run):
    if run:
        root.mkdir(mode=0o700)
    status = dict.fromkeys(SITES, "not_run")
    results = {}
    for name, (factory, question) in SITES.items():
        task = SimpleNamespace(
            instances=factory,
            QUESTION=question,
            predictions=partial(cases.forecasts, factory()),
            validate=partial(cases.validate, expected=factory()),
            check=partial(cases.check, expected=factory()),
        )
        try:
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr(exercise, "HERE", Path(__file__).resolve().parents[2])
                mp.setattr(exercise, "FILES", FILES)
                mp.setattr(exercise, "PROBLEMS", {"cv": task})
                if run:
                    exercise.run(root / name)
                report = exercise.audit(root / name)
                results[name] = report["contrasts"]["cv"]
                status[name] = "complete"
        except Exception as exc:
            if run:
                status[name] = f"{type(exc).__name__}: {exc}"
                write(root / "status.json", status)
            raise
    if run:
        write(root / "status.json", status)
    require(same(read(root, "status.json"), status), "incorrect completion")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("folder", type=Path)
    options = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            assess(options.folder.absolute(), options.mode == "run"),
            ensure_ascii=False,
            indent=2,
        )
    )
