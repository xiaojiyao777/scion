"""Synthetic guards for the two independent budgets and scheduling."""

import importlib.util
from pathlib import Path

import pytest


def config(monkeypatch, study):
    monkeypatch.setenv("FOCUS_STUDY", study)
    spec = importlib.util.spec_from_file_location("plan_only", Path(__file__).with_name("live.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("study,n", [("a", 8), ("b", 4)])
def test_assignment_and_limits(study, n, monkeypatch):
    m = config(monkeypatch, study)
    monkeypatch.setattr(m, "read", lambda _: {"model_policy": {"requested": "gpt-6.2-sol"}})
    monkeypatch.setattr(
        m, "make_row", lambda p, r, i: {"pair": p, "role": r, "run_ref": f"slot-{i:02}"}
    )
    plan = m.plan()
    rows = plan["sequential_runs"]
    assert plan == m.plan() and len(rows) == n
    assert plan["ceiling"]["physical_calls"] == 96 * n
    assert plan["ceiling"]["outer_wall_seconds"] == 3600 * n
    assert plan["ceiling"]["formal_evaluated_rounds"] == 0
    assert len(set(m.labels(rows).values())) == n
    assert {r["pair"] for r in rows} == set(m.PAIRS)
    for i in range(0, n, 2):
        assert rows[i]["pair"] == rows[i + 1]["pair"]
        assert {r["role"] for r in rows[i : i + 2]} == set(m.ROLES)
        if i:
            assert rows[i]["role"] == rows[i - 1]["role"]


def test_no_cross_batch_recovery(monkeypatch):
    m = config(monkeypatch, "b")
    assert m.prior_batch_allows({"stop_reason": None, "started": 8})
    assert not m.prior_batch_allows({"stop_reason": "provider_proxy_unavailable", "started": 8})
    assert not m.prior_batch_allows({"stop_reason": None, "started": 7})
    with pytest.raises(KeyError):
        m.prior_batch_allows({})
