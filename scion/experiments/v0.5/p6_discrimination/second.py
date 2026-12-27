"""Separate development exercise. Keep the original two-problem plan and record intact."""

import argparse
import json
import os
from pathlib import Path

import pytest

from . import exercise
from .cvrp_second import cases


def second(mode, root):
    # Reuse exactly the same two sequences, adapter and budgets with one new case.
    files = (
        "exercise.py",
        "second.py",
        "cvrp_second/cases.py",
        "cvrp_second/design.md",
    )
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(exercise, "PROBLEMS", {"cv": cases})
        mp.setattr(exercise, "FILES", files)
        if mode == "run":
            exercise.run(root)
        return exercise.audit(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "audit"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            second(args.mode, args.folder.absolute())["contrasts"],
            ensure_ascii=False,
            indent=2,
        )
    )
