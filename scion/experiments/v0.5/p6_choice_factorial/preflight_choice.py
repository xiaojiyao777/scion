"""Read the sealed rehearsals and the exact public cases before allowing one dispatch."""

import subprocess
from collections import Counter

import custody
import freeze_inquiry
from carrier import native
from factor_plan import (
    BASE,
    CHECK,
    HERE,
    REV,
    ROOT,
    orders,
    plan,
    policy,
    prepare,
    require,
    save,
    settle,
    verify,
)
from freeze import committed
from limits.fixtures import PROBE
from p6_choice_factorial import exposure, packets
from p6_choice_factorial.cvrp import address, calibrate
from p6_choice_factorial.cvrp import verify as local
from p6_choice_factorial.warehouse import calibrate as loading
from pilot_plan import REPO
from scion.core.code_research_limits import load_code_research_limits
from tools.p6_loop_evidence import read, same, tree

REHEARSAL = CHECK / "carrier02"
SEALED = CHECK / "frozen"
RUNTIME = ("scion/scion", "surrogate", "scion/tools/p6_shared_proxy.py")


def source_snapshot():
    files = freeze_inquiry.designs()
    for name in (
        HERE.name,
        "p6_decision_assessment",
        "p6_discrimination",
        "p6_counterevidence",
        "p6_falsification_live/warehouse",
    ):
        for p in (HERE.parent / name).rglob("*"):
            if p.suffix in {".py", ".sh", ".md"}:
                files[str(p.relative_to(REPO))] = p.read_bytes()
    for p in (REPO / "scion/tools").glob("p6_*.py"):
        files[str(p.relative_to(REPO))] = p.read_bytes()
    for name in ("research-choice", "research-decision-assessment"):
        p = REPO / f"scion/design/v0.5/v0.5-p6-{name}.md"
        files[str(p.relative_to(REPO))] = p.read_bytes()
    return files


def verify_sources(snapshot, revision):
    committed(snapshot, revision)
    require(
        not subprocess.check_output(
            ["git", "diff", "--name-only", REV, "--", *RUNTIME], cwd=REPO
        ),
        "framework drift",
    )


def calibration():
    cv = BASE / "v05-p6-factorial-cvrp-20261229"
    failed = [
        calibrate.assess(cv / "order-01", False),
        local.assess(cv / "order-02", False),
    ]
    require(
        all(not r["separates_predictions"] for r in failed),
        "failed calibration changed",
    )
    roots = {
        "cv": CHECK / "address01",
        "wh": BASE / "v05-p6-factorial-wh-20261229/record-01",
    }
    results = {
        "cv": address.assess(roots["cv"], False),
        "wh": loading.calibrate("audit", roots["wh"])["contrasts"]["wh"],
    }
    for key, folder in roots.items():
        candidate = read(folder, "plan.json")["problems"][key]["inputs"]["A"]
        require(
            same(orders(ROOT)[key], candidate)
            and results[key]["separates_predictions"],
            "unverified new order",
        )
    return {"failed_local": failed, "active": results}


def projected(root):
    counts = Counter()
    opts = {}
    limits = {}
    for row in plan(root)["sequential_runs"]:
        p = native.allocation(root, row)
        local = Counter()
        spec = custody.planned(p, local)[0]
        custody.planned_orders(p, spec, local)
        counts.update(local)
        require(not row["imported"] and row["previous_library"] is None, "not fresh")
        config = native._config(p, row)
        require(config["budget"]["max_storage_bytes"] == 2**28, "wrong storage")
        arm = row["arm"]
        require(config.pop("paired_observations", False) == (arm[1] == "1"), "wrong P")
        opts[arm] = config
        path = root / f"inputs/limits-{arm[0]}.json"
        limit = load_code_research_limits(path)
        require(
            limit.max_turns == 24
            and limit.max_test_calls == 2
            and limit.max_test_total_timeout_sec == 60
            and limit.max_tool_result_chars == 200000
            and limit.max_decision_note_chars == 800 * int(arm[0]),
            "wrong N or research limits",
        )
        limits[arm] = limit.to_primitive()
        limits[arm].pop("max_decision_note_chars", None)
    require(
        all(
            len(group) == 4 and all(same(v, group["00"]) for v in group.values())
            for group in (opts, limits)
        ),
        "additional treatment difference",
    )
    require(
        counts["split_cases"] == 288
        and not counts["outside_split"]
        and counts["assigned_public_inputs"] == 8,
        "allocation",
    )
    return dict(counts)


