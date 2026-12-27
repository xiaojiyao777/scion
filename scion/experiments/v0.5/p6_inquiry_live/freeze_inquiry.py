"""Recompute the rehearsal and public exposure before and after one immutable draw."""

import json
import os
import subprocess
import sys
from collections import Counter

import custody
import exposure_check as history
import retention
from execution import _account, _config, _visibility, allocation, snapshot
from freeze import committed
from inquiry_plan import (
    ARMS,
    CHECK,
    HERE,
    REPO,
    REV,
    ROOT,
    plan,
    prepare,
    require,
    save,
    verify,
)
from new_orders import known_orders, public_inputs, read_batch, validate
from scion.core.code_research_limits import load_code_research_limits
from scion.observation.config import load_public_research
from stop_policy import check_slot, storage_stop
from tools.p6_loop_evidence import measure, read, same, timeline, tree
from tools.p7_synthetic_cases import case_key

REHEARSAL = CHECK / "carrier02"
SCION = REPO / "scion"
DIRECTORIES = (
    HERE,
    *(
        HERE.parent / name
        for name in ("p6_transfer_live", "p6_transfer_pilot", "p7_research_custody")
    ),
)
REFERENCES = (
    HERE.parent / "p6_loop_live/packet_loop.py",
    HERE.parent / "p6_loop_live/rubric.md",
    *(
        SCION / "tools" / name
        for name in (
            "p6_loop_evidence.py",
            "p6_research_loop.py",
            "p6_warehouse_registry.py",
            "p7_synthetic_cases.py",
            "generate_cvrp_history_matched_cases.py",
        )
    ),
    *(
        SCION / "design/v0.5" / ("v0.5-" + name + ".md")
        for name in (
            "p6-controlled-inquiry",
            "p6-matched-observations",
            "p6-judgment-continuity",
            "p6-counterevidence",
            "p6-transfer-decision",
            "p6-research-loop",
            "p7-prospective-isolation",
            "p4-material-continuity",
        )
    ),
)


def designs():
    files = set(REFERENCES)
    for folder in DIRECTORIES:
        files.update(p for p in folder.rglob("*") if p.suffix in {".py", ".sh", ".md"})
    return {str(p.relative_to(REPO)): p.read_bytes() for p in sorted(files)}


def exposure(root, batch):
    known = known_orders()
    require(len(known) == 49, "missing public cases")
    if batch["sequence"] == "pilot":
        previous = read_batch(REHEARSAL / "private/batch.json")
        validate(previous, "rehearsal")
        known.extend(previous["rows"])
    public = public_inputs(batch, batch["sequence"], known=known)
    cases = [r["instance"] for r in batch["rows"]]
    keys = {case_key(v) for v in cases}
    counts = Counter()

    def check(group, case):
        require(case_key(case) not in keys, "known exposure")
        counts[group] += 1

    for case in history._fixtures(root, public):
        check("test_support", case)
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
        "positions": len(cases),
        "distinct_keys": len(keys),
        "known": len(known),
        "other_named": dict(counts),
        "matches": 0,
        "historical_gaps": 268,
        "global_history": "unverified",
        "p7_panels_read": 0,
    }


def projected(root, sequence):
    batch = verify(root, sequence)
    original = load_public_research(root / "inputs/base.json")
    for arm, option in ARMS.items():
        config = load_public_research(root / f"inputs/{arm}.json")
        flags = {key: getattr(config, key) for key in ARMS.values() if key}
        require(all(v is (option == key) for key, v in flags.items()), "switch drift")
        shared = {k: v for k, v in config.recorded_options().items() if k not in flags}
        require(shared == original.recorded_options(), "non-treatment drift")
    cfg = original
    cap = cfg.budget
    require(
        cfg.public_observation_enabled
        and cfg.research_materials_enabled
        and cfg.link_research_notes
        and cfg.group_source_rows
        and cfg.early_code_abandon
        and cfg.code_evidence_guidance
        and cfg.bounded_subject_diagnostics
        and not cfg.script_readback
        and cfg.checker_readback
        and cfg.read_research_set,
        "capability drift",
    )
    require(
        cap.max_subject_runs == cap.max_analysis_runs == cap.max_checker_runs == 48
        and cap.total_wall_seconds == 900
        and cap.total_cpu_seconds == 600
        and cap.max_storage_bytes == 2**30
        and cap.max_source_bytes == 64 * 2**20
        and cap.max_json_depth == 30
        and cap.max_collection_items == 20000
        and cap.per_action.wall_seconds == 15
        and cap.per_action.cpu_seconds == 10
        and cap.per_action.memory_bytes == 512 * 2**20
        and cap.per_action.output_bytes == 2**20
        and cap.preparation_wall_seconds == 2
        and cap.checker.wall_seconds == 3
        and cap.checker.cpu_seconds == 2
        and cap.checker.output_bytes == 65536,
        "public budgets",
    )
    limits = load_code_research_limits(root / "inputs/limits.json")
    require(
        limits.max_turns == 64
        and limits.max_test_calls == 2
        and limits.max_test_suite_timeout_sec == 30
        and limits.max_test_total_timeout_sec == 60
        and limits.max_transcript_chars is None,
        "development budgets",
    )
    counts = Counter()
    for row in plan(root)["sequential_runs"]:
        p = allocation(root, row)
        spec = custody.planned(p, counts)[0]
        require(
            spec.adapter.import_path.endswith("research_orders:OrderAdapter"), "adapter"
        )
        counts["assignments"] += 1
        counts["imported"] += int(p.imported is not None)
    require(
        counts["assignments"] == 16
        and counts["split_cases"] == 576
        and counts["imported"] == 12
        and not counts["outside_split"],
        "allocation",
    )
    return {"exposure": exposure(root, batch), "planned": dict(counts)}


