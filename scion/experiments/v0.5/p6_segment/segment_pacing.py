"""Group admission for the independent 45-triplet segment. No provider calls."""

import json
import math
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DATABASE = Path("/home/clawd/research/codex-proxy/data/accounts.sqlite")
WINDOW = 7 * 86400
MIN_REMAINING = 15
MAX_AGE = 12 * 3600
RESET_MARGIN = 120


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def quota(db=DATABASE):
    """Project only cached window information for the single active account."""
    # SQLite json_extract maps both missing and null to None, and true to 1.
    # Distinguish an explicitly absent window from incomplete or malformed data.
    with closing(
        sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)
    ) as conn:
        conn.execute("PRAGMA query_only=ON")
        records = conn.execute("""
            SELECT json_extract(entry_json,'$.quotaFetchedAt'),
                   json_extract(entry_json,'$.cachedQuota.rate_limit.limit_window_seconds'),
                   CASE WHEN json_type(entry_json,'$.cachedQuota.rate_limit.remaining_percent')
                        IN ('integer','real')
                        THEN json_extract(entry_json,'$.cachedQuota.rate_limit.remaining_percent') END,
                   json_extract(entry_json,'$.cachedQuota.rate_limit.reset_at'),
                   json_type(entry_json,'$.cachedQuota.secondary_rate_limit'),
                   CASE WHEN json_type(entry_json,'$.cachedQuota.secondary_rate_limit.remaining_percent')
                        IN ('integer','real')
                        THEN json_extract(entry_json,'$.cachedQuota.secondary_rate_limit.remaining_percent') END,
                   json_extract(entry_json,'$.cachedQuota.secondary_rate_limit.reset_at')
            FROM accounts WHERE status = 'active'
        """).fetchall()
    if len(records) != 1:
        raise ValueError("unexpected active pool")
    stamp, window, left, reset, secondary_state, secondary, second_reset = records[0]
    if (
        window != WINDOW
        or secondary_state not in ("null", "object")
        or not isinstance(stamp, str)
    ):
        raise ValueError("unknown quota window")
    measured = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if measured.tzinfo is None:
        raise ValueError("missing cache time zone")
    return {
        "measured": measured.timestamp(),
        "window": window,
        "remaining": left,
        "reset": reset,
        "secondary_state": secondary_state,
        "secondary": secondary,
        "secondary_reset": second_reset,
    }


def gate(sample, now):
    """Return the earliest safe reassessment time or zero for admission."""
    measured = sample["measured"]
    if (
        type(measured) not in (float, int)
        or not math.isfinite(measured)
        or measured > now + 60
    ):
        raise ValueError("invalid cached timestamp")
    if sample.get("window") != WINDOW:
        raise ValueError("unknown quota window")
    windows = [(sample["remaining"], sample["reset"])]
    if sample.get("secondary_state") == "object":
        windows.append((sample["secondary"], sample["secondary_reset"]))
    elif sample.get("secondary_state") != "null" or (
        sample["secondary"] is not None or sample["secondary_reset"] is not None
    ):
        raise ValueError("unknown secondary window")
    until = 0
    for left, reset in windows:
        if type(left) not in (int, float) or not 0 <= left <= 100:
            raise ValueError("missing or invalid balance")
        if left >= MIN_REMAINING:
            continue
        if type(reset) is not int or not measured < reset <= measured + WINDOW + 300:
            raise ValueError("invalid reset time")
        until = max(until, reset + RESET_MARGIN)
    if until > now:
        return until
    # Only the first ordinary group after a known reset may refresh stale usage.
    if now - measured > MAX_AGE and not until:
        raise ValueError("stale usage")
    return 0


def _new_week(initial, snapshot, now):
    """A later cache timestamp alone does not show that the weekly limit changed."""
    reset = snapshot["reset"]
    return (
        snapshot["measured"] > initial["measured"]
        and type(initial["reset"]) is int
        and type(reset) is int
        and reset != initial["reset"]
        and now < reset <= snapshot["measured"] + WINDOW + 300
        and snapshot["remaining"] >= MIN_REMAINING
        and (
            snapshot["secondary_state"] == "null"
            or snapshot["secondary"] >= MIN_REMAINING
        )
    )


