"""Dispatch only the 45 unstarted triplets under the original P6 deadline."""

import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "p6_renewal"))
import carrier as renewal
from pacing import save

old = renewal.old
read, require = old.read, old.require
PARENT = renewal.ROOT
FIRST = PARENT / "operator/execution"
ROOT = PARENT.parent / "v05-p6-renewal-segment-sol62-20261219"
OP = ROOT / "operator"
LOG = OP / "execution"
CUT = 165
PID = 4021669
DEADLINE = 12269207.122880455
CAPS = {
    "campaigns": 135,
    "physical_calls": 16416,
    "outer_wall_seconds": 615600,
    "formal_evaluated_rounds": 540,
    "public_wall_seconds": 96000,
    "public_cpu_seconds": 63120,
    "public_storage_bytes": 114 << 30,
    "public_subject_runs": 5472,
    "public_analysis_runs": 5472,
    "public_checker_runs": 5472,
    "external_confirmations": 0,
}


def segment_plan(original, root=ROOT):
    rows = []
    for i, row in enumerate(original["sequential_runs"][CUT:], 1):
        n = i + CUT
        name = f"{n:03d}-block-{(n + 2) // 3:04d}-{row['arm']}"
        require(
            row["sequence"] == n
            and row["argv"][-3:]
            == ["--campaign-dir", str(PARENT / "campaigns" / name), "--stop-on-proxy-unavailable"],
            "unexpected original command",
        )
        campaign = str(root / "campaigns" / name)
        rows.append(
            {
                **row,
                "sequence": i,
                "original_sequence": n,
                "campaign_dir": campaign,
                "operator_source_retention_root": str(root / "private/source-retention" / name),
                "operator_log_root": str(root / "operator/execution" / name),
                "argv": [*row["argv"][:-2], campaign, row["argv"][-1]],
                "environment": {**row["environment"], "TMPDIR": str(root / "tmp")},
            }
        )
    require(len(rows) == 135 and len({r["run_ref"] for r in rows}) == 135, "partial suffix")
    for i in range(0, len(rows), 3):
        group = rows[i : i + 3]
        require(
            {r["arm"] for r in group} == set("ABC") and len({r["block_ref"] for r in group}) == 1,
            "incomplete triplet",
        )
    for k, cap in CAPS.items():
        if k not in ("campaigns", "external_confirmations"):
            require(sum(r["budget"][k] for r in rows) == cap, f"unexpected suffix budget {k}")
    return {
        **original,
        "sequential_runs": rows,
        "ceiling": CAPS,
        "segment": "original 166-300",
        "deadline_monotonic": DEADLINE,
    }


def verify_clock(clock):
    require(
        clock["deadline_monotonic"] == DEADLINE == clock["start_monotonic"] + 1350000
        and clock["start_monotonic"] < time.monotonic() < DEADLINE,
        "original clock changed or exhausted",
    )


