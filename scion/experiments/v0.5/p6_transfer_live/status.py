"""Read one snapshot. No model or solver access. Trace files are not billing records."""

import json
import os
import time
from collections import Counter
from pathlib import Path


def read(path):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}


def snapshot(root):
    log = root / "operator/execution"
    start = read(log / "start.json")
    plan = read(root / "run-plan.json")["sequential_runs"]
    names = [row["run_ref"] for row in plan]
    if names != [f"slot-{i:02}" for i in range(1, 13)] or (
        start and names != start["slots"]
    ):
        raise ValueError("allocation mismatch")
    end = read(log / "batch-terminal.json")
    progress = read(log / ("results.json" if end else "dispositions-progress.json"))
    rows = progress.get("dispositions", [])
    if [r["run_ref"] for r in rows] != names[: len(rows)] or (end and len(rows) != 12):
        raise ValueError("disposition order or coverage mismatch")
    settled = [r for r in rows if r["disposition"] != "not_run"]
    if end and (
        end["started"] != len(settled)
        or end["dispositions"] != Counter(r["disposition"] for r in rows)
        or settled != rows[: len(settled)]
    ):
        raise ValueError("inconsistent terminal")
    free_gib = free_inodes = None
    try:
        stat = os.statvfs(root)
        free_gib = round(stat.f_frsize * stat.f_bavail / 2**30, 2)
        free_inodes = stat.f_favail
    except OSError:
        pass
    result = {
        "status": end.get("status", "no_batch_terminal"),
        "stop_reason": (end or progress).get("stop_reason"),
        "stop_requested": (log / "stop-batch").exists(),
        "start_utc": start.get("utc"),
        "controller_pid": start.get("pid"),
        "route": read(log / "route.json").get("success"),
        "probe": read(log / "health.json").get("success"),
        "settled": len(settled),
        "dispositions": Counter(r["disposition"] for r in rows),
        "settled_research_upper": sum(
            r["admitted_dispatch_accounting_upper_bound"] for r in settled
        ),
        "free_GiB": free_gib,
        "free_inodes": free_inodes,
    }
    active = read(log / "active-slot.json")
    if active:
        name = active["run_ref"]
        if name not in names or end:
            raise ValueError("unexpected active slot")
        traces = sorted((root / "runs" / name / "llm_traces").glob("*.json"))
        last = {}
        if traces:
            try:
                last = read(traces[-1])
            except ValueError:
                pass  # Record may still be publishing.
        result["active"] = {
            "run_ref": name,
            "pid": active.get("pid"),
            "started_utc": active.get("started_utc"),
            "trace_files": len(traces),
            "last_trace_age_sec": round(time.time() - traces[-1].stat().st_mtime)
            if traces
            else None,
            "last_trace_ok": last.get("ok"),
            "requested_model": last.get("model"),
            "request_kind": last.get("request_kind"),
        }
    return result


if __name__ == "__main__":
    from pilot_plan import ROOT

    print(json.dumps(snapshot(Path(ROOT)), indent=2))
