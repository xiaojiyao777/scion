"""Read the eight-slot ledger once. No process control, prompt output or provider traffic."""

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/clawd/research/scion-experiments/v05-p6-loop-sol62-20261226")


def read(path, default=None):
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return default
    return json.loads(content)


def snapshot(root=ROOT):
    logs = root / "operator/execution"
    plan = read(root / "run-plan.json")["sequential_runs"]
    rules = read(root / "operator/freeze.json")["rules"]
    terminal = read(logs / "batch-terminal.json")
    ledger = read(logs / ("results.json" if terminal else "dispositions-progress.json"))
    rows = (
        ledger["dispositions"]
        if ledger
        else read(root / "operator/initial-dispositions.json")
    )
    if [r["run_ref"] for r in rows] != [r["run_ref"] for r in plan] or len(rows) != 8:
        raise ValueError("allocation mismatch")
    closed = [r for r in rows if r["disposition"] != "not_run"]
    if rows[: len(closed)] != closed or (
        terminal
        and (
            terminal["started"] != len(closed)
            or terminal["dispositions"] != dict(Counter(r["disposition"] for r in rows))
        )
    ):
        raise ValueError("non-sequential or inconsistent terminal")
    issues = []
    calls = formal = captures = gaps = 0
    for row, state in zip(plan, closed):
        n = row["sequence"]
        item = read(logs / f"{n:02}.json")
        ev = item["evidence"]
        if (
            state != item["disposition"]
            or not ev["trace_budget_matches"]
            or not ev["terminal_projection_matches"]
            or ev.get("request_audit")
        ):
            issues.append([n, "terminal or trace evidence"])
        for key in ("physical_calls", "formal_evaluated_rounds"):
            value = state["costs"].get(key)
            if type(value) is not int or not 0 <= value <= row["budget"][key]:
                issues.append([n, key])
            elif key == "physical_calls":
                calls += value
            else:
                formal += value
        saved = read(logs / f"{n:02}.source.json", {})
        capture = (
            read(Path(saved["source_capture_ref"]))
            if saved.get("retention_status") == "recorded"
            else None
        )
        if not capture:
            issues.append([n, "source capture unavailable"])
        else:
            captures += 1
            gaps += len(capture["missing"])
    active = read(logs / "active-slot.json")
    if active:
        ref = active["run_ref"]
        if terminal or len(closed) >= 8 or ref != plan[len(closed)]["run_ref"]:
            raise ValueError(
                "active slot conflicts with ledger, recheck after transition"
            )
        folder = root / "runs" / ref
        traces = sorted((folder / "llm_traces").glob("*.json"))
        last = read(traces[-1], {}) if traces else {}
        public = folder / "public_research"
        active = {
            "run_ref": ref,
            "started_utc": active["started_utc"],
            "trace_records": len(traces),
            "latest": {
                k: last.get(k) for k in ("finished_at", "ok", "model", "error_type")
            },
            "retained_start": (
                public / "retained_sources/retained-000001/tree"
            ).is_dir(),
            "material_failure": (public / "material_failure.json").exists(),
        }
    disk = os.statvfs(root)
    free = disk.f_bavail * disk.f_frsize
    return {
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "generation_probe": read(logs / "health.json", {}).get("success"),
        "settled": len(closed),
        "settled_calls_known": calls,
        "formal_stages_known": formal,
        "captures": captures,
        "missing_capture_items": gaps,
        "issues": issues,
        "active": active,
        "terminal": terminal,
        "not_run": 8 - len(closed) if terminal else None,
        "free_gib": round(free / 2**30, 2),
        "free_inodes": disk.f_favail,
        "live_floor_ok": free >= rules["min_free_bytes"]
        and disk.f_favail >= rules["min_free_inodes"],
        "exposure_exit": read(root / "operator/exposure-after.exit"),
        "initial_packet": (root / "private/review/initial.json").is_file(),
        "dispatch_exit": read(root / "operator/dispatch.exit"),
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2))