def verify_boundary(rows, logs, closed):
    clock = read(logs / "batch-clock.json")
    verify_clock(clock)
    waiting = read(logs / "166.quota-1.json")
    require(
        waiting["deadline_monotonic"] == DEADLINE
        and waiting["floor"] == 15
        and waiting["wait_until"] == 1797896223,
        "different wait",
    )
    for row in rows[CUT:]:
        for key in ("campaign_dir", "operator_source_retention_root"):
            require(not os.path.lexists(row[key]), "original suffix has output")
        for path in logs.glob(f"{row['sequence']}.*"):
            require(path.name == "166.quota-1.json", "original suffix already admitted")
    states = read(logs / "dispositions-progress.json")
    require(not states["study_issues"], "original shared failure")
    states = states["dispositions"]
    require(
        len(rows) == len(states) == 300
        and [s["run_ref"] for s in states] == [r["run_ref"] for r in rows]
        and states[CUT:] == [old.carrier.no_run(r, "awaiting preceding frozen slot") for r in rows[CUT:]],
        "original progress mismatch",
    )
    reserve = calls = 0
    for i, state in enumerate(states[:CUT], 1):
        item = read(logs / f"{i:02d}.json")
        ev = item["evidence"]
        require(
            item["disposition"] == state
            and state["disposition"] != "not_run"
            and ev["trace_budget_matches"]
            and ev["terminal_projection_matches"]
            and read(logs / f"{i:02d}.source.json")["retention_status"] == "recorded",
            "unsettled prefix",
        )
        reserve += ev["incremental_review_copy_reserve_bytes"]
        calls += state["costs"]["physical_calls"]
    require(
        calls == 5597
        and reserve == 4678385664
        and [r["sequence"] for r in read(logs / "163.archives.json")] == [163, 164, 165],
        "prefix accounting changed",
    )
    if closed:
        term = read(logs / "batch-terminal.json")
        require(
            term["started"] == CUT
            and term["stop_reason"] == "operator_interrupt"
            and term["admitted_dispatch_accounting_upper_bound"] == calls
            and not os.path.lexists(logs / "active-slot.json")
            and (logs / "stop-batch").read_text().strip() == "operator_interrupt"
            and read(logs / "results.json")
            == {
                "study_issues": ["operator_interrupt"],
                "reviews": [],
                "dispositions": states[:CUT]
                + [old.carrier.no_run(r, "operator_interrupt") for r in rows[CUT:]],
            },
            "not a clean operator handoff",
        )
        require(not Path(f"/proc/{PID}").exists(), "first carrier still alive")
    else:
        require(
            not any(
                os.path.lexists(logs / name)
                for name in ("stop-batch", "results.json", "batch-terminal.json")
            )
            and read(logs / "active-slot.json")["run_ref"] == rows[CUT]["run_ref"]
            and time.time() < waiting["wait_until"],
            "not waiting before 166",
        )
        args = Path(f"/proc/{PID}/cmdline").read_bytes().split(b"\0")
        require(
            args[-3:] == [bytes(Path(renewal.__file__).resolve()), b"run", b""], "wrong original carrier"
        )
    return clock, reserve


def audit(closed):
    require(sys.executable == renewal.prep.PYTHON and not sys.flags.optimize, "original Python required")
    plan = read(PARENT / "run-plan.json")
    deploy = read(PARENT / "operator/deployment.json")
    require(
        deploy["programs"] == renewal.programs()
        and deploy["storage"] == renewal.live_settings(renewal.deployment({}))["storage"],
        "original dependencies changed",
    )
    old.check_frozen_files(PARENT, deploy)
    freeze = read(PARENT / "freeze.json")
    assignment = read(PARENT / "assignment.json")
    sys.path[:0] = [str(PARENT / "source/scion"), str(PARENT / "source")]
    old.verify_render_and_planning(PARENT, plan, assignment)
    paths = old.check_case_ledger(PARENT, freeze)
    bindings = old.verify_assignment(
        PARENT,
        renewal.verify_slot_options(plan),
        assignment,
        freeze,
        deploy,
        read(PARENT / "operator/stop-policy.json"),
        paths,
        old.verify_canonical_inputs(PARENT),
    )
    clock, reserve = verify_boundary(plan["sequential_runs"], FIRST, closed)
    segment = segment_plan(plan)
    rows = segment["sequential_runs"]
    guard = old.legacy.StorageGuard(ROOT if ROOT.exists() else PARENT, deploy["storage"])
    guard.blind_bytes = reserve
    require(guard.allows(guard.reserve_for(rows[:3])), "first triplet space insufficient")
    require(
        not os.path.lexists(LOG)
        and not os.path.lexists(OP / "cancel")
        and all(
            not os.path.lexists(row[k])
            for row in rows
            for k in ("campaign_dir", "operator_source_retention_root")
        ),
        "segment unavailable",
    )
    return segment, clock, guard, paths, bindings


def amendment(plan, clock, guard):
    return {
        "original": str(PARENT),
        "prior_rows": CUT,
        "first_run": plan["sequential_runs"][0]["run_ref"],
        "last_run": plan["sequential_runs"][-1]["run_ref"],
        "original_clock": clock,
        "suffix_caps": CAPS,
        "inherited_review_bytes": guard.blind_bytes,
        "storage_required_bytes": guard.floor + guard.reserve_for(plan["sequential_runs"][:3]),
        "shared_model": plan["model_policy"],
        "additional_generation_probes": 0,
        "original_stop": "operator_interrupt",
        "uninterrupted_preregistration": False,
        "files": {
            name: old.digest(HERE / name)
            for name in ("amendment.md", "segment.py", "segment_cold.py", "segment_pacing.py")
        },
    }


