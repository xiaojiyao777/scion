"""No solve calls. Test the checkout operator on synthetic data and audit failure handling."""

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from random import Random
from types import SimpleNamespace

import pytest
import wh_delivery as wh


@pytest.fixture
def fixture(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(wh.SOURCE))
    import models
    from operators import DestroyRebuild

    path = tmp_path / "operator_trial.py"
    path.write_text(wh.operator_text((wh.SOURCE / wh.OP).read_text()))
    spec = spec_from_file_location("operator_trial", path)
    candidate = module_from_spec(spec)
    spec.loader.exec_module(candidate)

    def build(amounts):
        orders = {
            str(i): SimpleNamespace(
                locked_vehicle_id=None,
                pickup_name="p",
                pickup_city="Shenzhen",
                vehicle_category=1,
                vehicle_subcategory=5,
                hazard_flag=False,
                hazard_quantity=0,
                destination_country="A",
                ship_method="B",
                declaration_amount=5,
                spu_list=[models.SPU("FULL_PLT", n)],
            )
            for i, n in enumerate(amounts)
        }
        instance = models.Instance(orders, {"A,B": 100})
        vehicles = {k: models.Vehicle(k, "HQ40", "Shenzhen", [k]) for k in orders}
        sol = models.Solution(
            vehicles,
            {k: k for k in orders},
            models.ObjectiveValue(len(orders) - 1, len(orders) * 3300),
        )
        return instance, sol

    return candidate.DestroyRebuild, DestroyRebuild, build


def test_matrix_and_order():
    plan = list(wh.matrix())
    assert len(plan) == 32
    for case, start in (("current", 0), ("prior", 16)):
        for i, seed in enumerate((1, 2, 3, 17)):
            rows = plan[start + 4 * i : start + 4 * i + 4]
            assert all(r["case"] == case and r["seed"] == seed for r in rows)
            assert "".join(r["arm"] for r in rows) == ("RTTR" if i % 2 == 0 else "TRRT")
            assert [r["trace"] for r in rows] == [False, False, True, True]


def test_edit_surface_and_anchor():
    snapshot = {
        "subject": {
            path: (wh.SOURCE / path).read_bytes()
            for path in (wh.OP, "vns.py", "registry.yaml", "oracle.py", "config.py")
        }
    }
    assert wh.overlay(snapshot, "R", False) == snapshot
    for trace in (True, False):
        edited = wh.overlay(snapshot, "T", trace)["subject"]
        changed = {p for p in edited if edited[p] != snapshot["subject"][p]}
        assert changed == ({wh.OP, "vns.py"} if trace else {wh.OP})
    with pytest.raises(ValueError):
        wh.operator_text("")


def test_one_attempt_per_call_then_restore_random_path(fixture):
    trial, control, build = fixture
    instance, sol = build([20, 16, 40])
    original = deepcopy(sol)
    op = trial(instance)
    rng = Random(33)
    other = Random(33)
    missed = op.execute(sol, rng)
    assert missed == sol and missed is not sol and op._last_trial == 0
    hit = op.execute(sol, rng)
    assert hit.assignment == {"0": "0", "1": "0", "2": "1"}
    assert [v.order_ids for v in hit.vehicles.values()] == [["0", "1"], ["2"]]
    assert op._last_trial == 1 and sol == original and rng.getstate() == other.getstate()
    assert op.execute(sol, rng) == control(instance).execute(sol, other)
    assert op._last_trial is None and rng.getstate() == other.getstate()
    assert list(op.validation_transfer_diagnostics.values()) == [3, 2, 1]


def test_exhaustion_falls_back_without_free_proposals(fixture):
    trial, control, build = fixture
    instance, sol = build([9] * 8 + [7])
    op = trial(instance)
    rng = Random(9)
    for i in range(255):
        assert op.execute(sol, rng) == sol and op._last_trial == i
    assert op.execute(sol, rng) == control(instance).execute(sol, Random(9))
    assert op._last_trial is None and not op._enabled