def wait_period(target, deadline, stop, guard, initial):
    """Recheck the local cache at most once per minute and at the original deadline."""
    latest = initial
    while True:
        reason = stop() or guard.pending_stop()
        if reason:
            return reason, None
        left = deadline - time.monotonic()
        delay = target - time.time()
        if left <= 0 or delay >= left:
            return "batch_wall_cap", None
        if delay > 0:
            time.sleep(min(60.0, delay))
            reason = stop() or guard.pending_stop()
            if reason or time.monotonic() >= deadline:
                return reason or "batch_wall_cap", None
        snapshot = quota()
        now = time.time()
        until = gate(snapshot, now)
        if snapshot["measured"] < latest["measured"] or (
            snapshot["measured"] == latest["measured"] and snapshot != latest
        ):
            return "formal_quota_window_unverified", None
        latest = snapshot
        if now >= target or (not until and _new_week(initial, snapshot, now)):
            # Reuse this observation for the second recorded check. Do not poll
            # again or move the original target if a new window is also low.
            return None, snapshot


def before_group(row, logs, deadline, stop, guard, previous):
    """Do not admit a second group using the same cache observation."""
    index = row["sequence"]
    try:
        snapshot = None
        for attempt in (1, 2):
            reason = stop() or guard.pending_stop()
            if reason or time.monotonic() >= deadline:
                return reason or "batch_wall_cap"
            if snapshot is None:
                snapshot = quota()
            now = time.time()
            until = gate(snapshot, now)
            save(
                logs / f"{index:02}.quota-{attempt}.json",
                {
                    "original_sequence": row["original_sequence"],
                    "sampled_at": now,
                    "cached": snapshot,
                    "wait_until": until or None,
                    "floor": MIN_REMAINING,
                    "deadline_monotonic": deadline,
                },
            )
            if previous is not None and snapshot["measured"] <= previous:
                return "formal_quota_window_unverified"
            if not until:
                return None
            if attempt == 2:
                return "formal_quota_window_unverified"
            reason, snapshot = wait_period(until, deadline, stop, guard, snapshot)
            if reason:
                return reason
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, OverflowError):
        return "formal_quota_observation_unavailable"


def wrap_callbacks(launch, collect, root, guard):
    from segment_cold import compact_group

    rows = read(root / "run-plan.json")["sequential_runs"]
    overhead = {}
    last_seen = None

    def admit(row, logs, key, deadline, stop):
        nonlocal last_seen
        n = row["sequence"]
        if (
            not 1 <= n <= len(rows)
            or row.get("original_sequence") != n + 165
            or rows[n - 1] != row
        ):
            return None, "formal_unverified_group"
        if (n - 1) % 3 == 0:
            start = time.monotonic()
            reason = stop() or guard.pending_stop()
            if reason or start >= deadline:
                return None, reason or "batch_wall_cap"
            if n > 1:
                block = rows[n - 4 : n - 1]
                try:
                    reports = compact_group(
                        root,
                        block,
                        include_retained=True,
                        floor_bytes=guard.floor,
                        floor_inodes=guard.inode_floor,
                    )
                    if len(reports) != 3 or any(
                        report["sequence"] != original["sequence"]
                        or report["run_ref"] != original["run_ref"]
                        or report["status"] != "archived"
                        for report, original in zip(reports, block, strict=True)
                    ):
                        return None, "formal_unverified_group"
                    save(logs / f"{n - 3:02}.archives.json", reports)
                except Exception as exc:  # noqa: BLE001 - keep the untouched suffix not_run
                    save(
                        logs / f"{n - 3:02}.archive-failure.json",
                        {"type": type(exc).__name__},
                    )
                    return None, "formal_group_archive_failure"
            reason = before_group(row, logs, deadline, stop, guard, last_seen)
            if reason:
                return None, reason
            sample = logs / f"{n:02}.quota-2.json"
            if not sample.exists():
                sample = logs / f"{n:02}.quota-1.json"
            last_seen = read(sample)["cached"]["measured"]
            reason = stop() or guard.pending_stop()
            if reason or time.monotonic() >= deadline:
                return None, reason or "batch_wall_cap"
            overhead[n] = time.monotonic() - start
            save(
                logs / f"{n:02}.admission.json",
                {
                    "original_sequence": row["original_sequence"],
                    "group_preparation_seconds": overhead[n],
                    "ready_utc": datetime.now(timezone.utc).isoformat(),
                },
            )
        return launch(row, logs, key, deadline, stop)

    def finish(row, code, elapsed, forced):
        extra = overhead.pop(row["sequence"], 0.0)
        record, evidence, metrics, reason = collect(
            row, code, max(0, elapsed - extra), forced
        )
        evidence["group_preparation_seconds"] = extra
        return record, evidence, metrics, reason

    return admit, finish
