"""No live account or provider, no real group archives or sleeps."""

import json
import sqlite3
import sys
from types import SimpleNamespace

import pacing as p
import pytest

T0 = 1_800_000_000


def sample(**kw):
    values = {
        "measured": T0 - 10,
        "remaining": 40,
        "reset": T0 + 600,
        "secondary": 100,
        "secondary_reset": None,
    }
    return values | kw


def test_cache_read_only(tmp_path):
    db = tmp_path / "cache"
    conn = sqlite3.connect(db)
    conn.execute("create table accounts (status text, entry_json text)")
    doc = {
        "quotaFetchedAt": "2026-12-14T12:59:21.304Z",
        "cachedQuota": {
            "rate_limit": {
                "remaining_percent": 45,
                "reset_at": 1797689565,
                "limit_window_seconds": 604800,
            },
            "secondary_rate_limit": {"remaining_percent": 100, "reset_at": None},
        },
        "unused": "private",
    }
    conn.execute("insert into accounts values('active',?)", (json.dumps(doc),))
    conn.commit()
    before = db.read_bytes()
    result = p.quota(db)
    assert db.read_bytes() == before and "private" not in str(result)
    assert result["remaining"] == 45 and result["secondary"] == 100
    conn.execute("insert into accounts select * from accounts")
    conn.commit()
    conn.close()
    with pytest.raises(ValueError):
        p.quota(db)


@pytest.mark.parametrize(
    "change",
    [
        {"remaining": None},
        {"remaining": True},
        {"remaining": 101},
        {"remaining": float("nan")},
        {"secondary": -1},
        {"remaining": 0, "reset": None},
        {"remaining": 0, "reset": T0 - 20},
        {"remaining": 2, "reset": T0 + p.WINDOW + 3600},
        {"measured": T0 + 300},
        {"measured": T0 - p.MAX_AGE - 1},
    ],
)
def test_unknown_windows(change):
    with pytest.raises(ValueError):
        p.gate(sample(**change), T0)


def test_threshold_and_secondary():
    assert not p.gate(sample(remaining=p.MIN_REMAINING), T0)
    assert p.gate(sample(remaining=12, secondary=4, secondary_reset=T0 + 800), T0) == T0 + 920
    assert p.gate(sample(remaining=0), T0 + 720) == 0


def guard_obj(reason=None):
    return SimpleNamespace(floor=18 << 30, inode_floor=200000, pending_stop=lambda: reason)


def sim(monkeypatch):
    ticks = [0]
    monkeypatch.setattr(
        p,
        "time",
        SimpleNamespace(
            monotonic=lambda: ticks[0],
            time=lambda: T0 + ticks[0],
            sleep=lambda x: ticks.__setitem__(0, ticks[0] + x),
        ),
    )
    return ticks


def test_wait_is_bounded(monkeypatch):
    clock = sim(monkeypatch)
    assert p.wait_period(T0 + 200, 180, lambda: None, guard_obj()) == "batch_wall_cap"
    assert p.wait_period(T0 + 10, 180, lambda: None, guard_obj("floor")) == "floor"
    assert clock == [0]
    assert (
        p.wait_period(T0 + 200, 500, lambda: "interrupt" if clock[0] else None, guard_obj())
        == "interrupt"
    )
    assert clock == [60]


def test_unchanged_snapshot_after_readmission(monkeypatch, tmp_path):
    clock = sim(monkeypatch)
    monkeypatch.setattr(p, "quota", lambda: sample(remaining=10))
    assert p.before_group({"sequence": 1}, tmp_path, 2000, lambda: None, guard_obj(), None) is None
    assert clock == [720]
    assert (
        p.before_group({"sequence": 4}, tmp_path, 2000, lambda: None, guard_obj(), T0 - 10)
        == "formal_quota_window_unverified"
    )


@pytest.mark.parametrize("fault", ["normal", "cold", "cache", "cancel", "floor", "day"])
def test_triplet_before_next_spawn(tmp_path, monkeypatch, fault):
    clock = sim(monkeypatch)
    events = []
    rows = [{"sequence": n} for n in range(1, 7)]
    p.save(tmp_path / "run-plan.json", {"sequential_runs": rows})

    def archive(root, block, **kwargs):
        assert kwargs == {"include_retained": True, "floor_bytes": 18 << 30, "floor_inodes": 200000}
        assert block == rows[:3]
        events.append("archive")
        if fault == "cold":
            raise OSError("missing")
        clock[0] += 3
        return [dict(r, status="archived") for r in block]

    def quota():
        events.append("quota")
        if fault == "cache":
            raise sqlite3.Error()
        return sample(remaining=1)

    monkeypatch.setitem(sys.modules, "cold", SimpleNamespace(compact_group=archive))
    monkeypatch.setattr(p, "quota", quota)

    def launch(row, logs, key, deadline, stop):
        events.append(row["sequence"])
        return 0, None

    def collect(row, code, duration, forced):
        return {"elapsed": duration}, {}, [], None

    call, finish = p.wrap_callbacks(
        launch, collect, tmp_path, guard_obj("floor" if fault == "floor" else None)
    )
    code, reason = call(
        rows[3],
        tmp_path,
        None,
        90 if fault == "day" else 2000,
        lambda: "cancel" if fault == "cancel" else None,
    )
    if fault == "normal":
        assert (code, reason) == (0, None) and events == ["archive", "quota", "quota", 4]
        record, evidence, _, _ = finish(rows[3], code, 725, None)
        assert record["elapsed"] == 5 and evidence["group_preparation_seconds"] == 720
        assert call(rows[4], tmp_path, None, 2000, lambda: None) == (0, None)
        assert events == ["archive", "quota", "quota", 4, 5]
        assert finish(rows[4], 0, 17, None)[0]["elapsed"] == 17
    else:
        expected = {
            "cold": "formal_group_archive_failure",
            "cache": "formal_quota_observation_unavailable",
            "cancel": "cancel",
            "floor": "floor",
            "day": "batch_wall_cap",
        }
        assert code is None and reason == expected[fault] and 4 not in events
