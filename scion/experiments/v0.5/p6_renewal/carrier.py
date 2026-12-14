"""Preflight, freeze, then explicitly launch the single-use serial E3 renewal."""

import argparse
import json
import os
import platform
import sys
from pathlib import Path

import prepare as prep

ROOT = prep.ROOT
HERE = Path(__file__).resolve().parent
TRANSFER = HERE.parent / "p6_transfer"
read, require = prep.read, prep.require
old = prep.module("replication", prep.PRIOR / "operator/run-replication.py")
GIB = old.GIB


def storage_policy():
    policy = read(prep.PRIOR / "operator/deployment.json")["storage"]
    return {k: v for k, v in policy.items() if not k.startswith(("available_", "observed_", "forecast"))}


def guard_storage(plan, policy):
    require(
        policy == storage_policy()
        and policy["active_available_floor_bytes"] == 18 * GIB
        and policy["host_and_terminal_write_reserve_bytes"] == 8 * GIB
        and policy["minimum_review_and_p7_reserve_bytes"] == 10 * GIB
        and policy["active_available_inode_floor"] == 200_000
        and policy["private_live_headroom_per_slot_bytes"] == GIB
        and policy["nominal_cumulative_public_slot_limits_bytes"] == plan["ceiling"]["public_storage_bytes"],
        "historical storage guard changed",
    )
    guard = old.legacy.StorageGuard(ROOT, policy)
    for name in ("campaigns", "private", "private/source-retention", "private/reviews", "operator", "tmp"):
        directory = old.ordinary(ROOT / name, directory=True)
        require(directory.stat().st_dev == guard.device, "storage crossed a filesystem")
    required = guard.reserve_for(plan["sequential_runs"][:3])
    require(guard.allows(required), "first triplet exceeds available storage")
    return guard


def validate_config(row, options):
    public = row["arm"] != "A"
    materials = row["arm"] == "C"
    require(
        (row["public_observation_enabled"], row["research_materials_enabled"]) == (public, materials)
        and public == ("--public-research" in options),
        "arm mismatch",
    )
    if public:
        tier = row["stratum"].split("/")[1]
        rel = Path("inputs/research-config") / f"{tier}-{row['arm']}.json"
        require(
            options["--public-research"] == str(ROOT / rel)
            and (ROOT / rel).read_bytes() == (prep.PRIOR / rel).read_bytes(),
            "changed public config",
        )
        from scion.observation.config import load_public_research

        config = load_public_research(ROOT / rel)
        require(
            config.public_observation_enabled
            and config.research_materials_enabled == materials
            and not any(
                (
                    config.code_evidence_guidance,
                    config.early_code_abandon,
                    config.link_research_notes,
                    config.group_source_rows,
                )
            ),
            "new treatment enabled",
        )


def verify_slot_options(plan):
    from tools.p6_shared_proxy import guarded_options

    # The replication validator accepts pairs. Drop only the separately validated switch
    # on a temporary copy, preserving every argument of the real launch.
    native = {(r["task_ref"], r["arm"]): r for r in prep.relocate("run-plan.json")["sequential_runs"]}
    require(len(native) == 36, "historical treatment roster incomplete")
    checked = []
    for row in plan["sequential_runs"]:
        options = guarded_options(row["argv"])
        validate_config(row, options)
        original = native[(row["task_ref"], row["arm"])]
        require(
            row["environment"] == original["environment"]
            and row["argv"][:-3] == original["argv"][:-2]
            and row["argv"][-3:-1] == ["--campaign-dir", row["campaign_dir"]],
            "unregistered native command or environment",
        )
        checked.append({**row, "argv": row["argv"][:-1]})
    return {**plan, "sequential_runs": checked}


