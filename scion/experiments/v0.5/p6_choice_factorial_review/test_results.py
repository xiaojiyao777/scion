import pytest
from p6_choice_factorial_review.results import BLOCKS, CELLS, actions, contrasts
from tools.p6_research_loop import MISSING


def rows():
    return [
        {"problem": p, "arm": a, "L": "Y" if a[0] == "1" else "N"}
        for p in BLOCKS
        for a in CELLS
    ]


def test_assignment_not_use():
    effect = contrasts(rows(), "L")
    assert effect["support"] == [4, 4]
    assert effect["mean"] == {"N": [1, 1], "P": [0, 0]}
    assert effect["cvrp"]["NP"] == [0, 0]


def test_unknown_and_no_opportunity_are_distinct():
    records = rows()
    records[0]["L"] = "?"
    records[2]["L"] = "NA"
    result = contrasts(records, "L")
    assert result["mean"] == {"N": [0.75, 1], "P": [-0.25, 0]}
    assert result["cvrp"]["NP"] == [0, 1]
    assert result["support"] == [4, 5]
    with pytest.raises(MISSING):
        contrasts(records[1:] + records[1:2], "L")


def test_missing_and_no_session():
    assert actions({"status": "missing"}, {})["opportunity"] == "?"
    assert actions({"status": "not_run"}, {})["opportunity"] == "?"
    assert actions({"status": "no_c", "sessions": []}, {})["opportunity"] == "NA"