@pytest.mark.parametrize(
    "field,value",
    [
        ("locked_vehicle_id", ""),
        ("hazard_flag", True),
        ("vehicle_category", 2),
        ("vehicle_subcategory", 3),
        ("declaration_amount", 100),
        ("pickup_name", "other"),
        ("pickup_city", "Dongguan"),
        ("ship_method", "C"),
    ],
)
def test_ineligible_preserves_rng(fixture, field, value):
    trial, control, build = fixture
    instance, sol = build([20, 16, 40])
    setattr(instance.orders["0"], field, value)
    op = trial(instance)
    rng, old = Random(4), Random(4)
    assert op.execute(sol, rng) == control(instance).execute(sol, old)
    assert op._last_trial is None and rng.getstate() == old.getstate()


def test_size_phase_capacity_and_already_optimal(fixture):
    trial, control, build = fixture
    for amounts in ([6] * 10, [40, 14], [41, 17], [28, 28, 28]):
        instance, _ = build(amounts)
        assert not trial(instance)._enabled
    instance, sol = build([40, 39])
    assert not trial(instance, phase=2)._enabled
    op = trial(instance)
    assert op.execute(sol, Random(4)) == control(instance).execute(sol, Random(4))
    assert op._last_trial is None


def test_replay_checks_activation_retention_and_cap():
    instance = {
        "orders": [
            {"order_id": str(i), "spu_list": [{"packing_type": "FULL_PLT", "quantity": n}]}
            for i, n in enumerate([40, 1, 2, 3, 4, 5, 6, 7, 11])
        ]
    }
    proposals = [["MoveOrder", None, None], ["DestroyRebuild", [1, 6600, 0], None]]
    tape = {"rounds": [{"proposals": proposals}], "trials": [0]}
    out = wh.verify_trials(tape, "T", instance, [1, 1, 1], [{"round": 1, "position": 2}])
    assert out["proposals"] == out["hit"] == 2 and out["retained"]
    assert not wh.verify_trials(tape, "T", instance, [1, 1, 1], [])["retained"]
    with pytest.raises(ValueError, match="operator counts"):
        wh.verify_trials(tape, "T", instance, [1, 0, 1], [])
    with pytest.raises(ValueError, match="trial order"):
        wh.verify_trials({**tape, "trials": [2]}, "T", instance, [1, 1, 1], [])
    tape["rounds"] *= 3001
    with pytest.raises(ValueError, match="budget"):
        wh.verify_trials(tape, "T", instance, [1, 1, 1], [])


def test_quality_and_timing_are_distinct():
    rows = [
        {
            **r,
            "status": "valid",
            "subject_wall": 1,
            "observe_wall": 2.1,
            "retained": True,
            "objective": [2, 8400] if r["arm"] == "R" else wh.TARGET,
        }
        for r in wh.matrix()
    ]
    assert wh.summarize(rows)["stable"]
    assert not wh.summarize(rows)["pairs"][0]["observed_in_time"]
    rows[2]["retained"] = False
    assert not wh.summarize(rows)["primary"]
    rows[2]["retained"] = True
    rows[1]["subject_wall"] = 2.001
    assert not wh.summarize(rows)["primary"]
    rows[1]["subject_wall"] = 2
    rows[17]["objective"] = [3, 9000]
    assert wh.summarize(rows)["primary"] and not wh.summarize(rows)["stable"]


def test_stop_preserves_failed_and_unrun(monkeypatch, tmp_path):
    monkeypatch.setattr(wh, "OUT", tmp_path)
    monkeypatch.setattr(wh, "budget", lambda: None)
    monkeypatch.setattr(wh, "freeze", lambda prepare: ({}, {}))
    monkeypatch.setattr(wh, "ObservationService", lambda **kwargs: SimpleNamespace(usage={}))

    def fail(*args):
        raise RuntimeError("stop")

    monkeypatch.setattr(wh, "execute", fail)
    with pytest.raises(RuntimeError, match="stop"):
        wh.process(check=False)
    rows = wh.load(tmp_path / "failure.json")["records"]
    assert [r["status"] for r in rows] == ["failed"] + ["not_run"] * 31
    with pytest.raises(ValueError, match="closed"):
        wh.process(check=False)