def sizing():
    from tools import p6_mechanism_study as analysis

    original = read(prep.OFFLINE / "sample-recheck.json")
    checks = {}
    for m, label in (
        (24, "one_repetition_per_stratum_below_minimum"),
        (25, "smallest_plan_under_original_inputs"),
    ):
        widths = {
            key: analysis._halfwidth(
                [max(cell["planning_variance"], 1 / m) / m for cell in strata.values()], m - 1
            )
            for key, strata in original["sizing_inputs"].items()
        }
        require(
            widths == original[label]["halfwidths"]
            and analysis.TARGET_HALFWIDTH == 0.20
            and (max(widths.values()) <= 0.20) == (m == 25),
            "precision design changed",
        )
        checks[str(m)] = widths
    return checks


def candidate(plan):
    import scipy

    prior = prep.relocate("freeze.json")
    locked = prior["scientific_inputs_locked"]
    require(
        locked["analysis_python_version"] == platform.python_version()
        and locked["analysis_scipy_version"] == scipy.__version__,
        "analysis runtime changed",
    )
    locked.pop("isolated_provider_health_probe_ref")
    locked.update(
        allocation_and_analysis_seeds=prep.SEEDS,
        blind_seed=prep.BLIND_SEED,
        stop_on_proxy_unavailable=True,
        code_evidence_guidance=False,
        early_code_abandon=False,
        planning_recheck=sizing(),
        separate_health_probe_dispatch_cap=1,
    )
    return {
        **prior,
        "study": prep.STUDY,
        "source_revision": prep.REV,
        "status": "offline_candidate",
        "launch_authorized": False,
        "scope": "Independent E3 renewal with new run IDs and no pooled outcomes",
        "preregistered_utc": None,
        "fresh_runtime_evidence_pending": True,
        "review_policy_ref": plan["review_policy_ref"],
    }


def file_checks():
    names = (old.REQUIRED - {"freeze.json"}) | {
        "initial-p7-handoff.json",
        "operator/grid-and-alias-audit.json",
        "private/exposure-index.json",
    }
    for folder in ("inputs/questions", "private/references", "private/exposure"):
        names.update(str(p.relative_to(ROOT)) for p in (ROOT / folder).rglob("*") if p.is_file())
    return {name: old.digest(ROOT / name) for name in sorted(names)}


def deployment(records):
    return {
        "canonical_root": str(ROOT),
        "study": prep.STUDY,
        "concurrency": 1,
        "physical_calls": 36_000,
        "outer_wall_seconds": 1_350_000,
        "checked_files": records,
        "storage": storage_policy(),
    }


def programs():
    files = [
        Path(item.__file__).resolve() for item in (prep, old, old.legacy, old.carrier, old.legacy.packet)
    ]
    files.extend(TRANSFER / name for name in ("launch.py", "study.py"))
    files.extend(
        HERE / name
        for name in (
            "carrier.py",
            "pacing.py",
            "cold.py",
            "renewal_queue.py",
            "capacity.py",
            "allocation.md",
            "pacing.md",
            "cold.md",
            "capacity.md",
        )
    )
    return {str(path): old.digest(path) for path in files}


def capacity_check(plan):
    import capacity
    from renewal_queue import REQUIRED

    report = read(ROOT / "operator/capacity.json")
    examples = read(ROOT / "operator/ratios.json")["rows"]
    ratios = capacity.calibration(examples, read(prep.PRIOR / "run-plan.json")["sequential_runs"])
    reserved = {r["campaign_ref"] for r in read(ROOT / "p7-preallocation.json")["reservations"]}
    require(
        report["target"] == str(ROOT)
        and report["raw_slots_sampled"] == 195
        and report["ceiling"] == plan["ceiling"]
        and report["first_triplet_required"] == 22 * GIB
        and report["minimum_inodes"] == 200_000
        and report["protected_sequences"]
        == [r["sequence"] for r in plan["sequential_runs"] if r["run_ref"] in reserved]
        and report["projections"]["maximum_per_cell"]["scenarios"]["source_trees_10pct"][
            "peak_with_native_packet"
        ]
        == REQUIRED
        and report.get("compression_sample", ratios) == ratios
        and all(0 < s["ratio"] == s["charged_bytes"] / s["historical_allocation"] <= 0.1 for s in examples),
        "capacity sampling or allocation changed",
    )
    return {
        f"operator/{name}": old.digest(ROOT / "operator" / name) for name in ("capacity.json", "ratios.json")
    }


