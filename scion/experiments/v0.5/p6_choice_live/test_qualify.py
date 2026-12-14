"""Counterexamples against assignment or C option leakage. No research calls."""

from copy import deepcopy

import pytest
from choice_study import ROOT, allocation, h, plan, study
from p6_code_choice.replay import ABANDON, ACTION, GUIDANCE
from qualify import options


def test_new_assignment_does_not_redirect_original_reader():
    old = h.ROOT
    with study():
        assert h.ROOT == ROOT != old
        assert allocation() == [("cv", False), ("cv", True), ("wh", True), ("wh", False)]
    assert h.ROOT == old


@pytest.mark.parametrize(
    "kind, guide, prompt, action",
    [
        ("hypothesis_research_turn", True, GUIDANCE, False),
        ("hypothesis_research_turn", False, "", True),
        ("code_research_finalize", True, ABANDON, True),
        ("code_research_turn", True, ABANDON, True),
        ("code_research_turn", False, ABANDON + GUIDANCE, True),
        ("code_research_turn", False, ABANDON, False),
        ("code_research_turn", True, GUIDANCE * 2 + ABANDON, True),
    ],
)
def test_visibility_errors(kind, guide, prompt, action):
    with pytest.raises(ValueError):
        options(kind, prompt, {"oneOf": [ACTION] if action else []}, guide)


def test_early_choice_keeps_same_reason_limit():
    wrong = deepcopy(ACTION)
    wrong["properties"]["reason"]["maxLength"] += 1
    with pytest.raises(ValueError):
        options("code_research_turn", ABANDON, {"oneOf": [wrong]}, False)


def test_pair_balance(monkeypatch):
    template = {
        "pair": "cv",
        "role": "empty",
        "run_ref": "slot-05",
        "argv": [
            "--provider-call-cap",
            "96",
            "--formal-stage-limit",
            "0",
            "--public-research",
            str(h.PRIOR / "inputs/grouped.json"),
            "--stop-on-proxy-unavailable",
        ],
    }
    monkeypatch.setattr(
        h,
        "read",
        lambda p: {"sequential_runs": [template, dict(template, pair="wh")], "model_policy": {}},
    )
    with study():
        rows = plan()["sequential_runs"]
        for first, second in (rows[:2], rows[2:]):
            assert first["question"] == second["question"]
            assert first["guidance"] != second["guidance"]
            assert first["previous_library"] == second["previous_library"]
            assert first["budget"] == second["budget"]
            assert first["budget"]["physical_calls"] == 144
            assert first["budget"]["formal_evaluated_rounds"] == 1
