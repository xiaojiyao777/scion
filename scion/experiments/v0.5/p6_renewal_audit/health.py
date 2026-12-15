"""Read operator state without starting, scoring, restoring or changing the formal study."""

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "p6_renewal"))
from pacing import gate, quota, read
from renewal_queue import ROOT

LOCAL = ZoneInfo("Asia/Shanghai")


def local(stamp):
    return datetime.fromtimestamp(stamp, LOCAL).isoformat(timespec="seconds")


def check(value, reason):
    if not value:
        raise ValueError(reason)


def missing_sources(campaign, missing):
    """Capture predates group compression. Attribute recorded gaps without restoring a tree."""
    if not missing:
        return []
    steps = read(campaign / "campaign_summary.json")["steps"]
    indexes = [
        read(p)
        for p in (campaign / "public_research/retained_sources").glob("*/source.json")
    ]
    result = []
    for item in missing:
        ref = item["original_ref"]
        path = Path(ref)
        if (
            path.parent != campaign / "candidate_workspaces"
            or path.name != item["role"]
        ):
            result.append("other")
            continue
        matching = []
        for step in steps:
            protocol = step.get("protocol_result")
            if (
                protocol
                and read(campaign / protocol["raw_metrics_ref"])["solver_workdirs"][
                    "candidate"
                ]
                == ref
            ):
                matching.append(step["decision"])
        linked = any(
            r.get("kind") == "accepted_head" and r.get("original_path") == ref
            for r in indexes
        )
        if not matching or matching[-1] != "abandon" or "promote" in matching:
            result.append("other")
        else:
            result.append(
                "abandoned_with_index" if linked else "abandoned_without_index"
            )
    return result


def snapshot():
    logs = ROOT / "operator/execution"
    plan = read(ROOT / "run-plan.json")["sequential_runs"]
    clock = read(logs / "batch-clock.json")
    terminal = logs / "batch-terminal.json"
    record = logs / (
        "results.json" if terminal.exists() else "dispositions-progress.json"
    )
    data = read(record)
    active = logs / "active-slot.json"
    current = read(active) if active.exists() else None
    rows = data["dispositions"]
    check(len(plan) == len(rows) == 300, "incomplete ledger")
    done = Counter()
    costs = Counter()
    problems, gaps, captures = [], [], 0
    for n, (row, state) in enumerate(zip(plan, rows, strict=True), 1):
        check(row["run_ref"] == state["run_ref"], "allocation drift")
        if state["disposition"] == "not_run":
            continue
        check(n == sum(done.values()) + 1, "nonsequential results")
        item = read(logs / f"{n:02}.json")
        check(item["disposition"] == state, "different terminal records")
        ev, usage = item["evidence"], state["costs"]
        done[state["terminal_reason"]] += 1
        for k in ("physical_calls", "formal_evaluated_rounds", "public_storage_bytes"):
            check(0 <= usage[k] <= row["budget"][k], f"{n} {k}")
            costs[k] += usage[k]
        if not (
            ev["trace_budget_matches"]
            and ev["terminal_projection_matches"]
            and len(state["trace_refs"]) == ev["trace_count"] == usage["physical_calls"]
            and all(Path(p).is_file() for p in state["trace_refs"] + ev["metric_refs"])
        ):
            problems.append([n, "terminal or trace"])
        binding = ev["durable_formal_inputs"]
        if not binding["durable_case_bytes_match_prelaunch"] or any(
            binding[k]
            for k in (
                "mismatched_side_resolutions",
                "unresolved_side_resolutions",
                "unverified_attempted_sides",
            )
        ):
            problems.append([n, "case binding"])
        costs["verified_case_sides"] += binding["matching_side_resolutions"]
        costs["provider_errors"] += len(ev["recorded_provider_errors"])
        receipt = read(logs / f"{n:02}.source.json")
        check(receipt["retention_status"] == "recorded", "unrecorded retention")
        capture = read(Path(receipt["source_capture_ref"]))
        captures += 1
        missing = missing_sources(Path(row["campaign_dir"]), capture["missing"])
        gaps.extend(missing)
        if "other" in missing:
            problems.append([n, "unexplained source gap"])
    archived = Counter()
    for i in range(1, captures + 1, 3):
        file = logs / f"{i:02}.archives.json"
        if not file.is_file():
            if captures >= i + 3 or (logs / f"{i + 3:02}.admission.json").exists():
                problems.append([i, "missing archive record"])
            continue
        group = read(file)
        check(len(group) == 3, "partial group")
        for n, item in enumerate(group, i):
            check(
                n == item["sequence"] and item["run_ref"] == rows[n - 1]["run_ref"],
                "volume order",
            )
            status = "reserved" if n in (4, 5, 6, 10, 11, 12) else "archived"
            check(item["status"] == status, "reservation mismatch")
            archived[status] += 1
            if status == "archived":
                path = Path(item["manifest"])
                check(
                    path.stat().st_size == item["manifest_bytes"]
                    and path.with_suffix(".tar.zst").stat().st_size
                    == item["archive_bytes"],
                    "volume or manifest size",
                )
                archived["allocated_bytes"] += item["allocated_bytes"]
                archived["stored_bytes"] += (
                    item["archive_bytes"] + item["manifest_bytes"]
                )
    active_info = None
    if current:
        row = plan[captures]
        check(row["run_ref"] == current["run_ref"], "slot changed during check")
        storage = logs / f"{captures + 1:02}.storage.json"
        traces = sorted((Path(row["campaign_dir"]) / "llm_traces").glob("*.json"))
        last = read(traces[-1]) if traces else {}
        active_info = {
            "sequence": captures + 1,
            "dispatch_records": len(traces),
            "last_trace": local(traces[-1].stat().st_mtime) if traces else None,
            "last_success": last.get("ok"),
            "model": last.get("model"),
            "storage": read(storage) if storage.exists() else None,
        }
    cache = quota()
    wait = gate(cache, time.time())
    disk = os.statvfs(ROOT)
    check(
        (read(active) if active.exists() else None) == current and data == read(record),
        "ledger changed during check",
    )
    return {
        "local": local(time.time()),
        "terminal": read(terminal) if terminal.exists() else None,
        "started_utc": clock["started_utc"],
        "settled": sum(done.values()),
        "reasons": done,
        "settled_costs": costs,
        "issues": problems,
        "study_issues": data["study_issues"],
        "captures": captures,
        "original_capture_gaps": Counter(gaps),
        "archive_checks": archived,
        "active": active_info,
        "disk_gib": round(disk.f_frsize * disk.f_bavail / 2**30, 2),
        "inodes": disk.f_favail,
        "cached_at": local(cache["measured"]),
        "remaining_pct": cache["remaining"],
        "reset": local(cache["reset"]) if cache["reset"] else None,
        "below_floor_until": local(wait) if wait else None,
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2, ensure_ascii=False))
