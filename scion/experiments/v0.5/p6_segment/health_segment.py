"""Read the two operator ledgers. No provider calls, recovery or scoring."""

import json
import os
import shutil
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path("/home/clawd/research/scion-experiments")
ORIGINAL = BASE / "v05-p6-formal-renewal-sol62-20261214"
SEGMENT = BASE / "v05-p6-renewal-segment-sol62-20261219"
LOG = Path("operator/execution")
LOCAL = ZoneInfo("Asia/Shanghai")
COSTS = ("physical_calls", "formal_evaluated_rounds", "public_storage_bytes")


def read(path):
    return json.loads(path.read_bytes())


def optional(path):
    return read(path) if path.exists() else None


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ledger(logs, plan, states, terminal):
    costs, reasons, retention, issues = (
        Counter(dict.fromkeys(COSTS, 0)),
        Counter(),
        Counter(),
        [],
    )
    settled = 0
    for n, (row, state) in enumerate(zip(plan, states, strict=True), 1):
        check(
            row["run_ref"] == state["run_ref"] and row["sequence"] == n,
            "allocation drift",
        )
        if state["disposition"] == "not_run":
            continue
        check(n == settled + 1, "nonsequential ledger")
        item = read(logs / f"{n:02}.json")
        check(state == item["disposition"], "different terminal records")
        settled = n
        reasons[state["terminal_reason"]] += 1
        ev = item["evidence"]
        for k in COSTS:
            v = state["costs"].get(k)
            if type(v) is not int or not 0 <= v <= row["budget"][k]:
                issues.append([n, k])
            else:
                costs[k] += v
        if not (
            ev["trace_budget_matches"]
            and ev["terminal_projection_matches"]
            and len(state["trace_refs"])
            == ev["trace_count"]
            == state["costs"]["physical_calls"]
        ):
            issues.append([n, "inconsistent trace or terminal"])
        costs["provider_error_entries"] += len(ev["recorded_provider_errors"])
        saved = optional(logs / f"{n:02}.source.json")
        if saved and saved["retention_status"] == "recorded":
            capture = read(Path(saved["source_capture_ref"]))
            retention["captures"] += 1
            retention["capture_gaps"] += len(capture["missing"])
        else:
            issues.append([n, "missing capture"])
    if terminal:
        check(terminal["started"] == settled, "terminal count mismatch")
    for first in range(1, settled + 1, 3):
        report = optional(logs / f"{first:02}.archives.json")
        if report is None:
            if (
                settled >= first + 3
                or (logs / f"{first + 3:02}.admission.json").exists()
            ):
                issues.append([first, "missing group archive"])
            continue
        check(len(report) == 3 and first + 2 <= settled, "partial archive group")
        for n, entry in enumerate(report, first):
            check(
                entry["sequence"] == n and entry["run_ref"] == plan[n - 1]["run_ref"],
                "archive order",
            )
            retention[entry["status"]] += 1
            if entry["status"] == "archived":
                path = Path(entry["manifest"])
                check(
                    path.stat().st_size == entry["manifest_bytes"]
                    and path.with_suffix(".tar.zst").stat().st_size
                    == entry["archive_bytes"],
                    "volume size",
                )
                retention["stored_bytes"] += (
                    entry["manifest_bytes"] + entry["archive_bytes"]
                )
    return {
        "settled": settled,
        "settled_costs": costs,
        "reasons": reasons,
        "retention": retention,
        "terminal": terminal,
        "issues": issues,
    }


def activity(logs, row, active):
    check(row["run_ref"] == active["run_ref"], "unexpected active slot")
    n = row["sequence"]
    traces = sorted((Path(row["campaign_dir"]) / "llm_traces").glob("*.json"))
    latest = read(traces[-1]) if traces else {}
    result = {
        "sequence": n,
        "original_sequence": row["original_sequence"],
        "dispatch_records": len(traces),
        "last_trace": latest.get("finished_at"),
        "last_success": latest.get("ok"),
        "model": latest.get("model"),
        "storage": optional(logs / f"{n:02}.storage.json"),
    }
    for path in reversed(traces):
        data = latest if path == traces[-1] else read(path)
        if data.get("ok") is True:
            result["last_success_at"] = data["finished_at"]
            break
    if not traces:
        result["quota"] = optional(logs / f"{n:02}.quota-2.json") or optional(
            logs / f"{n:02}.quota-1.json"
        )
    return result


