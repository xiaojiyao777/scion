"""Offline segment admission tests using only temporary files and a fake clock."""

import json
import sqlite3
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import segment_pacing as p

T0 = 1_800_000_000


def sample(**changes):
    return {
        "measured": T0 - 10,
        "window": p.WINDOW,
        "remaining": 100,
        "reset": T0 + 600,
        "secondary_state": "null",
        "secondary": None,
        "secondary_reset": None,
    } | changes


def database(tmp_path, *, change=None, active=1, stamp=None):
    db = tmp_path / "cache"
    cached = {
        "rate_limit": {
            "remaining_percent": 100,
            "reset_at": T0 + 600,
            "limit_window_seconds": p.WINDOW,
        },
        "secondary_rate_limit": None,
    }
    if change:
        change(cached)
    entry = {
        "quotaFetchedAt": stamp
        or datetime.fromtimestamp(T0 - 10, timezone.utc).isoformat(),
        "cachedQuota": cached,
        "unused": "sensitive",
    }
    conn = sqlite3.connect(db)
    conn.execute("create table accounts (status text, entry_json text)")
    conn.executemany(
        "insert into accounts values('active', ?)", [(json.dumps(entry),)] * active
    )
    conn.execute("insert into accounts values('disabled', 'ignored')")
    conn.commit()
    conn.close()
    return db


def test_weekly_explicit_null_is_not_a_fictitious_second_balance(tmp_path):
    db = database(tmp_path)
    before = db.read_bytes()
    result = p.quota(db)
    assert result == sample() and p.gate(result, T0) == 0
    assert db.read_bytes() == before


def test_real_secondary_applies(tmp_path):
    db = database(
        tmp_path,
        change=lambda c: c.update(
            secondary_rate_limit={"remaining_percent": 3, "reset_at": T0 + 900}
        ),
    )
    result = p.quota(db)
    assert result["secondary_state"] == "object" and result["secondary"] == 3
    assert p.gate(result | {"remaining": 14}, T0) == T0 + 1020


@pytest.mark.parametrize(
    "kwargs",
    [
        {"active": 0},
        {"active": 2},
        {"stamp": "2026-12-19T00:00:00"},
        {"change": lambda c: c.pop("secondary_rate_limit")},
        {"change": lambda c: c.update(secondary_rate_limit={})},
        {"change": lambda c: c.update(secondary_rate_limit=False)},
        {
            "change": lambda c: c.update(
                secondary_rate_limit={"remaining_percent": True}
            )
        },
        {"change": lambda c: c["rate_limit"].update(remaining_percent=True)},
        {"change": lambda c: c["rate_limit"].update(limit_window_seconds=18000)},
    ],
)
def test_missing_or_ambiguous_cache_is_rejected(tmp_path, kwargs):
    with pytest.raises(ValueError):
        p.gate(p.quota(database(tmp_path, **kwargs)), T0)


@pytest.mark.parametrize(
    "change",
    [
        {"remaining": None},
        {"remaining": True},
        {"remaining": 101},
        {"remaining": float("nan")},
        {"secondary": 100},
        {"secondary_state": "object", "secondary": -1},
        {"secondary_state": "object", "secondary": 1, "secondary_reset": None},
        {"remaining": 0, "reset": None},
        {"remaining": 0, "reset": T0 - 20},
        {"remaining": 2, "reset": T0 + p.WINDOW + 3600},
        {"measured": T0 + 61},
        {"measured": T0 - p.MAX_AGE - 1},
        {"window": None},
    ],
)
def test_invalid_samples(change):
    with pytest.raises(ValueError):
        p.gate(sample(**change), T0)


@pytest.fixture
def clock(monkeypatch):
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
    # No test, even on failure, should read the actual proxy cache.
    monkeypatch.setattr(p, "quota", lambda: pytest.fail("missing cache fixture"))
    return ticks


def guard(stop=lambda: None):
    return SimpleNamespace(floor=18 << 30, inode_floor=200000, pending_stop=stop)


def row(n):
    return {"sequence": n, "original_sequence": n + 165, "run_ref": f"test/{n}"}


def test_wait_early_recheck_only_on_complete_new_week(tmp_path, monkeypatch, clock):
    reads = []

    def cached():
        reads.append(clock[0])
        if clock[0] == 0:
            return sample(remaining=14)
        if clock[0] == 60:
            return sample(measured=T0 + 50)
        if clock[0] == 120:
            return sample(
                measured=T0 + 110,
                reset=T0 + 1000,
                secondary_state="object",
                secondary=14,
                secondary_reset=T0 + 360,
            )
        return sample(
            measured=T0 + 170,
            reset=T0 + 1000,
            remaining=15,
            secondary_state="object",
            secondary=15,
        )

    monkeypatch.setattr(p, "quota", cached)
    assert p.before_group(row(1), tmp_path, 800, lambda: None, guard(), None) is None
    assert reads == [0, 60, 120, 180]
    first = p.read(tmp_path / "01.quota-1.json")
    second = p.read(tmp_path / "01.quota-2.json")
    assert first["wait_until"] == T0 + 720
    assert second["wait_until"] is None and second["sampled_at"] == T0 + 180
    assert second["cached"]["remaining"] == second["floor"] == 15
    assert first["original_sequence"] == second["original_sequence"] == 166


