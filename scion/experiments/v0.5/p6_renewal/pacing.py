"""Group boundaries only. No credentials, network calls, or changes to campaign budgets."""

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
    # The local proxy updates this cache from response headers. Never retrieve an
    # account identifier, account document, credential, prompt or response.
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
        conn.execute("PRAGMA query_only=ON")
        records = conn.execute("""
            SELECT json_extract(entry_json,'$.quotaFetchedAt'),
                   json_extract(entry_json,'$.cachedQuota.rate_limit.remaining_percent'),
                   json_extract(entry_json,'$.cachedQuota.rate_limit.reset_at'),
                   json_extract(entry_json,'$.cachedQuota.rate_limit.limit_window_seconds'),
                   json_extract(entry_json,'$.cachedQuota.secondary_rate_limit.remaining_percent'),
                   json_extract(entry_json,'$.cachedQuota.secondary_rate_limit.reset_at')
            FROM accounts WHERE status = 'active'
        """).fetchall()
    # This run was provisioned against a single weekly pool. No account switching.
    if len(records) != 1:
        raise ValueError("unexpected active pool")
    stamp, left, reset, window, secondary, second_reset = records[0]
    if window != WINDOW or not isinstance(stamp, str):
        raise ValueError("unknown quota window")
    measured = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if measured.tzinfo is None:
        raise ValueError("missing cache time zone")
    return {
        "measured": measured.timestamp(),
        "remaining": left,
        "reset": reset,
        "secondary": secondary,
        "secondary_reset": second_reset,
    }


def gate(sample, now):
    """Return the earliest safe time to reassess, or zero to admit this group."""
    measured = sample["measured"]
    if not math.isfinite(measured) or measured > now + 60:
        raise ValueError("invalid cached timestamp")
    until = 0
    for left, reset in (
        (sample["remaining"], sample["reset"]),
        (sample["secondary"], sample["secondary_reset"]),
    ):
        if type(left) not in (int, float) or not 0 <= left <= 100:
            raise ValueError("missing or invalid balance")
        if left >= MIN_REMAINING:
            continue
        if type(reset) is not int or not measured < reset <= measured + WINDOW + 300:
            raise ValueError("invalid reset time")
        until = max(until, reset + RESET_MARGIN)
    if until > now:
        return until
    # A cache can be stale after a long idle reset. Only the normal, budgeted
    # first group can refresh it. No hidden verification calls.
    if now - measured > MAX_AGE and not until:
        raise ValueError("stale usage")
    return 0


def wait_period(target, deadline, stop, guard):
    while True:
        reason = stop() or guard.pending_stop()
        if reason:
            return reason
        left = deadline - time.monotonic()
        delay = target - time.time()
        if left <= 0 or delay >= left:
            return "batch_wall_cap"
        if delay <= 0:
            return None
        time.sleep(min(60.0, delay))


def before_group(row, logs, deadline, stop, guard, previous):
    """Admit a complete triplet or leave the entire suffix unstarted."""
    index = row["sequence"]
    try:
        for attempt in (1, 2):
            reason = stop() or guard.pending_stop()
            if reason:
                return reason
            snapshot = quota()
            now = time.time()
            until = gate(snapshot, now)
            save(
                logs / f"{index:02}.quota-{attempt}.json",
                {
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
            reason = wait_period(until, deadline, stop, guard)
            if reason:
                return reason
    except (OSError, ValueError, TypeError, sqlite3.Error, OverflowError):
        return "formal_quota_observation_unavailable"


def wrap_callbacks(launch, collect, root, guard):
    from cold import compact_group

    rows = read(root / "run-plan.json")["sequential_runs"]
    overhead = {}
    last_seen = None

    def admit(row, logs, key, deadline, stop):
        nonlocal last_seen
        n = row["sequence"]
        if not 1 <= n <= len(rows) or rows[n - 1] != row:
            return None, "formal_unverified_group"
        if (n - 1) % 3 == 0:
            start = time.monotonic()
            reason = stop() or guard.pending_stop()
            if reason:
                return None, reason
            if n > 1:
                try:
                    reports = compact_group(
                        root,
                        rows[n - 4 : n - 1],
                        include_retained=True,
                        floor_bytes=guard.floor,
                        floor_inodes=guard.inode_floor,
                    )
                    if len(reports) != 3 or any(
                        report["sequence"] != original["sequence"]
                        or report["status"] not in {"archived", "reserved"}
                        for report, original in zip(reports, rows[n - 4 : n - 1], strict=True)
                    ):
                        return None, "formal_unverified_group"
                    save(logs / f"{n - 3:02}.archives.json", reports)
                except Exception as exc:  # noqa: BLE001 - record cold-storage errors without disclosing data
                    # Do not allow a compaction failure to bypass the carrier's not_run suffix.
                    save(logs / f"{n - 3:02}.archive-failure.json", {"type": type(exc).__name__})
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
                    "group_preparation_seconds": overhead[n],
                    "ready_utc": datetime.now(timezone.utc).isoformat(),
                },
            )
        # The serial carrier's original block, binding and active storage checks still run.
        return launch(row, logs, key, deadline, stop)

    def finish(row, code, elapsed, forced):
        extra = overhead.pop(row["sequence"], 0.0)
        record, evidence, metrics, reason = collect(row, code, max(0, elapsed - extra), forced)
        evidence["group_preparation_seconds"] = extra
        return record, evidence, metrics, reason

    return admit, finish