def confirm_admission():
    from renewal_queue import REQUIRED, readiness, terminal

    admission = read(ROOT / "operator/admission.json")
    require(
        admission["choice_ended_utc"] == terminal()
        and admission["available_bytes"] >= admission["required_bytes"] == REQUIRED
        and admission["available_inodes"] >= 200_000,
        "missing or inconsistent queue admission",
    )
    return readiness()


def live_settings(settings):
    # The prior admission thresholds remain effective. The new cold-storage
    # policy supersedes the former guarantee of continuously expanded copies.
    return {
        **settings,
        "storage": {
            **settings["storage"],
            "active_policy": (
                "Monitor statvfs and raise the live floor for accrued review copies. "
                "Between complete groups apply cold.md to eligible retained copies only. "
                "Restore exact files at their original paths before review or confirmation."
            ),
        },
        "operating_rules": [
            str(HERE / name) for name in ("allocation.md", "capacity.md", "cold.md", "pacing.md")
        ],
        "authorization_scope": (
            "freeze.json activates the offline candidate. The candidate stop policy supplies "
            "the original order and causes. Operating rules add group admission and shared stops."
        ),
    }


def audit(action):
    require(
        sys.flags.optimize == 0 and sys.executable == prep.PYTHON, "use original Python without optimization"
    )
    old.ordinary(ROOT, directory=True)
    execution = ROOT / "operator/execution"
    require(
        not execution.exists() and not execution.is_symlink() and not any((ROOT / "campaigns").iterdir()),
        "terminal or partial batch cannot be restarted",
    )
    plan = read(ROOT / "run-plan.json")
    require(plan["source_revision"] == prep.REV and plan["launch_authorized"] is False, "unfrozen plan")
    source = ROOT / "source"
    old.carrier.verify_source(plan, source)
    sys.path[:0] = [str(source / "scion"), str(source)]
    declaration, assignment, stop = (
        read(ROOT / name) for name in ("declaration.json", "assignment.json", "operator/stop-policy.json")
    )
    require(
        declaration == {**prep.relocate("declaration.json"), "study_ref": prep.STUDY, **prep.SEEDS},
        "allocation outside prespecified tasks or seeds",
    )
    inputs = old.verify_canonical_inputs(ROOT)
    snapshot = read(ROOT / "private/candidate-source-and-inputs.json")["source"]
    require(
        read(ROOT / "p7-preallocation.json") == prep.reservations(plan["sequential_runs"], snapshot),
        "P7 reservations changed",
    )
    for name in snapshot["files"]:
        if name.startswith(("scion/scion/problems/cvrp/", "surrogate/")):
            require(
                (source / name).read_bytes() == (prep.PRIOR / "source" / name).read_bytes(),
                "changed solver bytes",
            )
    ledger = prep.relocate(old.CASE_LEDGER)
    ledger.update(source_revision=prep.REV, native_source_ordinary_files_verified=len(snapshot["files"]))
    prep.store_check(old.CASE_LEDGER, ledger)
    frozen = candidate(plan)
    cases = old.check_case_ledger(ROOT, frozen)
    old.verify_render_and_planning(ROOT, plan, assignment)
    records = file_checks()
    settings = deployment(records)
    bindings = old.verify_assignment(
        ROOT, verify_slot_options(plan), assignment, frozen, settings, stop, cases, inputs
    )
    guard = guard_storage(plan, settings["storage"])
    if action == "check":
        prep.store_check("operator/candidate-freeze.json", frozen)
        prep.store_check("operator/candidate-deployment.json", settings)
        result = dict(
            study=prep.STUDY,
            rows=len(bindings),
            durable_cases=old.PROBLEMS,
            required_available_bytes=guard.floor + guard.reserve_for(plan["sequential_runs"][:3]),
            **guard.sample(),
            provider_dispatches=0,
            solver_subprocesses=0,
            launch_authorized=False,
        )
        print(json.dumps(result))
        if not (ROOT / "operator/carrier-offline-preflight.json").exists():
            prep.save("operator/carrier-offline-preflight.json", result)
        return
    require(
        frozen == read(ROOT / "operator/candidate-freeze.json")
        and settings == read(ROOT / "operator/candidate-deployment.json"),
        "offline candidate changed",
    )
    records.update(capacity_check(plan))
    settings = live_settings(settings)
    if action == "freeze":
        scripts = programs()
        now = old.carrier.now()
        prep.save(
            "freeze.json",
            {**frozen, "launch_authorized": True, "status": "preregistered", "preregistered_utc": now},
        )
        records["freeze.json"] = old.digest(ROOT / "freeze.json")
        prep.save(
            "operator/deployment.json",
            {**settings, "frozen_utc": now, "programs": scripts, "storage_sample": guard.sample()},
        )
        return
    actual = read(ROOT / "operator/deployment.json")
    records["freeze.json"] = old.digest(ROOT / "freeze.json")
    require(
        action in {"verify", "run"}
        and read(ROOT / "freeze.json")
        == {
            **frozen,
            "launch_authorized": True,
            "status": "preregistered",
            "preregistered_utc": actual["frozen_utc"],
        }
        and all(actual[key] == value for key, value in settings.items())
        and actual["programs"] == programs(),
        "preregistration or carrier changed",
    )
    old.check_frozen_files(ROOT, actual)
    if action == "verify":
        print(json.dumps({"verified_rows": len(bindings), "probe_dispatches": 0}))
        return
    try:
        admission = confirm_admission()
    except Exception as error:
        reason = (
            str(error) if type(error) is ValueError and str(error).isidentifier() else type(error).__name__
        )
        prep.save(
            "operator/not-started.json",
            {"utc": old.carrier.now(), "reason": reason, "formal_slots_started": 0},
        )
        raise
    prep.save("operator/start-check.json", admission)
    return plan, guard, cases, bindings


