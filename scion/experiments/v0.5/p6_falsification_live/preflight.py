"""Verify final task calibration, public exposure, committed allocation and rehearsal."""

import json
import os
import subprocess
import sys
from collections import Counter

import custody
import exposure_check as history
import freeze_inquiry as previous
from audit import allocate, audit
from carrier import allocation, config
from freeze import committed
from new_orders import known_orders, read_batch
from p6_falsification_live.cvrp import calibrate, check_author
from p6_falsification_live.warehouse import calibrate as wh
from review_packets import packet
from scion.core.code_research_limits import load_code_research_limits
from stop_policy import storage_stop
from study import (
    CHECK,
    HERE,
    REPO,
    REV,
    ROOT,
    RUNTIME,
    plan,
    prepare,
    require,
    save,
    verify,
)
from tools.p6_loop_evidence import measure, read, same, timeline, tree
from tools.p7_synthetic_cases import case_key

REHEARSAL = CHECK / "carrier02"


def designs():
    snapshot = previous.designs()
    for folder in (
        HERE,
        HERE.parent / "p6_discrimination",
        HERE.parent / "p6_counterevidence",
    ):
        for f in folder.rglob("*"):
            if f.suffix in (".md", ".py", ".sh"):
                snapshot[str(f.relative_to(REPO))] = f.read_bytes()
    return snapshot


def calibrations(public):
    cv = CHECK / "cvrp"
    first = calibrate.assess(cv / "contrast-01", False)
    require(not first["author"]["separates_predictions"], "preserve first failure")
    results = {
        "cv-prior": check_author.assess(cv / "lantai-01", False),
        "cv-current": first["successor"],
    }
    folders = {"cv-prior": cv / "lantai-01", "cv-current": cv / "contrast-01/successor"}
    for stage, code in (("prior", "QY"), ("current", "CQ")):
        folder = CHECK / "warehouse" / (code + "-01")
        results["wh-" + stage] = wh.calibrate("audit", folder, code)["contrasts"]["wh"]
        folders["wh-" + stage] = folder
    for key, folder in folders.items():
        name, role = key.split("-")
        actual = read(folder, "plan.json")["problems"][name]["inputs"]["A"]
        require(
            same(actual, public[name][role][0])
            and results[key]["separates_predictions"],
            "wrong or uncalibrated order",
        )
    return {"accepted": results, "failed": first["author"]}


def exposure(root, public):
    cases = [d[role][0] for d in public.values() for role in ("prior", "current")]
    keys = {case_key(c) for c in cases}
    require(len(keys) == 4, "equivalent assigned orders")
    counts = Counter()

    def check(name, c):
        require(case_key(c) not in keys, "previous order collision " + name)
        counts[name] += 1

    for row in known_orders():
        check("previous_pilot_and_controls", row["instance"])
    for batch in (previous.ROOT, previous.REHEARSAL):
        for row in read_batch(batch / "private/batch.json")["rows"]:
            check("previous_inquiry", row["instance"])
    for name in ("contrast-04", "second-01"):
        for d in read(
            history.STUDIES / ("v05-p6-calibration-20261227/" + name), "plan.json"
        )["problems"].values():
            for value in d["inputs"].values():
                check("earlier_calibration", value)
    for value in read(CHECK / "cvrp/contrast-01/author", "plan.json")["problems"]["cv"][
        "inputs"
    ].values():
        check("rejected_author", value)
    for value in history._fixtures(root, public):
        check("fixture", value)
    for problem, case in history._formal(root, cases):
        if case is None:
            counts["formal_cvrp"] += 1
        else:
            check("formal_" + problem, case)
    for name, path in history._public(history.STUDIES):
        check(name, history._read(path))
    for case in history._balanced(history.STUDIES):
        check("transfer_checks", case)
    require(counts["formal_cvrp"] == 25 and counts["formal_warehouse"] == 47, "split")
    return {
        "known": dict(counts),
        "distinct": len(keys),
        "historical_gaps": 268,
        "independent_panels": 0,
        "exposed_to_evaluators": True,
    }


