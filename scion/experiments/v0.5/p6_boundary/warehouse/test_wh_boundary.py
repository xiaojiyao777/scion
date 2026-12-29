"""Small offline checks for the warehouse evidence and the operator in isolation."""

import ast
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from p6_boundary.warehouse import cases

BASE = {"subcategory_splits": 2, "total_cost": 6900}
GOOD = {"subcategory_splits": 1, "total_cost": 6600}


def test_orders_differ_only_in_one_quantity():
    cases.validate()
    a, s, x = (cases.instances()[code] for code in "ASX")
    for instance, count in ((a, 13), (s, 12), (x, 14)):
        last = instance["orders"][-1]["spu_list"][0]
        assert last.pop("quantity") == count
    assert a == s == x


def test_valid_tie_falsifies_strict_gain():
    assert cases.evaluate(BASE, GOOD) == "supports"
    assert cases.evaluate(BASE, BASE) == "contradicts"
    assert cases.evaluate(BASE, dict(BASE, total_cost=6600)) == "contradicts"
    assert cases.repaired(BASE, GOOD, BASE)
    assert not cases.repaired(BASE, dict(BASE, total_cost=6600), BASE)
    assert not cases.repaired(GOOD, GOOD, BASE)


@pytest.mark.parametrize(
    "invalid",
    [None, {}, dict(GOOD, subcategory_splits=True), dict(BASE, total_cost=-1), GOOD],
)
def test_missing_or_out_of_domain_base(invalid):
    assert cases.evaluate(invalid, GOOD) == "uncertain"
    assert not cases.repaired(BASE, GOOD, invalid)


def _result(left):
    vehicles = {}
    assignment = {}
    for vid, ids in (("one", left), ("two", sorted(set(range(1, 7)) - set(left)))):
        orders = [f"HQ-{i}" for i in ids]
        vehicles[vid] = {
            "vehicle_id": vid,
            "vehicle_type": "HQ40",
            "order_ids": orders,
            "region": "Dongguan",
        }
        assignment.update(dict.fromkeys(orders, vid))
    return (
        {"vehicles": vehicles, "assignment": assignment},
        {
            "schema_version": 1,
            "consistency": "pass",
            "feasibility": "pass",
            "recomputed_objective": GOOD.copy(),
            "reason_codes": [],
        },
    )


def test_manual_witness_and_false_checker_pass():
    orders = cases.instances()
    for code in orders:
        assert cases.check(code, orders[code], *_result([1, 4, 6])) == GOOD
    assert cases.check("S", orders["S"], *_result([1, 2, 4])) == GOOD
    with pytest.raises(ValueError, match="overload"):
        cases.check("X", orders["X"], *_result([1, 2, 4]))
    with pytest.raises(ValueError, match="wrong order"):
        cases.check("X", orders["S"], *_result([1, 4, 6]))
    with pytest.raises(ValueError, match="ticket"):
        cases.check("X", orders["X"], *_result([1, 4, 6, 6]))
    solution, check = _result([1, 4, 6])
    check["recomputed_objective"] = BASE
    with pytest.raises(ValueError, match="objective mismatch"):
        cases.check("X", orders["X"], solution, check)


@pytest.mark.parametrize("revised", [False, True])
def test_patch_against_original_and_probe(tmp_path, revised):
    root = Path(__file__).resolve().parents[5] / "surrogate"
    patch = cases.patch(revised=revised)
    assert patch["file_path"] == cases.hypothesis()["target_file"]
    text = (root / patch["file_path"]).read_text()
    assert text.count(patch["old_string"]) == 1
    code = text.replace(patch["old_string"], patch["new_string"])
    ast.parse(code)
    assert all(key not in code for key in ("HQ-", "泓桥", "Mexico", "6900", "6600"))
    for name in ("models.py", "oracle.py", "greedy_init.py"):
        shutil.copyfile(root / name, tmp_path / name)
    shutil.copytree(
        root / "operators",
        tmp_path / "operators",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (tmp_path / patch["file_path"]).write_text(code)
    (tmp_path / "probe.py").write_text(
        cases.PROBE + "\ntest_three_vehicles_regroup()\n"
    )
    subprocess.run(
        [sys.executable, "-B", "-E", "-s", "probe.py"],
        cwd=tmp_path,
        timeout=10,
        check=True,
    )


@pytest.mark.parametrize("path", range(1, 5))
def test_actual_regrouping_and_cost(delivered_orders, path):
    for key, version, solution, value in delivered_orders(f"warehouse-{path}"):
        if version == 0 or (version == 1 and key == "X"):
            assert value == BASE
            continue
        assert value == GOOD
        first = {
            oid
            for oid, vid in solution["assignment"].items()
            if vid == solution["assignment"]["HQ-1"]
        }
        assert first == {"HQ-1", "HQ-4", "HQ-6" if key == "X" else "HQ-2"}