def freeze_segment(plan, clock, guard):
    record = amendment(plan, clock, guard)
    ROOT.mkdir(mode=0o700)
    for name in ("campaigns", "operator", "tmp", "private", "private/source-retention", "private/reviews"):
        (ROOT / name).mkdir(mode=0o700)
    save(ROOT / "run-plan.json", plan)
    save(OP / "original-batch-clock.json", clock)
    save(
        ROOT / "initial-dispositions.json",
        {
            "dispositions": [
                old.carrier.no_run(r, "awaiting preceding frozen slot") for r in plan["sequential_runs"]
            ],
            "reviews": [],
            "study_issues": [],
        },
    )
    save(OP / "amendment.json", dict(record, frozen_utc=old.carrier.now()))
    old.legacy.sync(ROOT)


def verify_segment(plan, clock, guard):
    require(
        guard.root == ROOT
        and read(ROOT / "run-plan.json") == plan
        and read(OP / "original-batch-clock.json") == clock,
        "segment changed",
    )
    for name in ("campaigns", "operator", "tmp", "private", "private/source-retention", "private/reviews"):
        require(old.ordinary(ROOT / name, directory=True).stat().st_dev == guard.device, "different volume")
    frozen = read(OP / "amendment.json")
    require(frozen.pop("frozen_utc") and frozen == amendment(plan, clock, guard), "amendment changed")
    import segment_cold

    require(segment_cold.allocation(ROOT) == (plan["sequential_runs"], set()), "wrong cold allocation")


def bounded_launch(launch, limit):
    def dispatch(row, logs, key, deadline, stop):
        absolute = min(limit, deadline)
        if time.monotonic() >= absolute:
            return None, "batch_wall_cap"
        return launch(row, logs, key, absolute, stop)

    return dispatch


def run(plan, clock, guard, paths, bindings):
    import segment_pacing
    from tools.p6_shared_proxy import run_guarded_batch

    launch, collect, preserve = old.callbacks(plan, guard, paths, bindings)
    launch, collect = segment_pacing.wrap_callbacks(launch, collect, ROOT, guard)
    key = old.legacy.local_key()

    def no_generation(logs, local_key):
        return old.legacy.check_model(
            logs, local_key, plan["model_policy"]["requested"]
        ) and old.carrier.probe_route(logs, local_key)

    verify_clock(clock)
    sample = segment_pacing.quota()
    require(
        0 <= time.time() - sample["measured"] <= 900
        and not segment_pacing.gate(sample, time.time())
        and sample["remaining"] >= segment_pacing.MIN_REMAINING
        and (sample["secondary"] is None or sample["secondary"] >= segment_pacing.MIN_REMAINING),
        "no recent administrative usage confirmation",
    )
    remaining = DEADLINE - time.monotonic()
    runtime = {**plan, "ceiling": {**CAPS, "outer_wall_seconds": remaining}}
    run_guarded_batch(
        old.carrier.run_batch,
        runtime,
        LOG,
        key,
        launch=bounded_launch(launch, DEADLINE),
        preflight=no_generation,
        collect=collect,
        preserve=preserve,
    )
    old.legacy.sync(ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "freeze", "verify", "run"))
    mode = parser.parse_args().mode
    os.umask(0o077)
    plan, clock, guard, paths, bindings = audit(mode == "run")
    if mode == "freeze":
        freeze_segment(plan, clock, guard)
    elif mode in ("verify", "run"):
        verify_segment(plan, clock, guard)
    print(
        f"{mode}: 135 slots, 72 cases, prior reserve {guard.blind_bytes}, deadline {DEADLINE}", flush=True
    )
    if mode == "run":
        run(plan, clock, guard, paths, bindings)


if __name__ == "__main__":
    main()