def probe(logs, key):
    """Use the one-tool health probe with this campaign's serial route implementation."""
    if not key:
        prep.render.save(logs, "route-error.json", {"error_type": "missing_operator_key"})
        return False
    path = sys.path[:]
    try:
        sys.path.insert(0, str(TRANSFER))
        sys.modules["serial_carrier"] = old.carrier
        health = prep.module("transfer_health", TRANSFER / "launch.py")
        require(health.MODEL == "gpt-6.2-sol" and health.carrier is old.carrier, "invalid probe route")
        return health.preflight(logs, key)
    except Exception as error:  # noqa: BLE001 - redact all credential-bearing failures
        old.carrier.save(logs / "health-error.json", {"error_type": type(error).__name__})
        return False
    finally:
        sys.path[:] = path


def run(plan, guard, cases, bindings):
    from pacing import wrap_callbacks
    from tools.p6_shared_proxy import run_guarded_batch

    launch, collect, preserve = old.callbacks(plan, guard, cases, bindings)
    launch, collect = wrap_callbacks(launch, collect, ROOT, guard)
    old.legacy.sync(ROOT)
    try:
        key = old.legacy.local_key()
    except Exception:  # noqa: BLE001 - avoid passing credential parser details to logs
        key = None
    run_guarded_batch(
        old.carrier.run_batch,
        plan,
        ROOT / "operator/execution",
        key,
        launch=launch,
        preflight=probe,
        collect=collect,
        preserve=preserve,
    )
    old.legacy.sync(ROOT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "freeze", "verify", "run"))
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "run":
        try:
            run(*audit("run"))
        except Exception as exc:  # noqa: BLE001 - redact all credential-bearing failures
            parser.exit(2, f"Carrier failed ({type(exc).__name__}).\n")
    else:
        audit(args.action)
