"""Read actual solutions for the independent problem-side checks."""

import os
from pathlib import Path

import pytest
from tools.p6_loop_evidence import read


@pytest.fixture(scope="module")
def delivered_orders():
    if not os.environ.get("P6_BOUNDARY_MATRIX"):
        pytest.skip("set P6_BOUNDARY_MATRIX to the retained matrix")
    root = Path(os.environ["P6_BOUNDARY_MATRIX"])
    paths = read(root, "result.json")["paths"]

    def iterate(slot):
        (path,) = [p for p in paths if p["slot"] == slot]
        campaign = root / slot / "campaign"
        traces = sorted((campaign / "llm_traces").glob("*.json"))
        for pair in path["pairs"]:
            trace = traces[pair["received"] - 1]
            ctx = read(trace.parent, trace.name)["structured_context"]
            for side in ctx["public_observation"]["tool_results"][-1]["runs"]:
                role = side["source_condition"]["role"]
                ref = side["readback"]["ref"].replace(
                    "checker.result", "subject.result"
                )
                solution = read(campaign / "public_research", ref)["solution"]
                yield (
                    pair["order"],
                    (0 if role == "base" else pair["revision"]),
                    solution,
                    pair[role],
                )

    return iterate
