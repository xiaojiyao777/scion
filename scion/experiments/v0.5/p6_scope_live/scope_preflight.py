"""Check the six visible questions, actual calibration, isolation and one-shot allocation."""

import subprocess
from collections import Counter

import custody
from freeze import committed
from limits.fixtures import PROBE
from p6_choice_factorial import exposure, packets
from p6_choice_factorial.preflight_choice import source_snapshot as previous_snapshot
from p6_scope_live.cvrp import calibrate as cv
from p6_scope_live.warehouse import calibrate as wh
from pilot_plan import REPO
from scion.core.code_research_limits import load_code_research_limits
from scope_batch import native
from scope_plan import (
    CHECK,
    HERE,
    REV,
    ROOT,
    cases,
    plan,
    policy,
    prepare,
    require,
    save,
    settle,
    verify,
)
from tools.p6_loop_evidence import read, same, tree

REHEARSAL = CHECK / "carrier02"
SEALED = CHECK / "frozen"


def sources():
    files = previous_snapshot()
    for folder in (HERE, HERE.parent / "p6_scope_review", HERE.parent / "p6_boundary"):
        for p in folder.rglob("*"):
            if p.suffix in (".md", ".py", ".sh"):
                files[str(p.relative_to(REPO))] = p.read_bytes()
    p = REPO / "scion/design/v0.5/v0.5-p6-boundary.md"
    files[str(p.relative_to(REPO))] = p.read_bytes()
    return files


def verify_sources(snapshot, revision):
    committed(snapshot, revision)
    require(
        not subprocess.check_output(
            [
                "git",
                "diff",
                "--name-only",
                REV,
                "--",
                "scion/scion",
                "surrogate",
                "scion/tools/p6_shared_proxy.py",
            ],
            cwd=REPO,
        ),
        "runtime changed",
    )


def calibration():
    c = cv.audit(CHECK / "cvrp02")
    w = wh.audit(CHECK / "warehouse01")
    require(len(c) == 12 and len(w["pairs"]) == 6, "missing calibration")
    return {"cvrp": c, "warehouse": w}


def overlap(root):
    from p6_boundary.cvrp import cases as previous_cv
    from p6_boundary.warehouse import cases as previous_wh

    staged, support = exposure._staged(root)
    all_cases = [v for k in ("cv", "wh") for v in cases(k).instances().values()]
    keys = {exposure._key(v) for v in all_cases}
    require(
        len(keys) == 6
        and all(
            same(a, cases(k).instances()["A"])
            for k, a in zip(("cv", "wh"), staged, strict=True)
        ),
        "alias or wrong anchor",
    )
    counts = Counter()

    def check(name, value):
        require(exposure._key(value) not in keys, "known exposure " + name)
        counts[name] += 1

    for value in support:
        check("fixture", value)
    for problem, value in exposure.history._formal(root, all_cases):
        if problem == "cvrp":
            require(value is None, "formal format")
            counts["formal_cvrp"] += 1
        else:
            require(problem == "warehouse", "split")
            check("formal_warehouse", value)
    require(
        counts["formal_cvrp"] == 25 and counts["formal_warehouse"] == 47, "wrong split"
    )
    for name, case in exposure._previous(exposure.history.STUDIES):
        check(name, case)
    for module in (previous_cv, previous_wh):
        for case in module.instances().values():
            check("prior_boundary", case)
    previous = exposure.history.STUDIES / "v05-p6-choice-factorial-sol62-20261229"
    require(
        read(previous, "operator/execution/batch-terminal.json")["status"]
        == "complete",
        "previous batch",
    )
    for f in sorted(previous.glob("runs/slot-*/public_research/materials/*.input")):
        check("previous_inputs", exposure.history._read(f))
    for f in sorted(
        previous.glob("runs/slot-*/public_research/observation-*/input/instance.json")
    ):
        mode = read(f.parents[1], "public_request.json")["mode"]
        if mode == "subject_run":
            check("previous_subjects", exposure.history._read(f))
        else:
            require(mode == "analysis", "mode")
            counts["previous_analyses_excluded"] += 1
    require(
        (
            counts["previous_inputs"],
            counts["previous_subjects"],
            counts["previous_analyses_excluded"],
        )
        == (8, 22, 24),
        "missing recent records",
    )
    return {
        "known": dict(counts),
        "distinct": len(keys),
        "matches": 0,
        "historical_gaps": 268,
        "global_history": "unverified",
    }


