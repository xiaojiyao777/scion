import pytest
from postrun_loop import verify_delta
from reconcile_loop import bounds, contrasts
from replay_loop import compare, order, variants


def test_public_variants_and_even_order():
    cv = dict(variants("cv"))
    wh = dict(variants("wh"))
    assert list(cv) == ["main", "id", "load"] and list(wh) == [
        "main",
        "pack",
        "tiny",
        "extra",
    ]
    assert [v["id"] for v in cv["id"]["nodes"][1:]] == list(range(20, 0, -1))
    assert [cv[k]["nodes"][2]["demand"] for k in ("main", "load")] == [2, 7]
    assert [
        wh[k]["orders"][0]["spu_list"][1]["quantity"] for k in ("main", "extra")
    ] == [13, 14]
    assert order(1, 1) == order(2, 2) == ("base", "candidate")
    assert order(2, 1) == ("candidate", "base")


def test_lexicographic_and_missing():
    row = {
        "valid": True,
        "objective": {"subcategory_splits": 2, "total_cost": 100},
        "limits": {"cpu_seconds": 1},
    }
    b = dict(row, objective={"subcategory_splits": 1, "total_cost": 120})
    assert compare("wh", {"base": row, "candidate": b}) == "win"
    assert (
        compare("wh", {"base": row, "candidate": dict(b, valid=False)}) == "incomplete"
    )
    with pytest.raises(ValueError):
        compare("wh", {"base": row, "candidate": dict(b, limits={})})


def test_complete_tree_differences():
    r = "registry.yaml"
    a = {"f": b"old", r: b"operators: [{name: x, weight: 1}]"}
    b = {"f": b"new", r: b"operators: [{name: x, category: '', weight: 1}]"}
    assert verify_delta(a, b, {"f": b"new"}, "wh") == [r]
    with pytest.raises(ValueError):
        verify_delta(a, dict(b, extra=b"unseen"), {"f": b"new"}, "wh")
    with pytest.raises(ValueError):
        verify_delta(
            a,
            {**b, r: b"operators: [{name: x, category: '', weight: 2}]"},
            {"f": b"new"},
            "wh",
        )


def test_no_union_of_distinct_witnesses():
    assert bounds("yes", "yes", False) == bounds("yes", "no", False) == (0, 1)
    assert bounds("yes", "yes", True) == (1, 1)
    assert bounds("not_applicable", "not_applicable", False) == (0, 0)
    assert bounds("not_run", "not_run", False) == (0, 1)


def test_pairwise_bounds():
    base = dict.fromkeys("ABCD", (1, 1))
    grid = {"cv": base, "wh": dict(base, A=(0, 1))}
    assert contrasts(grid)["B-A"]["estimate_low_high"] == [0.5, 0.0, 0.5]
    assert contrasts(grid)["C-B"]["estimate_low_high"] == [0.0, 0.0, 0.0]
    with pytest.raises(ValueError):
        contrasts({"cv": base})


def test_raw_start_and_charge_must_match_public_record():
    from check_records import launched

    facts = {
        "mode": "analysis",
        "reason_code": "ANALYSIS_ERROR",
        "data": "invalid",
        "execution": "failed",
        "capture": "complete",
    }
    process = {"started": True, "cpu_seconds": 0.2}
    record = dict(facts, usage={"analysis": process, "total_wall_seconds": 0.5})
    usage = {
        "started_subjects": 0,
        "started_analyses": 1,
        "started_checkers": 0,
        "cpu_seconds": 0.2,
        "wall_seconds": 0.5,
    }
    public = dict(facts, usage=usage)
    assert launched(record, public)["started_analyses"] == 1
    with pytest.raises(ValueError):
        launched(record, dict(facts, usage=dict(usage, cpu_seconds=0.0)))
    process["started"] = False
    with pytest.raises(ValueError):
        launched(record, public)
