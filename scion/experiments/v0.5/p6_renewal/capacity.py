"""Read-only P6 allocation scenarios. No solver, requests or retention actions."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

GIB = 1 << 30
ROOT = Path("/home/clawd/research/scion-experiments")
ORIGINAL = ROOT / "v05-p6-formal-sol62-20261206"
REPLICATION = ROOT / "v05-p6-formal-replication-sol62-20261208"
RENEWAL = ROOT / "v05-p6-formal-renewal-sol62-20261214"
RECOVERY = ROOT / "v05-p6-recovery-preflight-20261212"
RECENT = ROOT / "v05-p6-handoff-sol62-20261214"
REPORT = ROOT / "v05-p6-renewal-readiness-20261214"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def allocated(path):
    return path.lstat().st_blocks * 512


def plan(root):
    rows = read(root / "run-plan.json")["sequential_runs"]
    require(
        len(rows) == 300 and len({r["run_ref"] for r in rows}) == 300,
        "expected 300 slots",
    )
    for i, row in enumerate(rows, 1):
        require(row["sequence"] == i, "unexpected execution order")
    return rows


def p7_refs(root):
    return {
        r["campaign_ref"] for r in read(root / "p7-preallocation.json")["reservations"]
    }


def retained_citations(root):
    """Use the slim packet and original-path inventory, never open trace contents."""
    actual = root / "private/reviews/actual"
    evidence = actual / "packet/evidence"
    online = {
        p.relative_to(evidence).as_posix() for p in evidence.rglob("*") if p.is_file()
    }
    n = read(actual / "retention/compaction.json")["retained_online_evidence_files"]
    origins = {
        m["path"]: Path(m["origin"])
        for m in read(actual / "manifest.json")["mapping"]
        if m["path"] in online
    }
    require(len(origins) == len(online) == n, "incomplete online citation coverage")
    return set(origins.values())


def inventory(root, started):
    """Measure only the two closed campaign sets referenced by the recovery study."""
    terminal = read(root / "operator/execution/batch-terminal.json")
    require(
        terminal["started"] == started and terminal["stop_reason"],
        "unsettled campaign set",
    )
    rows = plan(root)[:started]
    protected = p7_refs(root)
    require(protected <= {r["run_ref"] for r in rows}, "missing P7 rows")
    citations = retained_citations(root)
    generations = []
    for row in rows:
        path = Path(row["campaign_dir"])
        require(
            path.parent == root / "campaigns" and path.resolve(strict=True) == path,
            "invalid campaign path",
        )
        generations.append(str(path))
    # GNU du counts allocated blocks, including small directories. No file contents.
    data = subprocess.check_output(
        ["du", "-x", "-B1", "--max-depth=2", "-0", "--", *generations]
    )
    sizes = {}
    for entry in data.rstrip(b"\0").split(b"\0"):
        size, path = entry.split(b"\t", 1)
        sizes[Path(os.fsdecode(path))] = int(size)
    totals, eligible = Counter(), Counter()
    campaigns = []
    for row in rows:
        path = Path(row["campaign_dir"])
        public = path / "public_research"
        traces = path / "llm_traces"
        runs = path.relative_to(root)
        pinned = [root / p for p in citations if p.is_relative_to(runs)]
        indices = set(public.glob("session-*-index.json"))
        trees = sum(
            sizes.get(path / part, 0)
            for part in ("champions", "candidate_workspaces", "workspaces", "archive")
        )
        groups = {
            "traces": sizes.get(traces, 0),
            "indices": sum(map(allocated, indices)),
            "public_other": sizes.get(public, 0) - sum(map(allocated, indices)),
            "trees": trees,
        }
        groups["retained_sources"] = sizes.get(public / "retained_sources", 0)
        groups["public_other"] -= groups["retained_sources"]
        groups["other"] = sizes[path] - sum(groups.values())
        require(min(groups.values()) >= 0, "inconsistent directory allocation")
        totals.update(groups)
        campaigns.append(groups)
        if row["run_ref"] not in protected:
            # Upper bounds only. Exclude P7 and direct initial-review citations.
            eligible.update(groups)
            for item in pinned:
                if item.parent == traces:
                    eligible["traces"] -= allocated(item)
                elif item in indices:
                    eligible["indices"] -= allocated(item)
                elif item.is_relative_to(public / "retained_sources"):
                    eligible["retained_sources"] -= allocated(item)
                elif item.is_relative_to(public):
                    eligible["public_other"] -= allocated(item)
                else:
                    require(
                        item.parent.name == "metrics"
                        or item.name == "campaign_summary.json",
                        "unexpected live citation",
                    )
                    eligible["other"] -= allocated(item)
    return {
        "started": started,
        "p7": len(protected),
        "categories_by_sequence": campaigns,
        "group_bytes": dict(totals),
        "excluding_p7_and_citations_bytes": dict(eligible),
    }


def measure():
    return {
        "measured_utc": datetime.now(timezone.utc).isoformat(),
        "original": inventory(ORIGINAL, 120),
        "replication": inventory(REPLICATION, 222),
    }


def tree_sizes():
    """Tree only. Keep the public projections, index and all source manifests online."""
    dirs = [Path(r["campaign_dir"]) for r in plan(REPLICATION)[:195]]
    names = {
        p: i
        for i, d in enumerate(dirs)
        for p in (d / "public_research/retained_sources").glob("retained-*/tree")
    }
    require(
        names and all(p.is_dir() and not p.is_symlink() for p in names),
        "missing public trees",
    )
    data = subprocess.check_output(
        ["du", "-x", "-B1", "-s", "-0", "--files0-from=-"],
        input=b"".join(os.fsencode(p) + b"\0" for p in names),
    )
    totals = [0] * len(dirs)
    for line in data.rstrip(b"\0").split(b"\0"):
        size, path = line.split(b"\t", 1)
        totals[names.pop(Path(os.fsdecode(path)))] += int(size)
    require(not names, "incomplete public tree inventory")
    return totals


def cell(row):
    return row["stratum"], row["arm"]


def samples(snapshot, public_trees):
    rows = plan(REPLICATION)
    logs = REPLICATION / "operator/execution"
    costs = read(logs / "results.json")["dispositions"]
    source = read(RECOVERY / "maintenance-20261212/copy-allocations-before.json")
    measured = snapshot["replication"]["categories_by_sequence"]
    history = defaultdict(list)
    for i, row in enumerate(rows[:195]):
        record = costs[i]
        require(
            row["run_ref"] == record["run_ref"] and record["disposition"] != "not_run",
            "history misalignment",
        )
        ev = read(logs / f"{i + 1:02d}.json")["evidence"]
        require(
            ev["trace_budget_matches"] and ev["terminal_projection_matches"],
            "slot not verified",
        )
        folder = Path(row["operator_source_retention_root"])
        copies = source[folder.name]
        log_bytes = sum(allocated(p) for p in logs.glob(f"{i + 1:02d}.*"))
        groups = measured[i]
        path = Path(row["campaign_dir"])
        keep_dirs = ("workspaces", "archive", "champions", "candidate_workspaces")
        require(
            all(not any((path / k).iterdir()) for k in ("workspaces", "archive")),
            "expected empty historical workspaces and archive",
        )
        trees = groups["trees"] - sum(
            allocated(path / k) for k in keep_dirs if (path / k).exists()
        )
        mirrors = copies - allocated(folder) - allocated(folder / "capture.json")
        require(
            min(mirrors, trees, public_trees[i]) >= 0
            and public_trees[i] <= groups["retained_sources"],
            "unaccounted source tree allocation",
        )
        history[cell(row)].append(
            {
                "traces": groups["traces"],
                "indices": groups["indices"],
                "trees": trees,
                "copies": mirrors,
                "retained_sources": public_trees[i],
                "raw": sum(groups.values()) + copies + log_bytes,
                "blind": ev["incremental_review_copy_reserve_bytes"],
                "costs": record["costs"],
            }
        )
    require(
        len(history) == 12
        and all(16 <= len(values) <= 17 for values in history.values()),
        "wrong pre-incident strata",
    )
    return history


def check_plan(rows, protected):
    require(
        len(rows) == 300
        and len(protected) == 6
        and protected <= {r["run_ref"] for r in rows},
        "incomplete renewal or missing P7 reservations",
    )
    for start in range(0, 300, 3):
        group = rows[start : start + 3]
        require(
            len({r["block_ref"] for r in group}) == 1
            and len({r["stratum"] for r in group}) == 1
            and {r["arm"] for r in group} == set("ABC"),
            "invalid triplet",
        )
        expected = GIB * (4 if group[0]["stratum"].endswith("/diagnostic") else 7)
        require(allowance(group) == expected, "unexpected group allowance")
    counts = Counter(map(cell, rows))
    require(len(counts) == 12 and set(counts.values()) == {25}, "unbalanced 300")


def allowance(rows):
    return sum(r["budget"]["public_storage_bytes"] + GIB for r in rows)


def floor(blind):
    return 18 * GIB + max(0, blind - 10 * GIB)


def bytes_for_slot(item, policy):
    # Each percentage includes metadata and remaining warm exceptions.
    to_archive = sum(item[k] for k in policy)
    archive = sum(math.ceil(item[k] * percent / 100) for k, percent in policy.items())
    primary = to_archive - (item["copies"] if "copies" in policy else 0)
    packet = primary - (item["trees"] if "trees" in policy else 0)
    return {
        "raw": item["raw"],
        "blind": item["blind"],
        "archived": archive,
        "restore": to_archive,
        "settled": item["raw"] - to_archive + archive,
        "primary": primary,
        "packet": packet,
    }


def forecast(rows, history, protected, summary, policy):
    """A triplet stays warm through terminal accounting and full independent extraction."""
    used = blind = admission = verification = primary = packet = raw = max_restore = 0
    volume_check = max_public = 0
    for start in range(0, len(rows), 3):
        group = rows[start : start + 3]
        warm = compressed = restore = settled = largest_slot = 0
        for i, row in enumerate(group):
            allowance_now = allowance(group if i == 0 else [row])
            need = used + warm + floor(blind) + allowance_now
            if need > admission:
                admission, peak_slot = need, start + i + 1
            # pacing.py closes the preceding group before the next group's first
            # launch. There is no automatic cold pass after the terminal group.
            keep = row["run_ref"] in protected or start + 3 >= len(rows)
            mode = {} if keep else policy
            vals = [bytes_for_slot(item, mode) for item in history[cell(row)]]
            amounts = {k: summary([v[k] for v in vals]) for k in vals[0]}
            warm += amounts["raw"]
            blind += amounts["blind"]
            compressed += amounts["archived"]
            restore += amounts["restore"]
            largest_slot = max(largest_slot, amounts["restore"])
            max_public = max(max_public, amounts["packet"])
            settled += amounts["settled"]
            primary += amounts["primary"]
            packet += amounts["packet"]
        verification = max(
            verification, used + warm + compressed + restore + floor(blind)
        )
        # cold.make_volume checks 2 * budget(one slot) before compression. Sensitivity
        # at 3 times measured allocation plus 2 MiB for each transient extraction.
        spare = 2 * (3 * largest_slot + (2 << 20)) if largest_slot else 0
        volume_check = max(
            volume_check, used + warm + compressed + spare + floor(blind)
        )
        max_restore = max(max_restore, restore)
        used += settled
        raw += warm
    # The 10 GiB reserve already covers the projected blind packet up to 10 GiB.
    # Restore the native blind packet inputs before export. Other audits may need more.
    closeout = used + floor(blind)
    streamed = closeout + max_restore
    full = closeout + primary
    native = closeout + packet
    before_packet = native + (3 * max_public + (2 << 20) if max_public else 0)
    return {
        "raw": math.ceil(raw),
        "settled": math.ceil(used),
        "blind": math.ceil(blind),
        "admission": math.ceil(admission),
        "peak_slot": peak_slot,
        "verification": math.ceil(verification),
        "full_primary_closeout": math.ceil(full),
        "one_group_closeout": math.ceil(streamed),
        "native_packet_closeout": math.ceil(native),
        "packet_restore": math.ceil(packet),
        "one_group_scratch": math.ceil(max_restore),
        "full_restore": math.ceil(primary),
        "volume_check": math.ceil(volume_check),
        "packet_restore_check": math.ceil(before_packet),
        "peak_with_native_packet": math.ceil(
            max(admission, verification, volume_check, before_packet)
        ),
        "peak_with_full_restore": math.ceil(
            max(admission, verification, volume_check, full)
        ),
        "peak_with_group_reads": math.ceil(
            max(admission, verification, volume_check, streamed)
        ),
    }


def demand(history, rows, summary):
    result = {}
    for k in ("physical_calls", "outer_wall_seconds", "input_tokens", "output_tokens"):
        samples_by_cell = {
            c: [s["costs"][k] for s in pool if s["costs"][k] is not None]
            for c, pool in history.items()
        }
        available = [v for pool in samples_by_cell.values() for v in pool]
        result[k] = {
            "known_rows": len(available),
            "observed_sum": sum(available),
            "estimate_among_known": math.ceil(
                sum(summary(samples_by_cell[cell(r)]) for r in rows)
            )
            if all(samples_by_cell.values())
            else None,
        }
    return result


def supply():
    logs = RECENT / "operator/execution"
    terminal = read(logs / "batch-terminal.json")
    totals = read(RECENT / "private/outcomes.json")["totals"]
    require(
        terminal["started"] == 4
        and terminal["stop_reason"] is None
        and terminal["admitted_dispatch_accounting_upper_bound"]
        == totals["physical_calls"],
        "unexpected handoff terminal",
    )
    probes = []
    for folder in (RECENT, ROOT / "v05-p6-choice-sol62-20261214"):
        health = read(folder / "operator/execution/health.json")
        probes.append(
            {
                key: health[key]
                for key in (
                    "model",
                    "started_utc",
                    "finished_utc",
                    "dispatches_upper_bound",
                    "success",
                )
            }
        )
    errors = [
        read(logs / f"{i:02d}.json")["evidence"]["recorded_provider_errors"]
        for i in range(1, 5)
    ]
    return dict(
        handoff_finished_utc=terminal["finished_utc"],
        prior_probe_records=probes,
        handoff_error_slots=sum(map(bool, errors)),
        sustained_capacity_proven=False,
        **{
            k: totals[k]
            for k in (
                "physical_calls",
                "input_tokens",
                "output_tokens",
                "outer_wall_seconds",
            )
        },
    )


def host():
    fs = os.statvfs(RENEWAL)
    sockets = subprocess.check_output(["ss", "-Hltn", "sport = :8080"])
    return {
        "sample_utc": datetime.now(timezone.utc).isoformat(),
        "available_bytes": fs.f_bavail * fs.f_frsize,
        "available_inodes": fs.f_favail,
        "device": RENEWAL.stat().st_dev,
        "read_only": bool(fs.f_flag & os.ST_RDONLY),
        "loopback_listening": b"127.0.0.1:8080" in sockets,
    }


def calibration(observations, rows):
    require(
        len(observations) == 12 and len({s["cell"] for s in observations}) == 12,
        "expected one archived example per cell",
    )
    for item, row in zip(observations, rows[:12], strict=True):
        require(
            item["sequence"] == row["sequence"]
            and item["cell"] == " ".join(cell(row))
            and item["historical_allocation"] == item["measured_allocation"] > 0,
            "invalid sampling frame",
        )
    ratios = [s["charged_bytes"] / s["historical_allocation"] for s in observations]
    return {
        "minimum": min(ratios),
        "maximum": max(ratios),
        "total_ratio": sum(s["charged_bytes"] for s in observations)
        / sum(s["historical_allocation"] for s in observations),
        "max_restore_ratio": max(
            s["restore"] / s["historical_allocation"] for s in observations
        ),
    }


def report():
    snap = read(REPORT / "inventory.json")
    history = samples(snap, read(REPORT / "tree-sizes.json"))
    rows, protected = plan(RENEWAL), p7_refs(RENEWAL)
    check_plan(rows, protected)
    replay = read(RECOVERY / "storage-replay.json")
    policy = read(REPLICATION / "operator/deployment.json")["storage"]
    require(
        (
            policy["active_available_floor_bytes"],
            policy["minimum_review_and_p7_reserve_bytes"],
            policy["private_live_headroom_per_slot_bytes"],
            policy["active_available_inode_floor"],
        )
        == (18 * GIB, 10 * GIB, GIB, 200_000),
        "changed guard",
    )
    old_rows, old_p7 = plan(REPLICATION), p7_refs(REPLICATION)
    variants = {
        "unchanged": {},
        "copies": {"copies": 10},
        "copies_traces_indices": {"copies": 10, "traces": 20, "indices": 20},
        "copies_and_branches": {"copies": 10, "trees": 10},
        **{
            f"source_trees_{n}pct": {"copies": n, "trees": n, "retained_sources": n}
            for n in (5, 8, 10, 12, 15, 20)
        },
    }
    projections = {}
    for label, fn in (("mean_per_cell", mean), ("maximum_per_cell", max)):
        old = forecast(old_rows, history, old_p7, fn, {})
        for key, ref in (
            ("raw", "projected_slot_allocations_gib"),
            ("blind", "blind_reserve_gib"),
            ("admission", "peak_required_free_at_first_admission_gib"),
        ):
            require(
                round(old[key] / GIB, 4) == replay[label][ref],
                "original replay changed",
            )
        projections[label] = {
            "demand": demand(history, rows, fn),
            "original_admission": old["admission"],
            "scenarios": {
                k: forecast(rows, history, protected, fn, v)
                for k, v in variants.items()
            },
        }
    sample = host()
    peaks = projections["maximum_per_cell"]["scenarios"]
    return {
        "scope": "Offline scenarios, no launch, no changes to archives. Storage units are allocated bytes.",
        "target": str(RENEWAL),
        "inventory_utc": snap["measured_utc"],
        "host": sample,
        "prior_supply": supply(),
        "compression_sample": calibration(
            read(REPORT / "ratios.json")["rows"], old_rows
        ),
        "starts": 0,
        "requests": 0,
        "raw_slots_sampled": 195,
        "ceiling": read(RENEWAL / "run-plan.json")["ceiling"],
        "first_triplet_required": floor(0) + allowance(rows[:3]),
        "minimum_inodes": policy["active_available_inode_floor"],
        "protected_sequences": [
            r["sequence"] for r in rows if r["run_ref"] in protected
        ],
        "archive_percent_including_metadata": variants,
        "projections": projections,
        "estimated_headroom_after_staging": {
            k: sample["available_bytes"] - v["peak_with_native_packet"]
            for k, v in peaks.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory",
        action="store_true",
        help="one-time metadata baseline before archiving",
    )
    args = parser.parse_args()
    if args.inventory:
        REPORT.mkdir(exist_ok=True)
        for name, collect in (
            ("inventory.json", measure),
            ("tree-sizes.json", tree_sizes),
        ):
            with (REPORT / name).open("x") as output:
                print(json.dumps(collect(), indent=2), file=output)
    else:
        print(json.dumps(report(), indent=2))