def projected(root):
    counts = Counter()
    for row in plan(root)["sequential_runs"]:
        p = native.allocation(root, row)
        local = Counter()
        spec = custody.planned(p, local)[0]
        custody.planned_orders(p, spec, local)
        counts.update(local)
        require(
            not row["imported"]
            and row["previous_library"] is None
            and row["arm"] == "11",
            "not fresh",
        )
        opts = native._config(p, row)
        require(
            opts["paired_observations"]
            and opts["budget"]["max_storage_bytes"] == 2**28
            and opts["early_code_abandon"]
            and opts["code_evidence_guidance"],
            "wrong config",
        )
        limit = load_code_research_limits(root / "inputs/limits-1.json")
        require(
            limit.max_turns == 24
            and limit.max_test_calls == 2
            and limit.max_test_total_timeout_sec == 60
            and limit.max_tool_result_chars == 200000
            and limit.max_decision_note_chars == 800,
            "limits",
        )
        module = cases(row["pair"][:2])
        question = row["question"]
        require(
            question.count("materials/000001.input") == 1 and len(question) <= 1800,
            "question",
        )
        for tag in ("S", "X"):
            require(
                (module.followup(tag) in question) == (row["assignment"] == tag),
                "wrong exposure",
            )
    require(
        counts["split_cases"] == 216
        and not counts["outside_split"]
        and counts["assigned_public_inputs"] == 6,
        "split or public assignment",
    )
    return dict(counts)


def first_stop():
    # Preserve the rejection. Verify that the corrected projection fits the identical traces.
    root = CHECK / "carrier01"
    end = read(root, "operator/execution/batch-terminal.json")
    logged = read(root, "operator/execution/01.json")
    require(
        end["status"] == "incomplete"
        and end["started"] == 1
        and end["stop_reason"] == "retention_failure"
        and end["dispositions"]["not_run"] == 5
        and logged["retention"]["issues"] == ["visible_materials"],
        "first stop changed",
    )
    row = plan(root)["sequential_runs"][0]
    p = native.allocation(root, row)
    p.disposition = logged["disposition"]
    report = {"visible_turns": {"hypothesis": 0, "code": 0}}
    native._visibility(p, row, native._config(p, row), report)
    require(
        report["visible_turns"] == {"hypothesis": 5, "code": 8}
        and report["paired_complete_pages"] == 4,
        "first projection changed",
    )
    return {"previous_stop": end["stop_reason"], "not_run": 5, "replayed": report}


def rehearsal():
    root = REHEARSAL
    verify(root)
    require(
        read(root, "scripted.json")
        == {"real_requests": 0, "synthetic_probe_and_replies": True},
        "exercise",
    )
    log = root / "operator/execution"
    end = read(log, "batch-terminal.json")
    records = read(log, "results.json")["dispositions"]
    require(
        end["status"] == "complete"
        and end["started"] == 6
        and same(
            settle.tally(records, PROBE, end["elapsed_seconds"]),
            {
                k: v
                for k, v in end.items()
                if k not in ("signal", "finished_utc", "error_type")
            },
        ),
        "unsettled rehearsal",
    )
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
            and report["paired_complete_pages"] == 4,
            "missing delivery",
        )
        _, packet, _ = packets.extract(p.output)
        (session,) = packet["sessions"]
        comparisons = [e for e in session["events"] if len(e["measurements"]) == 2]
        module = cases(row["pair"][:2])
        second = row["assignment"] if row["assignment"] != "O" else "S"
        for event, tag in zip(comparisons, ("A", second), strict=True):
            require(
                event["choice"]
                and event["draft"] == 1
                and not event["veto"]
                and {x["role"] for x in event["measurements"]} == {"base", "draft"},
                "no qualified choice",
            )
            for m in event["measurements"]:
                settings = m["settings"]
                require(
                    m["received"] == event["n"] + 1
                    and same(
                        settings["instance"], packets.blind(module.instances()[tag])
                    )
                    and same(settings["public_args"], module.ARGS)
                    and settings["seed"] == module.SEED,
                    "wrong followup",
                )
        for k in ("started_subjects", "started_checkers", "formal_evaluated_rounds"):
            counts[k] += d["costs"][k]
        counts["paired_complete_pages"] += report["paired_complete_pages"]
    require(
        counts
        == {
            "started_subjects": 30,
            "started_checkers": 30,
            "formal_evaluated_rounds": 2,
            "paired_complete_pages": 24,
        },
        "coverage",
    )
    return {"counts": dict(counts), "real_requests": 0, "allocations": projected(root)}


def record(revision):
    return {
        "study_commit": revision,
        "runtime_commit": REV,
        "calibration": calibration(),
        "first_stop": first_stop(),
        "rehearsal": rehearsal(),
        "inputs": verify(ROOT),
        "allocation": projected(ROOT),
        "exposure": overlap(ROOT),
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
    snapshot = sources()
    require(tree(SEALED, "source") == snapshot, "changed source")
    verify_sources(snapshot, old["study_commit"])
    require(same(record(old["study_commit"]), old), "study changed")
    require(not policy.storage_stop(ROOT, "prelaunch"), "storage")


def freeze():
    require(not ROOT.exists() and not SEALED.exists(), "already prepared")
    rev = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    snapshot = sources()
    verify_sources(snapshot, rev)
    rehearsal()
    calibration()
    prepare(ROOT)
    SEALED.mkdir(mode=0o700)
    for name, data in snapshot.items():
        save(SEALED / "source" / name, data)
    save(SEALED / "preparation.json", record(rev))
    check()
    print("Prepared six fresh positions. No generation or probe.")