def snapshot(original=ORIGINAL, segment=SEGMENT):
    prior, logs = original / LOG, segment / LOG
    clock = read(prior / "batch-clock.json")
    deadline = clock["deadline_monotonic"]
    duration = deadline - clock["start_monotonic"]
    check(duration == 1_350_000, "original clock changed")
    end = datetime.fromisoformat(clock["started_utc"]) + timedelta(seconds=duration)
    out = {
        "local": datetime.now(LOCAL).isoformat(timespec="seconds"),
        "deadline_monotonic": deadline,
        "original_deadline": end.astimezone(LOCAL).isoformat(),
        "hours_left": round((deadline - time.monotonic()) / 3600, 2),
        "disk_gib": round(shutil.disk_usage(original).free / 2**30, 2),
        "inodes": os.statvfs(original).f_favail,
    }
    terminal = optional(prior / "batch-terminal.json")
    if not terminal:
        check(not logs.exists(), "second execution before original terminal")
        return dict(out, phase="awaiting_original_terminal")
    plan = read(original / "run-plan.json")["sequential_runs"]
    check(len(plan) == len({r["run_ref"] for r in plan}) == 300, "invalid allocation")
    states = read(prior / "results.json")["dispositions"]
    front = ledger(prior, plan, states, terminal)
    check(
        front["settled"] == 165
        and terminal["stop_reason"] == "operator_interrupt"
        and all(r["terminal_reason"] == "operator_interrupt" for r in states[165:])
        and not (prior / "active-slot.json").exists(),
        "invalid segment boundary",
    )
    out.update(original=front, original_not_run=135)
    if not (logs / "batch-start.json").exists():
        return dict(out, phase="awaiting_segment_start")
    check(
        read(segment / "operator/original-batch-clock.json") == clock,
        "different original clock",
    )
    rows = read(segment / "run-plan.json")["sequential_runs"]
    check(
        read(logs / "batch-start.json")["planned_rows"] == len(rows) == 135,
        "wrong segment size",
    )
    for n, (row, old) in enumerate(zip(rows, plan[165:], strict=True), 1):
        check(
            row["sequence"] == n
            and row["original_sequence"] == old["sequence"] == n + 165
            and row["run_ref"] == old["run_ref"]
            and row["budget"] == old["budget"]
            and not Path(old["campaign_dir"]).exists(),
            "unexpected segment allocation or duplicate execution",
        )
    terminal = optional(logs / "batch-terminal.json")
    record = logs / ("results.json" if terminal else "dispositions-progress.json")
    data = optional(record)
    active = optional(logs / "active-slot.json")
    if data is None:
        check(not terminal, "terminal without results")
        states = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in rows]
    else:
        states = data["dispositions"]
    tail = ledger(logs, rows, states, terminal)
    n = tail["settled"]
    check(not active or (not terminal and n < len(rows)), "inconsistent active marker")
    current = activity(logs, rows[n], active) if active else None
    if terminal:
        phase = "segment_stopped" if terminal["stop_reason"] else "segment_terminal"
        check(
            terminal["stop_reason"] or n == len(rows), "partial terminal without stop"
        )
    elif current:
        phase = (
            "dispatch_observed"
            if current["dispatch_records"]
            else "awaiting_first_trace"
        )
    else:
        phase = "between_slots" if n else "awaiting_first_slot"
    check(
        optional(record) == data
        and optional(logs / "active-slot.json") == active
        and optional(logs / "batch-terminal.json") == terminal,
        "ledger changed during read",
    )
    return dict(
        out,
        phase=phase,
        segment=tail,
        total_settled=165 + n,
        active=current,
        total_settled_costs=front["settled_costs"] + tail["settled_costs"],
    )


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2, ensure_ascii=False))
