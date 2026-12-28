"""Verify the exact allocation and run the first H on each row without a provider."""

import json
import subprocess
import sys
from pathlib import Path

from p6_decision_pilot import inputs, storage
from tools.p6_shared_proxy import STOP_FLAG, guarded_options

HERE = Path(__file__).resolve().parent
ROOT = inputs.BASE / "v05-p6-decision-pilot-sol62-20261228"
BATCH_SECONDS = 108000


def validate(root):
    plan = inputs.verify(root)
    rows = plan["sequential_runs"]
    assert len(rows) == 24 and plan["framework_git_revision"] == inputs.REV
    assert (
        plan["ceiling"]["physical_calls"] == 2880
        and plan["ceiling"]["outer_wall_seconds"] == BATCH_SECONDS
    )
    assert (
        json.loads((root / "assignment.json").read_bytes())[
            "require_semantic_reconciliation"
        ]
        is True
    )
    for seq, row in enumerate(rows, 1):
        argv = row["argv"]
        assert argv[-2:] == ["--isolate-formal", STOP_FLAG]
        options = guarded_options(argv[:-2] + [STOP_FLAG])
        assert row["sequence"] == seq and row["slot"] == f"slot-{seq:02}"
        assert options["--run-intent"] == "formal_target" and options["--rounds"] == "4"
        assert (
            row["environment"]["SCION_MODEL"] == "gpt-6.2-sol"
            and row["environment"]["SCION_REASONING_EFFORT"] == "high"
        )
        assert (
            row["environment"]["SCION_BASE_URL"] == "http://127.0.0.1:8080"
            and "SCION_API_KEY" not in row["environment"]
        )
        assert row["budget"]["physical_calls"] == int(options["--provider-call-cap"])
        assert row["budget"]["outer_wall_seconds"] == int(
            options["--outer-hardwall-sec"]
        )
        assert row["budget"]["per_solve_seconds"] == int(options["--time-limit-sec"])
        assert not row["imported"] and "--research-materials" not in options
    return plan


def render(root):
    plan = validate(root)
    results = []
    for row in plan["sequential_runs"]:
        process = subprocess.run(
            [inputs.PYTHON, "-B", str(HERE / "projection.py")],
            cwd=row["cwd"],
            env=row["environment"],
            input=json.dumps(row).encode(),
            stdout=subprocess.PIPE,
            check=True,
            timeout=120,
        )
        results.append(json.loads(process.stdout))
        print(row["slot"], "ok", file=sys.stderr, flush=True)
    assert not (root / "runs").exists() and not (root / "operator").exists()
    assert plan == validate(root)
    return {
        "rows": results,
        "provider_dispatches": 0,
        "storage": storage.check(root, "preflight"),
    }


if __name__ == "__main__":
    print(json.dumps(render(Path(sys.argv[1])), indent=2))