def reread(root, row, item, record, evidence, metrics):
    p = allocation(root, row)
    p.disposition = record
    target = root / "operator/source-retention" / row["run_ref"]
    report = {
        "copies": {},
        "issues": [],
        "p4_trees": 0,
        "visible_turns": {"hypothesis": 0, "code": 0},
        "p7_admission": False,
    }
    for folder in ("champions", "candidate_workspaces", "workspaces"):
        for source in sorted((p.output / folder).glob("*")):
            name = str(source.relative_to(p.output))
            before = retention._tree(source)
            require(retention._tree(target / name) == before, "changed copy")
            report["copies"][name] = len(before)
    retention._sources(p, metrics, report)
    _account(p, row, evidence, metrics)
    _visibility(p, row, _config(p, row), report)
    retention._isolation(p, report)
    require(same(report, item["retention"]), "retention")
    return report


def exercise_slot(root, row):
    n, ref = row["sequence"], row["run_ref"]
    item = read(root, f"operator/execution/{n:02}.json")
    outcome = item["disposition"]
    require(
        item["exit_code"] == 0 and not item["observed_workspaces"]["issues"], "capture"
    )
    record, evidence, metrics, stop = check_slot(
        row, 0, outcome["costs"]["outer_wall_seconds"]
    )
    require(
        not stop and same(outcome, record) and same(evidence, item["evidence"]),
        "accounting",
    )
    report = reread(root, row, item, record, evidence, metrics)
    formal = n <= 2
    terminal = "evaluated" if formal else "research_concluded"
    require(record["disposition"] == terminal, "scripted terminal")
    log = timeline(allocation(root, row).output)
    require(
        read(root, f"script/{ref}/observations.json")
        == {"formal": formal, "real_requests": 0, "turns": len(log.turns)},
        "unscripted",
    )
    counts = Counter(report["custody"]["counts"])
    totals = Counter(
        screens=int(formal),
        slots=1,
        turns=len(log.turns),
        imports=int(row["imported"]),
        originals=counts["originals"],
        screen_pairs=counts["screen_pairs"],
    )
    for t in log.turns.values():
        action = t.response["action"]
        if action == "observe":
            result = measure(log, t.number)
            require(result.receipt == t.number + 1, "missing checker")
            totals["checks"] += 1
            totals["matches"] += int("match_ref" in t.response)
        if action == "abandon" and "public_judgment" in t.response:
            totals["published"] += 1
        if action == "read_research":
            ref = t.response["ref"]
            require(log.receipt(t, ref) == t.number + 1, "unread")
            entry = t.index[ref]
            if entry.get("origin_scope", "").startswith("import-"):
                require(
                    entry["phase"] == "code" and entry["kind"] == "note", "wrong import"
                )
                totals["import_reads"] += 1
    return totals


def rehearsal():
    root = REHEARSAL
    status = snapshot(root)
    require(
        status["status"] == "complete"
        and status["settled"] == 16
        and read(root, "scripted.json")
        == {"real_requests": 0, "synthetic_probe_and_replies": True},
        "carrier",
    )
    study = projected(root, "rehearsal")
    total = Counter()
    for row in plan(root)["sequential_runs"]:
        total.update(exercise_slot(root, row))
    require(
        total
        == Counter(
            slots=16,
            turns=total["turns"],
            screens=2,
            imports=12,
            import_reads=12,
            checks=20,
            matches=4,
            published=1,
            originals=76,
            screen_pairs=32,
        ),
        "exercise coverage",
    )
    return {
        "carrier": root.name,
        "study": study,
        "counts": dict(total),
        "provider_calls": 0,
    }


def check_preparation(root):
    require(
        root == ROOT
        and not any(
            (root / name).exists() or (root / name).is_symlink()
            for name in ("runs", "operator")
        ),
        "already active",
    )
    original = read(root, "private/preparation.json")
    require(
        original["runtime"] == REV
        and original["stage"] == "prepared"
        and type(original["dispatches"]) is int
        and original["dispatches"] == 0
        and original["pilot_started"] is False
        and original["p7_admission"] is False
        and original["custody"] == "unverified",
        "unexpected status",
    )
    require(same(original["study"], projected(root, "pilot")), "preflight changed")
    snapshots = designs()
    require(tree(root, "private/design") == snapshots, "study files changed")
    committed(snapshots, original["study_commit"])
    closed = rehearsal()
    require(
        same(original["rehearsal"], closed),
        "rehearsal mismatch",
    )
    require(not storage_stop(root, "prelaunch"), "insufficient storage")
    return original


def freeze():
    require(not ROOT.exists(), "never replace a prepared or incomplete allocation")
    require(not storage_stop(CHECK, "prelaunch"), "insufficient storage")
    snapshots = designs()
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    committed(snapshots, revision)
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
        "different runtime",
    )
    closed = rehearsal()
    prepare(ROOT, "pilot")
    for name, data in snapshots.items():
        save(ROOT / "private/design" / name, data)
    save(
        ROOT / "private/preparation.json",
        {
            "runtime": REV,
            "study_commit": revision,
            "stage": "prepared",
            "dispatches": 0,
            "study": projected(ROOT, "pilot"),
            "rehearsal": closed,
            "p7_admission": False,
            "custody": "unverified",
            "pilot_started": False,
        },
    )
    return check_preparation(ROOT)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] in (["--prepare"], ["--check"]), "choose --check or --prepare")
    result = freeze() if sys.argv[1] == "--prepare" else check_preparation(ROOT)
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "runtime",
                    "study_commit",
                    "stage",
                    "dispatches",
                    "study",
                    "p7_admission",
                )
            },
            indent=2,
        )
    )
