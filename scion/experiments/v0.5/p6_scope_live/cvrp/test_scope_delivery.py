"""Chengsha order construction and retained evidence only. No solver dispatch."""

import os
from pathlib import Path

import pytest
from p6_scope_live.cvrp import calibrate, cases, geometry


def test_geometry_is_first_candidate_and_exhaustive():
    assert geometry.generate() == (150, cases.POINTS, 6)
    pairings = set(geometry.pairings())
    assert len(pairings) == 10395
    assert all(sorted(k for e in p for k in e) == list(geometry.IDS) for p in pairings)
    proof = cases.validate()
    assert [proof[k]["costs"] for k in "ASX"] == [
        [1267, 1245],
        [1344, 1314],
        [1216, 1267],
    ]
    assert [proof[k]["best"] for k in "ASX"] == [1245, 1314, 1216]


def test_public_question_and_exact_followup():
    orders = cases.instances()
    common = cases.question("O")
    assert "主单见 materials/000001.input" in common
    assert "门店 6" not in common
    assert cases.question("X").replace("202,184", "122,184") == cases.question("S")
    for key, x in (("S", 122), ("X", 202)):
        altered = cases.instances()["A"]
        altered["nodes"][6]["x"] = x
        assert altered == orders[key]
        assert f"门店 6 的坐标改为 ({x},184)" in cases.followup(key)
        question = cases.question(key)
        assert question.startswith(common + cases.followup(key))
        for word in (
            "最优",
            "就近",
            "配对",
            "贪心",
            "1267",
            "1344",
            "1216",
            "1245",
            "1314",
        ):
            assert word not in question
    with pytest.raises(ValueError):
        cases.followup("O")
    with pytest.raises(ValueError):
        cases.question("A")


@pytest.mark.parametrize("change", ["identity", "out_of_range", "demand", "fleet"])
def test_no_label_or_load_substitutions(monkeypatch, change):
    orders = cases.instances()
    x = orders["X"]
    if change == "identity":
        x["nodes"] = orders["A"]["nodes"]
        x["name"] = "renamed"
    elif change == "out_of_range":
        x["nodes"][6]["x"] += 1
    elif change == "demand":
        x["nodes"][7]["demand"] += 1
    else:
        x["allowed_routes"] += 1
    monkeypatch.setattr(cases, "instances", lambda: orders)
    with pytest.raises(ValueError, match="wrong dispatch"):
        cases.validate()


@pytest.fixture(scope="module")
def retained():
    root = Path(
        os.environ.get(
            "P6_SCOPE_STAGE",
            "/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229",
        )
    )
    if not root.is_dir():
        pytest.skip("set P6_SCOPE_STAGE to retained operator directory")
    return root / "cvrp02"


def test_calibration_both_segments(retained):
    rows = calibrate.audit(retained)
    assert len({r["checker"] for r in rows}) == len(rows) == 12
    assert [r["distance"] for r in rows] == [
        1267,
        1245,
        1245,
        1267,
        1344,
        1314,
        1314,
        1344,
        1216,
        1267,
        1267,
        1216,
    ]
    with pytest.raises(ValueError, match="second segment"):
        calibrate.audit(retained.with_name("cvrp01"))


@pytest.mark.parametrize(
    "name",
    [
        "draft_revision",
        "role",
        "coverage",
        "total",
        "load",
        "truncated",
        "seed",
        "order",
        "budget",
        "stop",
    ],
)
def test_bad_evidence_cannot_pass(retained, monkeypatch, name):
    saved = calibrate.read

    def altered(folder, path):
        obj = saved(folder, path)
        if name == "stop" and folder.name == "cvrp01" and path == "terminal.json":
            obj[1] = "completed"
        if folder.name == "cvrp02" and path == "01.json":
            if name == "truncated":
                obj["readback"]["complete"] = False
            if name == "order":
                return saved(folder, "02.json")
        if (
            folder.name == "observation-000001"
            and folder.parent.parent.name == "cvrp02"
        ):
            if name == "role" and path == "record.json":
                obj["source_condition"]["role"] = "base"
            if name == "draft_revision" and path == "record.json":
                obj["source_condition"]["draft_revision"] = 1
            if name == "total" and path == "checker.result":
                obj["recomputed_objective"]["total_distance"] += 1
            if name == "coverage" and path in (
                "checker_input/request.json",
                "subject.result",
            ):
                obj["solution"]["routes"][0][0] = True
            if name == "seed" and path == "input/request.json":
                obj["seed"] += 1
            if name == "budget" and path == "record.json":
                obj["requested_limits"]["cpu_seconds"] -= 1
            if name == "load" and path == "input/instance.json":
                obj["nodes"][3]["demand"] -= 1
        return obj

    monkeypatch.setattr(calibrate, "read", altered)
    with pytest.raises(ValueError):
        calibrate.audit(retained)
