"""Public protocol and allocation tests. No pilot input or user data required."""

from dataclasses import replace
from pathlib import Path

import pilot_plan as pilot
import pytest
from limits import check_argv
from scion.problems.cvrp import research_orders as delivery
from scion.tests import test_cvrp_direct_outer_smoke as cv
from scion.tests import test_warehouse_direct_outer_smoke as wh

from scion.problems.warehouse_delivery import research_orders as loading


@pytest.mark.parametrize(
    "module,problem,original",
    [
        (delivery, cv, delivery.CvrpAdapter),
        (loading, wh, loading.WarehouseDeliveryAdapter),
    ],
)
def test_only_orders_change(module, problem, original):
    spec = problem._problem_v1()
    original = original(spec)
    public = original.public_observation_provider().describe()
    for adapter, number in ((module.OrderAdapter, 1), (module.OrderSetAdapter, 4)):
        obj = adapter(spec)
        paths = tuple(f"data/research/{i:02}.json" for i in range(1, number + 1))
        assert obj.public_observation_provider().describe() == replace(
            public, fixture_paths=paths
        )
        assert obj.formal_solver_spec() == original.formal_solver_spec()
        assert original.public_observation_provider().describe() == public
        assert set(public.fixture_paths).isdisjoint(paths)


def test_allocation_controls(tmp_path):
    runs = pilot.plan(tmp_path)["sequential_runs"]
    assert len(runs) == 12
    assert [r["sequence"] for r in runs if r["imported"]] == [2, 6, 9, 11]
    assert [pilot.presentation(k) for k in ("cv1", "wh1", "cv2", "wh2")] == [
        [1, 3, 2, 0],
        [0, 1, 3, 2],
        [1, 0, 3, 2],
        [1, 3, 2, 0],
    ]
    for n in range(0, 12, 3):
        prior = runs[n]
        blank, with_lib = sorted(runs[n + 1 : n + 3], key=lambda r: r["imported"])
        assert prior["role"] == "prior" and prior["question"].count(".input") == 1
        assert prior["previous_library"] is blank["previous_library"] is None
        assert prior["pair"] == blank["pair"] == with_lib["pair"]
        assert (
            prior["initial_tree_ref"]
            != blank["initial_tree_ref"]
            == with_lib["initial_tree_ref"]
        )
        assert prior["budget"] == blank["budget"] == with_lib["budget"]
        assert prior["environment"] == blank["environment"] == with_lib["environment"]
        assert (
            blank["question"] == with_lib["question"]
            and blank["question"].count(".input") == 4
        )
        args = check_argv(with_lib["argv"])
        assert args.pop("--research-materials") == str(
            Path(prior["campaign_dir"]) / "public_research/continuity"
        )
        baseline = check_argv(blank["argv"])
        for name in ("--research-input", "--campaign-dir"):
            assert args.pop(name) != baseline.pop(name)
        assert args == baseline
        for hint in (
            "等价",
            "下界",
            "反证",
            "前序",
            "空白",
            "有库",
            "import",
            "assignment",
            str(tmp_path),
        ):
            assert hint not in blank["question"]


@pytest.mark.parametrize(
    "fault", ["new", "source", "question", "schedule", "link", "hardlink", "directory"]
)
def test_preparation_detects_drift(tmp_path, monkeypatch, fault):
    root = tmp_path / "offline"
    root.mkdir(mode=0o700)
    monkeypatch.setattr(pilot, "CHECK", tmp_path)
    expected = {
        "source/r.py": b"start",
        "run-plan.json": b"slots",
        "questions/q": b"new",
    }
    monkeypatch.setattr(
        pilot, "expected", lambda p, _: ((p / k, v) for k, v in expected.items())
    )
    for name, data in expected.items():
        pilot.save(root / name, data)
    pilot.save(root / "private/batch.json", pilot.generate("rehearsal"))
    pilot.verify(root, "rehearsal")
    if fault == "new":
        pilot.save(root / "source/another", b"x")
    elif fault == "link":
        (root / "source/r.py").rename(root / "other")
        (root / "source/r.py").symlink_to(root / "other")
    elif fault == "hardlink":
        (root / "other").hardlink_to(root / "source/r.py")
    elif fault == "directory":
        root.chmod(0o755)
    else:
        (
            root
            / {
                "source": "source/r.py",
                "question": "questions/q",
                "schedule": "run-plan.json",
            }[fault]
        ).write_bytes(b"x")
    with pytest.raises(ValueError):
        pilot.verify(root, "rehearsal")


def test_exclusive_outputs(tmp_path):
    f = tmp_path / "partial"
    pilot.save(f, b"original")
    with pytest.raises(FileExistsError):
        pilot.save(f, b"replacement")
    assert f.read_bytes() == b"original"
