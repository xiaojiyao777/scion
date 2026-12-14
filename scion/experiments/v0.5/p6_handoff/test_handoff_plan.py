"""Exercise the matched design without a provider, live campaign or source files."""

import handoff_plan as h
import pytest


def test_counterbalance():
    assert h.allocation() == [("wh", "empty"), ("wh", "with"), ("cv", "with"), ("cv", "empty")]
    assert sorted(h.labels().values()) == [f"slot-{i:02}" for i in range(1, 5)]


@pytest.mark.parametrize("pair", ["cv", "wh"])
def test_matched_arms(monkeypatch, pair):
    row = {
        "pair": pair,
        "role": "empty",
        "run_ref": "slot-07",
        "argv": [
            "--provider-call-cap",
            "64",
            "--formal-stage-limit",
            "0",
            "--stop-on-proxy-unavailable",
        ],
        "campaign_dir": str(h.PRIOR / "runs/slot-07"),
        "previous_library": None,
    }
    template = {"sequential_runs": [row]}
    monkeypatch.setattr(h, "read", lambda path: template)
    monkeypatch.setattr(h, "cases", lambda: {pair: {"question": "current"}})
    a, b = (h.make_row(pair, role, 3) for role in ("with", "empty"))
    assert b["argv"] == [
        "--provider-call-cap",
        "144",
        "--formal-stage-limit",
        "1",
        "--stop-on-proxy-unavailable",
    ]
    assert a["argv"][-3:] == ["--research-materials", str(h.library(pair)), b["argv"][-1]]
    del a["argv"][-3:-1]
    assert a["campaign_dir"] == str(h.ROOT / "runs/slot-03")
    assert a["budget"]["outer_wall_seconds"] == 3600
    assert a["imported"] and not b["imported"]
    assert a["previous_library"] == str(h.library(pair)) and not b["previous_library"]
    a.update(imported=False, previous_library=None, role="empty")
    assert a == b


@pytest.mark.parametrize("change", [{"seed": 30}, {"public_args": {"time_limit_sec": 0.5}}])
def test_reject_wrong_public_conditions(monkeypatch, change):
    monkeypatch.setattr(
        h, "read", lambda path: dict({"seed": 29, "public_args": h.ARGS["cv"]}, **change)
    )
    with pytest.raises(AssertionError):
        h.cases()
