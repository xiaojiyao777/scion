"""One fresh evaluator-only two-ordering rehearsal and read-only replay."""

import argparse
import json
import os
from pathlib import Path

import pytest
from p6_discrimination import exercise

from . import layout


def assess(root, run):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(exercise, "HERE", Path(__file__).resolve().parents[2])
        files = ("p6_discrimination/exercise.py",) + tuple(
            f"p6_choice_factorial/cvrp/{name}"
            for name in ("layout.md", "cases.py", "order.py", "layout.py", "address.py")
        )
        mp.setattr(exercise, "FILES", files)
        mp.setattr(exercise, "PROBLEMS", {"cv": layout})
        if run:
            exercise.run(root)
        return exercise.audit(root)["contrasts"]["cv"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            assess(args.folder.absolute(), args.mode == "run"),
            ensure_ascii=False,
            indent=2,
        )
    )
