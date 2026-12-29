"""Controls for the offline allocation, replay, and opposite-evidence readout."""

import os
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from p6_boundary import audit, contrast, run
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read


def test_first_failure_and_tail_retained(monkeypatch, tmp_path):
    def fail(folder, row):
        raise ValueError("blocked in test")

    monkeypatch.setattr(run, "run_one", fail)
    root = tmp_path / "offline"
    with pytest.raises(ValueError, match="blocked"):
        run.execute(root)
    assert [row["status"] for row in read(root, "terminal.json")] == ["failed"] + [
        "not_run"
    ] * 7
    with pytest.raises(ValueError, match="wrong matrix"):
        contrast.check(root)
    with pytest.raises(FileExistsError):
        run.execute(root)
    (root / "offline_source/script.py").write_bytes(b"changed")
    with pytest.raises(ValueError, match="offline code changed"):
        run.sources(root)


def test_symmetric_design_and_no_completing_one_side():
    plan = run.table()
    assert [(r["followup"], r["first"]) for r in plan] == [
        ("S", "base"),
        ("X", "base"),
        ("X", "draft"),
        ("S", "draft"),
    ] * 2
    paths = [SimpleNamespace(row=r) for r in plan]
    for invalid in (paths[:-1], paths[::-1], paths[:-1] + paths[:1]):
        with pytest.raises(ValueError, match="missing, swapped"):
            audit.reconcile(invalid)


@pytest.fixture(scope="module")
def original():
    root = os.environ.get("P6_BOUNDARY_MATRIX")
    if not root:
        pytest.skip("set P6_BOUNDARY_MATRIX to the complete scripted matrix")
    root = Path(root)
    report = read(root, "result.json")
    assert report["totals"] == {"tests": 12, "public_runs": 64, "scripted_calls": 132}
    assert report["autonomous_discovery"] is report["autonomous_revision"] is None
    return root, report["paths"]


@pytest.fixture(scope="module")
def pair(original):
    root, paths = original
    x, y = paths[:2]
    a, b = [timeline(root / r["slot"] / "campaign") for r in (x, y)]
    return a, x, contrast._context(a, 13), b, y, contrast._context(b, 13)


def test_matrix(original):
    root, _ = original
    result = contrast.check(root)
    assert len(result["script_pairs"]) == 4 and result["synthetic_swaps"] == 8
    assert result["model_assignments"] == 0


@pytest.mark.parametrize(
    "fixed", ["ready", "revise", "write_research", "read_research"]
)
def test_ignore_feedback(original, monkeypatch, fixed):
    root, paths = original
    monkeypatch.setattr(contrast, "_react", lambda *args: {"action": fixed})
    with pytest.raises(ValueError, match="fixed or order-driven"):
        contrast.exchange(root, *paths[:2])


@pytest.mark.parametrize("side", [0, 1])
def test_one_page_cannot_decide(pair, side):
    a, x, ctx, _, _, peer = pair
    other = deepcopy(peer)
    contrast._runs(other)[side]["readback"]["complete"] = False
    with pytest.raises(ValueError, match="incomplete feedback"):
        contrast._react(a, x, ctx, other)


@pytest.mark.parametrize(
    "field,low",
    [
        ("wall_seconds", 211),
        ("cpu_seconds", 121),
        ("started_checkers", 6),
        ("started_subjects", 6),
        ("stored_bytes", 256 * 2**20),
    ],
)
def test_last_sufficient_budget(pair, field, low):
    ctx = deepcopy(pair[2])
    ctx["public_observation"]["usage"][field] = low
    with pytest.raises(ValueError):
        contrast.room(ctx, 1)


def test_no_more_development_time(pair):
    ctx = deepcopy(pair[2])
    ctx["code_research"]["remaining_test_timeout_sec"] = 29
    with pytest.raises(ValueError, match="insufficient"):
        contrast.room(ctx, 1)


def test_prior_baseline_page_is_not_a_new_run(pair):
    b, y = deepcopy(pair[3:5])
    b.at(17).public_delta[0]["runs"][0]["readback"]["ref"] = b.at(13).public_delta[0][
        "runs"
    ][0]["readback"]["ref"]
    with pytest.raises(ValueError, match="stale checker"):
        contrast.fresh(b, y)
