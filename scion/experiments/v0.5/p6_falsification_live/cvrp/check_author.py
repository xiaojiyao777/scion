"""Isolated calibration for the new author order only."""

import argparse
import json
import os
from pathlib import Path

import pytest
from p6_discrimination import exercise

from . import author

FILES = ("p6_discrimination/exercise.py",) + tuple(
    "p6_falsification_live/cvrp/" + f
    for f in ("author.md", "author.py", "cases.py", "check_author.py")
)


def assess(root, run):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(exercise, "HERE", Path(__file__).resolve().parents[2])
        mp.setattr(exercise, "FILES", FILES)
        mp.setattr(exercise, "PROBLEMS", {"cv": author})
        if run:
            exercise.run(root)
        return exercise.audit(root)["contrasts"]["cv"]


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
