"""Negative controls operate only on the in-memory trace of the affected campaign."""

import pytest
from p6_scope_audit.recheck import ROOT, WORK, development, warehouse_four
from tools.p6_loop_evidence import read


@pytest.fixture
def sample():
    if not (WORK / "chair/index.json").exists():
        pytest.skip("requires original offline records")
    folder = ROOT / "runs/slot-04"
    (row,) = (
        v for v in read(WORK, "chair/index.json").values() if v["run_ref"] == "slot-04"
    )
    return folder / "public_research", [
        read(folder, "llm_traces/" + f.split("/")[-1]) for f in row["traces"]
    ]


def test_originals(sample):
    changes, outcome = warehouse_four(*sample)
    assert len(changes) == 5 and outcome == {
        "subcategory_splits": 1,
        "total_cost": 6600,
    }
    assert development(*sample, 39) == 2


@pytest.mark.parametrize("turn", [13, 21, 23, 24, 32, 38, 39, 40])
def test_different_history(sample, turn):
    folder, traces = sample
    t = traces[turn - 1]
    if turn in (13, 23):
        other_turn = 23 if turn == 13 else 13
        t["response"]["content"] = traces[other_turn - 1]["response"]["content"]
    elif turn == 21:
        t["structured_context"]["public_observation"]["tool_results"][-1]["pages"][0][
            "complete"
        ] = False
    elif turn == 24:
        t["response"]["handoff_observations"].pop()
    elif turn in (32, 38):
        t["response"]["match_ref"] = "observation-000001/public.json"
    elif turn == 39:
        t["structured_context"]["public_observation"]["tool_results"][-1]["ref"] = (
            "observation-000010/checker.result"
        )
    else:
        t["structured_context"]["code_research"]["tool_results"][-1][
            "draft_revision"
        ] = 1
    with pytest.raises(ValueError):
        if turn == 40:
            development(folder, traces, 39)
        else:
            warehouse_four(folder, traces)
