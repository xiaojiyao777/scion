"""Offline checks with synthetic tapes. No solver or generation request."""

import pytest
from wh_focus import TARGET, budget, compare, matrix, portfolio, validate


def test_fixed_pairs_and_limit():
    plan = matrix()
    assert len(plan) == budget().max_subject_runs == budget().max_checker_runs == 24
    for left, right in zip(plan[::2], plan[1::2], strict=True):
        assert left["trace"] is False and right == {**left, "trace": True}
        assert left["seconds"] == 2
        assert left["cap"] == (30 if left["case"] == "short" else 150)
    assert [(r["seed"], r["case"]) for r in plan[::2]] == [
        *((i, "short") for i in range(1, 7)),
        *((i, arm) for i in (1, 2) for arm in ("carry", "pool", "rng")),
    ]


def make_row(n, first=None):
    return {
        "subject_wall": 1,
        "subject_cpu": 0.5,
        "objective": TARGET if first else [2, 8400],
        "rounds": n,
        "updates": [{"round": first, "to": [*TARGET, 0]}] if first else [],
    }


@pytest.mark.parametrize(
    "hit,resets", [(None, [30, 60, 90, 120]), (30, []), (31, [30]), (91, [30, 60, 90])]
)
def test_only_reset_before_a_first_improvement(hit, resets):
    row = make_row(150, hit)
    tape = {"boundaries": [[i, 40] for i in (30, 60, 90, 120)], "resets": resets}
    item = {"case": "pool", "cap": 150}
    assert validate(tape, item, row) == tape
    with pytest.raises(ValueError, match="reset condition"):
        validate({**tape, "resets": [*resets, 150]}, item, row)
    with pytest.raises(ValueError, match="checkpoints"):
        validate({**tape, "boundaries": [[30, 40]]}, item, row)
    with pytest.raises(ValueError, match="incomplete work"):
        validate(tape, item, make_row(149))


def test_no_credit_for_unused_budget_or_for_earlier_miss():
    shorts = [make_row(30) for _ in range(5)]
    assert portfolio(shorts)["first_target_round_end"] is None
    shorts[1] = make_row(30, 3)
    shorts[2] = make_row(30, 1)
    result = portfolio(shorts)
    assert result["proposals"] == 6000
    assert result["first_target_round_end"] == 33 * 40
    assert result["subject_wall"] == 5
    with pytest.raises(ValueError, match="work differs"):
        portfolio(shorts[:-1])


def test_repeated_proposals_do_not_require_repeated_stale_count():
    def series(kind, n):
        return {
            "rounds": [
                {
                    "proposals": [i % 30 if kind == "rng" else i],
                    "stale": i + 1,
                    "objective": [2, 8400, 0],
                    "layout": [],
                }
                for i in range(n)
            ]
        }

    runs = {("short", i): make_row(30) for i in range(1, 6)}
    tapes = {("short", 1): series("short", 30)}
    for k in ("pool", "carry", "rng"):
        runs[k, 1] = make_row(150)
        tapes[k, 1] = series(k, 150)
    out = compare(runs, tapes, 1)
    assert out["rng_repeats_first_block"]
    assert out["first_difference"] == {"rng": 31, "pool": None}
    tapes["rng", 1]["rounds"][41]["layout"] = ["other"]
    assert not compare(runs, tapes, 1)["rng_repeats_first_block"]
    tapes["pool", 1]["rounds"][0]["proposals"] = []
    with pytest.raises(ValueError, match="prefix"):
        compare(runs, tapes, 1)


@pytest.mark.parametrize(
    "change",
    [
        {"offset": 1},
        {"ok": False},
        {"complete": False},
        {"ref": "other"},
        {"next_offset": 1},
        {"data": "YWI="},
    ],
)
def test_original_note_requires_actual_full_delivery(change):
    from wh_focus import delivered

    event = {
        "action": "read_research",
        "ok": True,
        "complete": True,
        "ref": "a",
        "offset": 0,
        "next_offset": 2,
        "total_bytes": 2,
        "encoding": "base64",
        "data": "YWM=",
    }
    delivered(event, "a", b"ac")
    with pytest.raises(ValueError, match="incomplete"):
        delivered({**event, **change}, "a", b"ac")
