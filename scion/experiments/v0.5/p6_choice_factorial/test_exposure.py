"""Synthetic orders and synthetic split only. No study paths or live dispatch."""

import json
from pathlib import Path

import pytest


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def _cv(x):
    return {
        "capacity": 8,
        "allowed_routes": 1,
        "nodes": [
            {"id": 0, "x": 0, "y": 0, "demand": 0},
            {"id": 1, "x": x, "y": 2, "demand": 2},
        ],
    }


def _wh(load):
    return {
        "amount_limits": {"Chile,SEA": 2000},
        "orders": [
            {
                "order_id": "A",
                "vehicle_category": 1,
                "vehicle_subcategory": 2,
                "urgent": False,
                "hazard_flag": False,
                "hazard_quantity": 0,
                "pickup_name": "X",
                "pickup_province": "Guangdong",
                "pickup_city": "Dongguan",
                "declaration_amount": 500,
                "lsp": "L",
                "ship_method": "SEA",
                "destination_country": "Chile",
                "locked_vehicle_id": None,
                "spu_list": [{"packing_type": "FULL_PLT", "quantity": load}],
            }
        ],
    }


def _input(root, block):
    return root / "fixtures" / block / "prior/tree/data/research/01.json"


def _stage(root, module):
    for block, problem in module.BLOCKS.items():
        is_cv = block == "cv"
        generator = _cv if is_cv else _wh
        case = _input(root, block)
        _save(case, generator(6))
        names = module.history.SUPPORT[problem]
        for name in names:
            _save(case.parents[1] / (name + ".json"), generator(7))
        _save(
            case.parents[3] / "problem-v1.yaml",
            {
                "canary_case_path": "data/" + names[0] + ".json",
                "development_regression_test_support_paths": [],
            },
        )
        folder = root / "inputs" / problem
        formal = folder / "formal-data"
        formal.mkdir(parents=True)
        paths = []
        for n in range(25 if is_cv else 47):
            if is_cv:
                path = formal / f"{n}.vrp"
                path.write_text(
                    "NAME: synthetic\nDIMENSION: 2\nCAPACITY: 8\nEDGE_WEIGHT_TYPE: EUC_2D\n"
                    f"NODE_COORD_SECTION\n1 0 0\n2 {11 + n} 2\nDEMAND_SECTION\n1 0\n2 2\n"
                    "DEPOT_SECTION\n1\n-1\nEOF\n"
                )
            else:
                path = formal / f"{n}.json"
                _save(path, generator(11 + n))
            paths.append(str(path))
        _save(
            folder / "split.yaml",
            {
                "screening": paths[:-3],
                "validation": paths[-3:-2],
                "frozen": paths[-2:-1],
                "canary": paths[-1:],
            },
        )


@pytest.fixture
def study(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "p6_transfer_pilot")
    )
    from p6_choice_factorial import exposure

    _stage(tmp_path, exposure)
    monkeypatch.setattr(
        exposure, "_previous", lambda _: [("test", _cv(8)), ("test", _wh(8))]
    )
    return exposure, tmp_path


def test_counts_and_scope(study):
    module, root = study
    result = module.audit(root)
    assert json.loads(json.dumps(result)) == result
    assert result["matches"] == result["independent_panels"] == 0
    assert result["known"] == {
        "fixture": 8,
        "formal_cvrp": 25,
        "formal_warehouse": 47,
        "test": 2,
    }
    assert result["historical_gaps"] == 268 and result["global_history"] == "unverified"


@pytest.mark.parametrize("block", ["cv", "wh"])
@pytest.mark.parametrize("source", ["fixture", "public", "formal"])
def test_aliases(study, block, source):
    module, root = study
    n = {"fixture": 7, "public": 8, "formal": 11}[source]
    if block == "cv":
        case = _cv(n)
        case["allowed_routes"] = 2
        case["nodes"].reverse()
        for node in case["nodes"]:
            node["x"] += 100
    else:
        case = _wh(n)
        case["orders"][0]["order_id"] = "renamed"
        case["amount_limits"]["Chile,SEA"] = 2010
    _save(_input(root, block), case)
    with pytest.raises(ValueError, match="collision"):
        module.audit(root)


@pytest.mark.parametrize(
    "wrong", ["duplicate", "extra", "split", "problem", "canary", "link"]
)
def test_fail_closed(study, wrong):
    module, root = study
    path = _input(root, "cv")
    if wrong == "duplicate":
        path.write_text('{"nodes": [], "nodes": []}')
    elif wrong == "extra":
        _save(path.with_name("02.json"), _cv(123))
    elif wrong == "split":
        (root / "inputs/cvrp/formal-data/1.vrp").unlink()
    elif wrong == "problem":
        _save(path, _wh(1))
    elif wrong == "canary":
        _save(
            path.parents[3] / "problem-v1.yaml",
            {
                "canary_case_path": "foreign.json",
                "development_regression_test_support_paths": [],
            },
        )
    else:
        path.unlink()
        path.symlink_to(_input(root, "wh"))
    with pytest.raises(ValueError):
        module.audit(root)


def test_recent_subject_only(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "p6_transfer_pilot")
    )
    from p6_choice_factorial import exposure

    monkeypatch.setattr(exposure, "RECENT", {"test": (1, 1, 1)})
    root = tmp_path / "v05-p6-test"
    _save(root / "operator/execution/batch-terminal.json", {})
    public = root / "runs/slot-01/public_research"
    _save(public / "materials/000001.input", _wh(1))
    for number, mode in ((1, "subject_run"), (2, "analysis")):
        folder = public / f"observation-{number:06}"
        _save(folder / "public_request.json", {"mode": mode})
        _save(folder / "input/instance.json", _wh(number))
    assert list(exposure._recent(tmp_path)) == [
        ("test/materials", _wh(1)),
        ("test/subjects", _wh(1)),
    ]
    (folder / "input/instance.json").unlink()
    with pytest.raises(ValueError, match="observation count"):
        list(exposure._recent(tmp_path))
