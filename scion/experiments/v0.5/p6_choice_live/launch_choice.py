"""Start the sealed choice diagnostic once. Reuse the guarded four-slot dispatch checks."""

import sys
from pathlib import Path
from unittest.mock import patch

from choice_study import CONFIG, HERE, OFFLINE, ROOT, allocation, study
from qualify import options, verify
from tools.p6_shared_proxy import guarded_options


def designs():
    yield HERE.parents[2] / "docs/experiments/v0.5/v05-p6-choice-preregistration-20261214.md"
    for name in (
        "choice_study.py",
        "orders.py",
        "orders.md",
        "rubric.md",
        "qualify.py",
        "launch_choice.py",
    ):
        yield HERE / name
    for name in ("dispatch.py", "handoff_plan.py", "preview.py", "hc_check.py", "measurements.py"):
        yield HERE.parent / "p6_handoff" / name
    for name in ("exercise.py", "replay.py"):
        yield HERE.parent / "p6_code_choice" / name
    for group, files in (
        ("p6_focus_live", ("exposure_check.py",)),
        ("p6_transfer", ("study.py", "launch.py", "exposure.py")),
    ):
        for name in files:
            yield HERE.parent / group / name
    yield OFFLINE / "allocation.json"
    yield OFFLINE / "hc/passed.json"
    yield ROOT / "private/preflight-exposure.json"
    yield ROOT / "private/rehearsals.json"


def verify_assignment(h, data):
    assert data == h.read(OFFLINE / "allocation.json") == h.plan()
    assert allocation() == [("cv", False), ("cv", True), ("wh", True), ("wh", False)]
    assert h.read(h.PRIVATE / "preflight-exposure.json")["handoff_inputs"] == 4
    assert h.read(OFFLINE / "hc/passed.json") == verify(h)
    for name in ("choice_study.py", "orders.py", "orders.md", "rubric.md"):
        assert (OFFLINE / name).read_bytes() == (HERE / name).read_bytes()
    assert (OFFLINE / "hc/qualify.py").read_bytes() == (HERE / "qualify.py").read_bytes()
    default = h.read(ROOT / "inputs/grouped.json")
    for row, (pair, guide) in zip(data["sequential_runs"], allocation(), strict=True):
        assert row["pair"] == pair and row["guidance"] is guide and row["imported"]
        opts = guarded_options(row["argv"])
        path = Path(opts["--public-research"])
        assert path == ROOT / "inputs" / CONFIG[guide]
        assert h.read(path) == dict(default, early_code_abandon=True, code_evidence_guidance=guide)
        assert opts["--research-materials"] == str(h.library(pair))


def main(command):
    with study() as h:
        import dispatch

        original_audit = dispatch.audit
        original_collect = dispatch.verify_requests
        assert dispatch.h is h

        def audit(data):
            original_audit(data)
            verify_assignment(h, data)

        def collect(row, code, elapsed, forced):
            record, evidence, metrics, stop = original_collect(row, code, elapsed, forced)
            if not stop:
                try:
                    for path in record["trace_refs"]:
                        turn = h.read(Path(path))
                        options(
                            turn["request_kind"],
                            turn["user_prompt"],
                            turn["tool_schema"],
                            row["guidance"],
                        )
                except (OSError, AssertionError, ValueError, TypeError, KeyError):
                    stop = "unverified_choice_visibility"
            return record, evidence, metrics, stop

        # Keep the native CLI, guard, failure routes and actual research actions unmodified.
        with patch.multiple(dispatch, designs=designs, audit=audit, verify_requests=collect):
            dispatch.main(command)


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["exercise"], ["freeze"], ["audit"], ["run"]):
        raise SystemExit("exercise | freeze | audit | run")
    main(sys.argv[1])