@pytest.mark.parametrize(
    ("changed", "expected", "duration"),
    [
        (sample(remaining=14), None, 720),
        (sample(measured=T0 + 1), None, 720),
        (
            sample(measured=T0 + 1, remaining=14, reset=T0 + 1250),
            "formal_quota_window_unverified",
            720,
        ),
        (sample(measured=T0 + 1, reset=T0 + 1800), None, 60),
        (
            sample(measured=T0 - 15, reset=T0 + 1800),
            "formal_quota_window_unverified",
            60,
        ),
        (sample(reset=T0 + 1800), "formal_quota_window_unverified", 60),
        (
            sample(measured=T0 + 1, window=3600),
            "formal_quota_observation_unavailable",
            60,
        ),
        (
            sample(measured=T0 + 1, secondary_state="object"),
            "formal_quota_observation_unavailable",
            60,
        ),
    ],
)
def test_wait_recheck_limits(tmp_path, monkeypatch, clock, changed, expected, duration):
    monkeypatch.setattr(
        p, "quota", lambda: changed if clock[0] else sample(remaining=14)
    )
    assert (
        p.before_group(row(1), tmp_path, 900, lambda: None, guard(), None) == expected
    )
    assert clock == [duration]


@pytest.mark.parametrize("cause", ["operator_interrupt", "storage", "batch_wall_cap"])
def test_wait_respects_stop_and_storage_and_deadline(
    tmp_path, monkeypatch, clock, cause
):
    monkeypatch.setattr(p, "quota", lambda: sample(remaining=0))
    deadline = 720 if cause == "batch_wall_cap" else 2000
    space = guard(lambda: cause if cause == "storage" and clock[0] else None)
    reason = p.before_group(
        row(1),
        tmp_path,
        deadline,
        lambda: cause if cause == "operator_interrupt" and clock[0] else None,
        space,
        None,
    )
    assert reason == cause and clock == [0 if cause == "batch_wall_cap" else 60]


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        (None, None),
        ("cold", "formal_group_archive_failure"),
        ("wrong", "formal_unverified_group"),
        ("quota", "formal_quota_observation_unavailable"),
        ("stale", "formal_quota_window_unverified"),
        ("cancel", "operator_interrupt"),
        ("floor", "storage"),
        ("wall", "batch_wall_cap"),
    ],
)
def test_segment_callbacks(tmp_path, monkeypatch, clock, fault, reason):
    rows = [row(n) for n in range(1, 136)]
    p.save(tmp_path / "run-plan.json", {"sequential_runs": rows})
    archived, launched, queried = [], [], []

    def compact(root, block, **kwargs):
        assert kwargs == {
            "include_retained": True,
            "floor_bytes": 18 << 30,
            "floor_inodes": 200000,
        }
        assert root == tmp_path and block == rows[len(launched) - 3 : len(launched)]
        if fault == "cold":
            raise OSError("sensitive")
        archived.extend(block)
        clock[0] += 3
        reports = [dict(r, status="archived") for r in block]
        if fault == "wrong":
            reports[0]["run_ref"] = "wrong"
        return reports

    def cached():
        queried.append(len(launched))
        if fault == "quota" and launched:
            raise sqlite3.Error()
        return sample(measured=T0 if fault == "stale" else T0 + clock[0])

    def launch(current, logs, key, deadline, stop):
        launched.append(current)
        clock[0] += 4
        return 0, None

    def collect(current, code, elapsed, forced):
        return {"elapsed": elapsed}, {}, [], None

    monkeypatch.setitem(
        sys.modules, "segment_cold", SimpleNamespace(compact_group=compact)
    )
    monkeypatch.setattr(p, "quota", cached)
    space = guard(
        lambda: "storage" if fault == "floor" and len(launched) == 3 else None
    )
    call, finish = p.wrap_callbacks(launch, collect, tmp_path, space)
    assert call(
        row(1) | {"original_sequence": 1}, tmp_path, None, 1000, lambda: None
    ) == (None, "formal_unverified_group")
    for current in rows:
        n = current["sequence"]
        start = clock[0]
        code, stop = call(
            current,
            tmp_path,
            None,
            14 if fault == "wall" else 1000,
            lambda n=n: "operator_interrupt" if fault == "cancel" and n == 4 else None,
        )
        if reason and n == 4:
            assert (code, stop) == (None, reason)
            assert (
                launched == rows[:3] and not (tmp_path / "04.admission.json").exists()
            )
            if fault == "cold":
                assert p.read(tmp_path / "01.archive-failure.json") == {
                    "type": "OSError"
                }
            return
        assert (code, stop) == (0, None)
        record, evidence, _, _ = finish(current, code, clock[0] - start, stop)
        assert record["elapsed"] == 4
        assert evidence["group_preparation_seconds"] == (
            3 if n > 1 and n % 3 == 1 else 0
        )
    assert launched == rows and archived == rows[:-3]
    assert queried == list(range(0, 135, 3))
    assert len(list(tmp_path.glob("*.archives.json"))) == 44
    assert p.read(tmp_path / "133.admission.json")["original_sequence"] == 298
