"""Allocation, controlled contrasts and access. Never draw the real sequence."""

import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from inquiry_plan import ARMS, CHECK, plan, templates
from stop_policy import check_argv

ROOT = CHECK / "test-only"


def test_balanced_and_paired():
    rows = plan(ROOT)["sequential_runs"]
    assert len(rows) == 16
    expected = {
        "cv-base": [1, 5, 9, 13],
        "wh-note": [2, 6, 14, 10],
        "cv-note": [3, 15, 11, 7],
        "wh-base": [4, 16, 8, 12],
    }
    orders = defaultdict(set)
    paths = set()
    totals = Counter()
    for pair, seq in expected.items():
        prior, *later = [rows[i - 1] for i in seq]
        assert prior["role"] == "prior" and prior["arm"] == pair.split("-")[1]
        assert prior["previous_library"] is None
        assert "--research-materials" not in prior["argv"]
        path = str(Path(prior["campaign_dir"]) / "public_research/continuity")
        paths.add(path)
        assert [r["arm"] for r in later] == ["base", "match", "guide"]
        for r in later:
            assert r["role"] == "current" and r["imported"]
            assert (
                r["previous_library"]
                == check_argv(r["argv"])["--research-materials"]
                == path
            )
            totals[r["arm"]] += r["sequence"]
        for r in [prior, *later]:
            assert r["pair"] == pair
            opts = check_argv(r["argv"])
            assert opts["--public-research"] == str(
                ROOT / "inputs" / (r["arm"] + ".json")
            )
            orders[r["problem"], r["role"]].add(opts["--source-tree"])
            assert r["question"].count("materials/") == 1
            assert set(r["environment"]).isdisjoint(
                {"SCION_API_KEY", "SCION_LLM_API_KEY"}
            )
            assert all(
                x not in r["question"]
                for x in [pair, "private", *filter(None, ARMS.values())]
            )
    assert len(paths) == len(orders) == 4
    assert all(len(v) == 1 for v in orders.values())
    assert totals == {"base": 42, "match": 42, "guide": 42}
    for problem, total in (("cvrp", 20), ("warehouse", 22)):
        for arm in ("base", "match", "guide"):
            assert (
                sum(
                    r["sequence"]
                    for r in rows
                    if r["problem"] == problem
                    and r["role"] == "current"
                    and r["arm"] == arm
                )
                == total
            )
    for key in ("environment", "question", "budget"):
        for problem in ("cvrp", "warehouse"):
            assert (
                len({json.dumps(r[key]) for r in rows if r["problem"] == problem}) == 1
            )


def test_switch_isolation(monkeypatch):
    from inquiry_plan import transfer

    def options(root):
        yield root / "inputs/public.json", b'{"other":true}'

    monkeypatch.setattr(transfer, "templates", options)
    configs = {p.stem: json.loads(body) for p, body in templates(ROOT)}
    assert configs["base"] == {"other": True}
    assert set(configs) == set(ARMS)
    for k, cfg in configs.items():
        assert cfg.pop("other") is True
        assert [i for i in cfg if cfg[i]] == ([ARMS[k]] if k != "base" else [])


def test_invalid_prior_template(monkeypatch):
    from inquiry_plan import transfer

    monkeypatch.setattr(
        transfer,
        "templates",
        lambda r: [(r / "inputs/public.json", b'{"public_abandon_note":true}')],
    )
    with pytest.raises(ValueError, match="unexpected template"):
        list(templates(ROOT))
