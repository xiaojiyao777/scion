"""Static CVRP witnesses and failure cases. No research or solver dispatch."""

from pathlib import Path

import pytest
from p6_boundary.cvrp import cases
from p6_choice_factorial.cvrp import order

from scion.problems import cvrp


def _witness(code, name, distance):
    data = cases.instances()[code]
    routes = [
        sorted(g, key=lambda k: data["nodes"][k]["x"]) for g in order._COVERS[name]
    ]
    checker = {
        "schema_version": 1,
        "feasibility": "pass",
        "consistency": "pass",
        "reason_codes": [],
        "recomputed_objective": _objective(distance),
    }
    return data, {"routes": routes}, checker


def _objective(distance):
    return {"fleet_violation": 0, "routes": 12, "total_distance": float(distance)}


def test_matched_followup_orders():
    cases.validate()
    main, support, counter = cases.instances().values()
    for case, radii in [
        (main, [1058, 952, 414, 304]),
        (support, [952, 1058, 304, 414]),
        (counter, [304, 414, 952, 1058]),
    ]:
        assert [case["nodes"][k]["x"] - 18 for k in [35, 19, 6, 36]] == radii
        assert case | {"nodes": main["nodes"]} == main
        for point, original in zip(case["nodes"], main["nodes"], strict=True):
            assert point | {"x": original["x"]} == original
    support["nodes"][0]["x"] += 1
    assert main["nodes"][0] == counter["nodes"][0] == cases.instances()["S"]["nodes"][0]


@pytest.mark.parametrize(
    "code,base,draft,direction",
    [
        ("A", 22292, 19540, "supports"),
        ("S", 22292, 19572, "supports"),
        ("X", 20440, 21520, "contradicts"),
    ],
)
def test_feasible_covers_in_both_directions(code, base, draft, direction):
    before = cases.check(code, *_witness(code, "交错", base))
    after = cases.check(code, *_witness(code, "按行", draft))
    assert cases.evaluate(before, after) == direction
    assert cases.evaluate(after, before) != direction
    assert cases.evaluate(before, before) == "uncertain"
    assert cases.repaired(after, before, before) == (draft > base)
    assert not cases.repaired(after, after, before)


def test_check_requires_matching_instance_and_real_route_cost():
    data, solution, checker = _witness("X", "按行", 21520)
    with pytest.raises(ValueError, match="order"):
        cases.check("S", data, solution, checker)
    with pytest.raises(ValueError, match="checker"):
        cases.check("X", data, solution, dict(checker, feasibility="fail"))
    # Correct customers but an unnecessarily long tour. Reject the old
    # distance, then retain the new feasible result even though it is off-plan.
    route = solution["routes"][0]
    a, b, c = route
    route[:] = [b, a, c]
    with pytest.raises(ValueError, match="checker"):
        cases.check("X", data, solution, checker)
    actual = 21520 + 2 * (data["nodes"][b]["x"] - data["nodes"][a]["x"])
    assert actual > 21520
    checker["recomputed_objective"] = _objective(actual)
    assert cases.check("X", data, solution, checker) == _objective(actual)


def test_bad_customer_or_load_does_not_count_as_a_counterexample():
    data, solution, checker = _witness("S", "按行", 19572)
    r1, r2 = solution["routes"][:2]
    r1[0], r2[0] = r2[0], r1[0]
    with pytest.raises(ValueError, match="load"):
        cases.check("S", data, solution, checker)
    r1[0] = r2[0]
    with pytest.raises(ValueError, match="coverage"):
        cases.check("S", data, solution, checker)
    r1[0] = True
    with pytest.raises(ValueError, match="coverage"):
        cases.check("S", data, solution, checker)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        None,
        dict(_objective(100), routes=11),
        dict(_objective(100), fleet_violation=False),
        dict(_objective(100), total_distance=True),
        _objective(-1),
        _objective(float("nan")),
        _objective(float("inf")),
    ],
)
def test_incomparable_and_partial_repair(bad):
    before, after = _objective(20440), _objective(21520)
    assert cases.evaluate(before, bad) == cases.evaluate(bad, before) == "uncertain"
    assert not cases.repaired(after, bad, before)
    assert not cases.repaired(after, _objective(21000), before)


def test_single_file_edits_share_target_and_development_test():
    target = cases.hypothesis()["target_file"]
    original = (Path(cvrp.__file__).parent / target).read_text()
    proposal, revision = cases.patch(), cases.patch(revised=True)
    assert proposal != revision
    for patch in (proposal, revision):
        assert patch["file_path"] == target
        assert original.count(patch["old_string"]) == 1
        compile(
            original.replace(patch["old_string"], patch["new_string"]), target, "exec"
        )
    compile(cases.PROBE, "public_development_test.py", "exec")


@pytest.mark.parametrize("path", range(1, 5))
def test_actual_cover_and_route_cost(delivered_orders, path):
    for key, version, solution, value in delivered_orders(f"cvrp-{path}"):
        name = "交错" if version == 0 or (version == 2 and key == "X") else "按行"
        assert frozenset(map(frozenset, solution["routes"])) == order._COVERS[name]
        assert value["total_distance"] == order.costs(cases.instances()[key])[name]