def rehearsal():
    root = REHEARSAL
    verify(root)
    require(
        read(root, "scripted.json")
        == {"real_requests": 0, "synthetic_probe_and_replies": True},
        "live study",
    )
    log = root / "operator/execution"
    end = read(log, "batch-terminal.json")
    require(end["status"] == "complete" and end["started"] == 8, "incomplete rehearsal")
    records = read(log, "results.json")["dispositions"]
    require(
        same(
            settle.tally(records, PROBE, end["elapsed_seconds"]),
            {
                k: v
                for k, v in end.items()
                if k not in ("signal", "finished_utc", "error_type")
            },
        ),
        "rehearsal terminal changed",
    )
    _, after, audit = packets.collect(root)
    require(len(audit) == 8, "missing packet")
    by_ref = {v["run_ref"]: after[k] for k, v in audit.items()}
    counts = Counter()
    for row, d in zip(plan(root)["sequential_runs"], records, strict=True):
        ref, i = row["run_ref"], row["sequence"]
        logged = read(log, f"{i:02}.json")
        again, evidence, metrics, stop = settle.check_slot(
            row, logged["exit_code"], d["costs"]["outer_wall_seconds"]
        )
        require(
            not stop
            and same(again, d)
            and same(evidence, logged["evidence"])
            and same(d, logged["disposition"]),
            "rehearsal reconciliation",
        )
        require(
            d["disposition"] == ("evaluated" if i <= 2 else "research_concluded"),
            "wrong route",
        )
        require(
            same(
                read(root, f"script/{ref}/observations.json"),
                {"real_requests": 0, "turns": len(d["trace_refs"]), "formal": i <= 2},
            ),
            "script",
        )
        p = native.allocation(root, row)
        p.disposition = d
        native._account(p, row, evidence, metrics)
        report = {"visible_turns": {"hypothesis": 0, "code": 0}}
        native._visibility(p, row, native._config(p, row), report)
        require(
            not logged["retention"]["issues"]
            and not logged["observed_workspaces"]["issues"]
            and report["paired_complete_pages"] == 2 * int(row["arm"][1]),
            "retention",
        )
        (session,) = by_ref[ref]["sessions"]
        require(
            session["window"]
            and any(t["both_received"] for t in session["same_conditions"]),
            "missed ordinary eligibility or physical delivery",
        )
        for k in ("started_subjects", "started_checkers", "formal_evaluated_rounds"):
            counts[k] += d["costs"][k]
        counts["paired_complete_pages"] += report["paired_complete_pages"]
    require(
        counts
        == {
            "started_subjects": 24,
            "started_checkers": 24,
            "formal_evaluated_rounds": 2,
            "paired_complete_pages": 8,
        },
        "scripted coverage",
    )
    return {"counts": dict(counts), "real_requests": 0, "allocations": projected(root)}


def record(revision):
    return {
        "study_commit": revision,
        "runtime_commit": REV,
        "calibration": calibration(),
        "rehearsal": rehearsal(),
        "inputs": verify(ROOT),
        "allocation": projected(ROOT),
        "exposure": exposure.audit(ROOT),
        "schedule": plan(ROOT),
        "live_calls": 0,
    }


def check():
    require(
        not any(
            (ROOT / k).exists() or (ROOT / k).is_symlink() for k in ("operator", "runs")
        ),
        "used root",
    )
    require(
        SEALED.resolve() == SEALED and not SEALED.stat().st_mode & 0o077, "seal path"
    )
    old = read(SEALED, "preparation.json")
    snapshot = source_snapshot()
    require(tree(SEALED, "source") == snapshot, "changed source")
    verify_sources(snapshot, old["study_commit"])
    require(same(record(old["study_commit"]), old), "study changed")
    require(not policy.storage_stop(ROOT, "prelaunch"), "storage")


def freeze():
    require(not ROOT.exists() and not SEALED.exists(), "already prepared")
    rev = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    snapshot = source_snapshot()
    verify_sources(snapshot, rev)
    rehearsal()
    calibration()
    prepare(ROOT)
    SEALED.mkdir(mode=0o700)
    for name, data in snapshot.items():
        save(SEALED / "source" / name, data)
    save(SEALED / "preparation.json", record(rev))
    check()
    print("Prepared 8 positions. No generation or route probe.")
