"""Synthetic negative controls. No access to study material or execution service."""

import json

import pytest
from wh_probe import checked, inspect, matrix, reconcile
from wh_trace import replay


@pytest.fixture
def tape():
    old = [2, 8400, 0]
    new = [1, 6600, 0]
    return {
        "initial": old,
        "layout": ["old"],
        "stop": "cap",
        "rounds": [
            {
                "proposals": [["x", None, None], ["y", old, None]],
                "layout": ["old"],
                "objective": old,
                "stale": 1,
            },
            {
                "proposals": [["x", new, ["first"]], ["y", new, ["second"]]],
                "layout": ["first"],
                "objective": new,
                "stale": 0,
            },
        ],
    }


def outcomes(tape):
    return replay(
        tape, cap=2, limit=30, width=2, names={"x", "y"}, final=[1, 6600], layout=["first"]
    )


def test_first_retained_proposal_and_unaccepted_tie(tape):
    (update,) = outcomes(tape)["updates"]
    assert update["round"] == 2 and update["operation"] == "x"
    assert update["ties"] == [[1, "x"], [2, "y"]]


@pytest.mark.parametrize(
    "fault", ["rejected", "falsified", "tie", "early", "clock", "counter", "short", "unknown"]
)
def test_replay_fails_closed(tape, fault):
    a, b = tape["rounds"]
    if fault == "rejected":
        b["proposals"] = [["x", None, None], ["y", None, None]]
    if fault == "falsified":
        a["objective"] = [1, 6600, 0]
    if fault == "tie":
        b["layout"] = ["second"]
    if fault == "early":
        tape["stop"] = "stagnation"
    if fault == "clock":
        tape["stop"] = "deadline"
    if fault == "counter":
        b["stale"] = 1
    if fault == "short":
        b["proposals"].pop()
    if fault == "unknown":
        b["proposals"][0][0] = "z"
    with pytest.raises(ValueError):
        outcomes(tape)


def test_prefix_excludes_unmatched_comparison(tape):
    rows = {i: tape for i in range(1, 17)}
    rows[13] = {**tape, "layout": ["other"]}
    with pytest.raises(ValueError, match="prefix"):
        reconcile(rows)


@pytest.fixture
def observation(tmp_path):
    def put(file, data):
        path = tmp_path / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    instance = {"orders": [{"id": "one"}]}
    args = {"max_iterations": 1, "time_limit_sec": 2}
    sol = {"vehicles": {"a": {"vehicle_type": "T10", "region": "x", "order_ids": ["one"]}}}
    score = {"subcategory_splits": 0, "total_cost": 1800}
    put(
        "record.json",
        {
            "execution": "completed",
            "capture": "complete",
            "data": "valid",
            "reason_code": "COMPLETED",
            "usage": {x: {"started": True} for x in ("subject", "checker")},
        },
    )
    put(
        "input/request.json",
        {
            "instance": instance,
            "seed": 17,
            "public_args": args,
            "source_config": {"operator_selection": "registry"},
            "schema_version": 1,
        },
    )
    put("input/instance.json", instance)
    put(
        "subject.result",
        {
            "outcome": "returned",
            "solution": sol,
            "reported_objective": score,
            "diagnostics": {
                "operator_selection": "registry",
                "config": {
                    "max_iterations": 1,
                    "time_limit_seconds": 2,
                    "random_seed": 17,
                    "no_improve_limit": 30,
                    "pool_size": 40,
                },
            },
        },
    )
    put("checker_input/request.json", {"solution": sol, "instance": instance})
    put(
        "checker.result",
        {"feasibility": "pass", "consistency": "pass", "recomputed_objective": score},
    )
    return tmp_path, instance, args


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("input/instance.json", {"orders": [{"id": "two"}]}),
        ("input/request.json", {"seed": 18}),
        ("record.json", {"reason_code": "OUTPUT_LIMIT"}),
        ("checker_input/request.json", {"solution": {"vehicles": {}}}),
        ("checker.result", {"consistency": "fail"}),
        ("checker.result", {"recomputed_objective": {"subcategory_splits": 1, "total_cost": 1800}}),
    ],
)
def test_substituted_evidence(observation, name, change):
    folder, instance, args = observation
    checked(folder, instance, 17, args)
    path = folder / name
    path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
    with pytest.raises(ValueError):
        checked(folder, instance, 17, args)


def test_wrong_config_and_changed_instrumented_solution(observation):
    folder, instance, args = observation
    with pytest.raises(ValueError, match="config mismatch"):
        checked(folder, instance, 17, args, limit=200)
    with pytest.raises(ValueError, match="instrumentation changed"):
        inspect(folder, {}, matrix()[1], instance, {"objective": [1, 6600]})


def test_stale_limit_must_end_search(tape):
    with pytest.raises(ValueError, match="ran after stagnation"):
        replay(tape, cap=2, limit=1, width=2, names={"x", "y"}, final=[1, 6600], layout=["first"])


def test_counterfactual_changes_only_stagnation():
    baseline, longer = matrix()[18], matrix()[24]
    assert baseline["limit"] == 30 and longer["limit"] == 200
    assert {**baseline, "limit": 200, "pair": 13} == longer
    assert len(matrix()) == 32


def test_replay_requires_paired_source(observation):
    folder, instance, _ = observation
    with pytest.raises(ValueError, match="source drift"):
        inspect(folder, {"subject": {"solver.py": b"different"}}, matrix()[0], instance, None)