def projected(root):
    public = verify(root)
    counts = Counter()
    for row in plan(root)["sequential_runs"]:
        p = allocation(root, row)
        spec = custody.planned(p, counts)[0]
        require(
            spec.adapter.import_path.endswith("research_orders:OrderAdapter"), "adapter"
        )
        require(
            spec.id == ("cvrp" if row["problem"] == "cvrp" else "warehouse_delivery"),
            "solver",
        )
        opts = config(root, row)
        shared = read(previous.ROOT, "inputs/base.json")
        for flag in (
            "matched_observations",
            "public_abandon_note",
            "counterevidence_guidance",
        ):
            opts.pop(flag, None)
        require(same(shared, opts), "baseline drift")
        counts["positions"] += 1
        counts["conditional"] += int(row["imported"])
    require(
        counts["positions"] == 16
        and counts["split_cases"] == 576
        and counts["conditional"] == 8
        and not counts["outside_split"],
        "schedule",
    )
    limits = load_code_research_limits(root / "inputs/limits.json")
    require(
        limits.max_turns == 64
        and limits.max_test_calls == 2
        and limits.max_tool_result_chars == 200000
        and limits.max_test_total_timeout_sec == 60,
        "limits",
    )
    stage = {"assignments": dict(counts)}
    if root == ROOT:
        stage.update(calibrations=calibrations(public), exposure=exposure(root, public))
    return stage


def rehearsal():
    root = REHEARSAL
    audit_result = audit(root)
    end, assigned = allocate(root)
    require(
        end["conditional_schedule_complete"]
        and end["no_eligible_publication"] == ["slot-13", "slot-14"]
        and end["started"] == 14
        and not audit_result["unresolved"],
        "unexpected rehearsal",
    )
    totals = Counter()
    for row, d in assigned.values():
        initial = packet(row, d)
        full = packet(row, d, True)
        if d["disposition"] == "not_run":
            require(initial["not_run"] and full["not_run"], "invented dispatch")
            continue
        require(
            d["disposition"]
            == ("evaluated" if row["sequence"] <= 2 else "research_concluded"),
            "scripted end",
        )
        log = timeline(root / "runs" / row["run_ref"])
        require(
            read(root, "script/" + row["run_ref"] + "/observations.json")
            == {
                "formal": row["sequence"] <= 2,
                "real_requests": 0,
                "turns": len(log.turns),
            },
            "scripted calls",
        )
        require(
            not full.get("missing")
            and len(initial["events"]) == len(full["events"]) == len(log.turns),
            "review inventory",
        )
        for t in log.turns.values():
            if t.response["action"] == "observe":
                m = measure(log, t.number)
                require(m.receipt == t.number + 1, "checker delivery")
                totals["checks"] += 1
                totals["matching"] += int("match_ref" in t.response)
        if row["visible"]:
            require(
                any(
                    doc.get("abandoned_by", {}).get("simultaneous")
                    and doc.get("origin") == "fresh_import"
                    for e in full["events"]
                    for doc in e.get("complete_before_response", [])
                ),
                "no judgment in receiver packet",
            )
    require(
        totals == {"checks": 28, "matching": 14}
        and audit_result["observed"]["imports"] == 6
        and audit_result["authors"]["published"] == 4,
        "script coverage",
    )
    return {
        "study": projected(root),
        "script": audit_result["observed"],
        "published": audit_result["authors"],
        "totals": dict(totals),
        "model_calls": 0,
    }


def check_preparation():
    require(
        not any(
            (ROOT / k).exists() or (ROOT / k).is_symlink() for k in ("operator", "runs")
        ),
        "running or closed",
    )
    old = read(ROOT, "private/preparation.json")
    snapshot = designs()
    require(tree(ROOT, "private/design") == snapshot, "frozen source drift")
    committed(snapshot, old["study_commit"])
    require(
        same(old, record(old["study_commit"])) and not storage_stop(ROOT, "prelaunch"),
        "preflight changed",
    )
    return old


def record(revision):
    return {
        "runtime": REV,
        "study_commit": revision,
        "stage": "prepared",
        "study": projected(ROOT),
        "rehearsal": rehearsal(),
        "dispatches": 0,
        "p7_admission": False,
        "custody": "unverified",
    }


def freeze():
    require(not ROOT.exists(), "one-shot preparation only")
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    snapshot = designs()
    committed(snapshot, revision)
    require(
        not subprocess.check_output(
            ["git", "diff", "--name-only", REV, "--", *RUNTIME], cwd=REPO
        ),
        "runtime drift",
    )
    rehearsal()
    prepare(ROOT)
    for name, data in snapshot.items():
        save(ROOT / "private/design" / name, data)
    save(ROOT / "private/preparation.json", record(revision))
    return check_preparation()


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] in (["--prepare"], ["--check"], ["--rehearsal"]), "mode")
    run = {"--prepare": freeze, "--check": check_preparation, "--rehearsal": rehearsal}[
        sys.argv[1]
    ]
    print(json.dumps(run(), ensure_ascii=False, indent=2))
