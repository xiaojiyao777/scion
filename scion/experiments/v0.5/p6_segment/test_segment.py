"""No live execution, credential handling or account queries."""

from pathlib import Path
from types import SimpleNamespace

import pytest

if not Path(
    "/home/clawd/research/scion-experiments/v05-p6-formal-renewal-sol62-20261214/run-plan.json"
).is_file():
    pytest.skip("original local allocation required", allow_module_level=True)

import segment as s
import segment_pacing


def original():
    return s.read(s.PARENT / "run-plan.json")


def test_remaining_allocation(tmp_path):
    before = original()
    segment = s.segment_plan(before, tmp_path)
    assert before == original()
    assert len(segment["sequential_runs"]) == 135
    for prior, row in zip(before["sequential_runs"][165:], segment["sequential_runs"], strict=True):
        assert row["run_ref"] == prior["run_ref"]
        assert row["original_sequence"] == prior["sequence"] == row["sequence"] + 165
        assert row["budget"] == prior["budget"]
        assert row["argv"][:-2] == prior["argv"][:-2]
        assert row["environment"] | {"TMPDIR": prior["environment"]["TMPDIR"]} == prior["environment"]
        assert row["argv"][-2] == row["campaign_dir"]
        assert Path(row["campaign_dir"]).parent == tmp_path / "campaigns"
    assert segment["ceiling"]["physical_calls"] == 16416
    assert segment["ceiling"]["formal_evaluated_rounds"] == 540


@pytest.mark.parametrize("fault", ["removed", "shift", "extra_calls", "wrong_command"])
def test_bad_plan(fault):
    plan = original()
    rows = plan["sequential_runs"]
    if fault == "removed":
        rows.pop()
    elif fault == "shift":
        rows[165], rows[166] = rows[166], rows[165]
    elif fault == "extra_calls":
        rows[-1]["budget"]["physical_calls"] += 1
    else:
        rows[166]["argv"].pop()
    with pytest.raises(ValueError):
        s.segment_plan(plan)


def test_absolute_limit(monkeypatch):
    mono = [s.DEADLINE - 1]
    monkeypatch.setattr(s, "time", SimpleNamespace(monotonic=lambda: mono[0]))
    dispatch = s.bounded_launch(lambda r, logs, key, end, stop: end, s.DEADLINE)
    assert dispatch(None, None, None, s.DEADLINE + 999, None) == s.DEADLINE
    assert dispatch(None, None, None, s.DEADLINE - 0.5, None) == s.DEADLINE - 0.5
    mono[0] = s.DEADLINE
    assert dispatch(None, None, None, s.DEADLINE + 999, None) == (None, "batch_wall_cap")
    with pytest.raises(ValueError):
        s.verify_clock({"deadline_monotonic": s.DEADLINE + 1, "start_monotonic": s.DEADLINE - 1350000 + 1})


def test_clean_handoff_only(tmp_path, monkeypatch):
    rows = original()["sequential_runs"]
    clock = s.read(s.FIRST / "batch-clock.json")
    monkeypatch.setattr(s, "time", SimpleNamespace(monotonic=lambda: s.DEADLINE - 10))
    monkeypatch.setattr(s, "PID", 99999999)
    prefix = s.read(s.FIRST / "dispositions-progress.json")["dispositions"][:165]

    def read(path):
        if path.name == "batch-terminal.json":
            return {
                "started": 165,
                "stop_reason": "operator_interrupt",
                "admitted_dispatch_accounting_upper_bound": 5597,
            }
        if path.name == "results.json":
            return {
                "study_issues": ["operator_interrupt"],
                "reviews": [],
                "dispositions": prefix
                + [s.old.carrier.no_run(r, "operator_interrupt") for r in rows[165:]],
            }
        return s.old.read(s.FIRST / path.name)

    monkeypatch.setattr(s, "read", read)
    (tmp_path / "stop-batch").write_text("operator_interrupt")
    assert s.verify_boundary(rows, tmp_path, True) == (clock, 4678385664)
    monkeypatch.setattr(s, "PID", 1)
    with pytest.raises(ValueError, match="still alive"):
        s.verify_boundary(rows, tmp_path, True)
    (tmp_path / "166.log").touch()
    with pytest.raises(ValueError, match="already admitted"):
        s.verify_boundary(rows, tmp_path, True)


def test_native_stop_before_new_dispatch(tmp_path, monkeypatch):
    plan = s.segment_plan(original(), tmp_path)
    log = tmp_path / "execution"
    monkeypatch.setattr(s, "ROOT", tmp_path)
    monkeypatch.setattr(s, "LOG", log)
    s.save(tmp_path / "run-plan.json", plan)
    monkeypatch.setattr(s.old.legacy, "local_key", lambda: "fixture")
    monkeypatch.setattr(s.old.legacy, "sync", lambda path: None)
    monkeypatch.setattr(s.old.legacy, "check_model", lambda *a: True)
    monkeypatch.setattr(s.old.carrier, "probe_route", lambda *a: True)
    monkeypatch.setattr(
        s, "time", SimpleNamespace(monotonic=lambda: s.DEADLINE - 100, time=lambda: 1800000001)
    )
    monkeypatch.setattr(segment_pacing, "time", s.time)
    monkeypatch.setattr(s.old.carrier, "time", s.time)
    monkeypatch.setattr(
        segment_pacing,
        "quota",
        lambda: {
            "window": 604800,
            "measured": 1800000000,
            "remaining": 100,
            "reset": 1800600000,
            "secondary_state": "null",
            "secondary": None,
            "secondary_reset": None,
        },
    )

    def stop_at_launch(row, logs, key, deadline, stop):
        assert row["original_sequence"] == 166 and deadline <= s.DEADLINE
        return None, "formal_native_bound_input_changed"

    monkeypatch.setattr(s.old, "callbacks", lambda *args: (stop_at_launch, None, None))
    guard = SimpleNamespace(pending_stop=lambda: None)
    s.run(plan, s.read(s.FIRST / "batch-clock.json"), guard, None, None)
    terminal = s.read(log / "batch-terminal.json")
    assert terminal["started"] == 0 and terminal["dispositions"] == {"not_run": 135}
    assert terminal["stop_reason"] == "formal_native_bound_input_changed"
    assert s.read(log / "01.admission.json")["original_sequence"] == 166
    with pytest.raises(FileExistsError):
        s.run(plan, s.read(s.FIRST / "batch-clock.json"), guard, None, None)
