"""Read-only reconciliation before reviewer access, including noncontiguous skips."""

import json
import sys
from collections import Counter
from pathlib import Path
from random import Random

import pair
from carrier import UNAVAILABLE, author, selection, terminal, verify_slot
from limits.fixtures import PROBE
from review_closeout import observed
from stop_policy import SLOTS, check_slot, no_run
from study import CHECK, ROOT, SEED, plan, require, verify
from tools.p6_loop_evidence import read, same, tree


def allocate(root):
    """Only verified receivers can use the *author's* copy for source lineage.

    Bundle refs and bytes are checked against their originals without replacing
    any actual H visible index. The historical packet code expects the author's
    original campaign alongside the referenced continuity directory.
    """
    logs = root / "operator/execution"
    require(
        root.resolve() == root and not (logs / "active-slot.json").exists(),
        "active or aliased",
    )
    schedule = plan(root)
    require(same(read(root, "run-plan.json"), schedule), "changed plan")
    rows = schedule["sequential_runs"]
    ds = read(logs, "results.json")["dispositions"]
    end = read(logs, "batch-terminal.json")
    refs = [r["run_ref"] for r in rows]
    order = refs.copy()
    Random(f"review/{SEED}").shuffle(order)
    require(
        len(refs) == SLOTS
        and read(root, "private/mapping.json") == {"review_order": order}
        and [d["run_ref"] for d in ds] == refs,
        "order drift",
    )
    if root == ROOT:
        probe = (
            read(logs, "health.json")
            if (logs / "health.json").is_file()
            else ({} if (logs / "probe-started.json").exists() else None)
        )
    else:
        require(
            root.parent == CHECK
            and read(root, "scripted.json")
            == {"real_requests": 0, "synthetic_probe_and_replies": True},
            "wrong rehearsal",
        )
        probe = PROBE
    expected = terminal(rows, ds, probe, end["elapsed_seconds"], end["execution_stop"])
    require(same(expected, {k: end[k] for k in expected}), "accounting mismatch")
    selected = None
    if (root / "operator/selection.json").is_file():
        selected = selection(root, rows)
        require(
            same(selected, read(root, "operator/selection.json")), "changed eligibility"
        )
    by_ref = {}
    stopped = False
    for row, d in zip(rows, ds, strict=True):
        ref = row["run_ref"]
        run = Path(row["campaign_dir"])
        item = logs / f"{row['sequence']:02}.json"
        prior = (
            selected["chosen"][row["pair"]] if selected and row["imported"] else None
        )
        if d["disposition"] == "not_run":
            if d["terminal_reason"] == UNAVAILABLE:
                require(
                    not stopped
                    and selected
                    and row["imported"]
                    and prior is None
                    and not Path(row["previous_library"]).exists(),
                    "wrong conditional skip",
                )
            else:
                stopped = True
                require(
                    end["execution_stop"]
                    and same(no_run(row, end["execution_stop"]), d),
                    "unexplained gap",
                )
            require(
                not run.exists() and not item.exists(), "dispatch at unused position"
            )
        else:
            saved = read(logs, item.name)
            require(
                not stopped and same(saved["disposition"], d),
                "dispatch after stop or mismatched record",
            )
            if d.get("batch_stop"):
                stopped = True
                require(d["batch_stop"] == end["execution_stop"], "inconsistent stop")
            if row["imported"]:
                require(prior in row["authors"], "wrong author")
                if not stopped:
                    campaign = author(root, prior)
                    projection = pair.verify_import(
                        campaign,
                        Path(row["previous_library"]),
                        run,
                        visible=row["visible"],
                    )
                    require(
                        same(projection, saved["retention"]["reception"]),
                        "changed import",
                    )
                    row = dict(
                        row,
                        previous_library=str(campaign / "public_research/continuity"),
                    )
        by_ref[ref] = (row, d)
    return end, {f"{i:03}": by_ref[ref] for i, ref in enumerate(order, 1)}


def audit(root):
    verify(root)
    if root == ROOT:
        from preflight import designs, projected

        prep = read(root, "private/preparation.json")
        require(
            same(prep["study"], projected(root))
            and tree(root, "private/design") == designs(),
            "study drift",
        )
    end, assigned = allocate(root)
    logs = root / "operator/execution"
    counts = Counter()
    publications = Counter()
    issues = {}
    for row, d in zip(
        plan(root)["sequential_runs"],
        read(logs, "results.json")["dispositions"],
        strict=True,
    ):
        if d["disposition"] == "not_run":
            counts["not_run"] += 1
            continue
        ref = row["run_ref"]
        item = read(logs, f"{row['sequence']:02}.json")
        if d.get("batch_stop") or item["retention"].get("issues"):
            issues[ref] = {
                "stop": d.get("batch_stop"),
                "retention": item["retention"].get("issues"),
                "cost_gaps": d.get("missing_costs"),
            }
            continue
        record, evidence, metrics, fault = check_slot(
            row, item["exit_code"], d["costs"]["outer_wall_seconds"]
        )
        require(
            not fault and same(d, record) and same(evidence, item["evidence"]),
            ref + " costs",
        )
        report = verify_slot(root, row, record, evidence, metrics, capture=False)
        require(same(report, item["retention"]), ref + " retention")
        copies, absent = observed(root, row, item["observed_workspaces"])
        counts.update(
            verified=1,
            candidate_copies=copies,
            deleted_originals=absent,
            imports=int(row["imported"]),
            imported_refs=report["imported_refs"],
            visible_turns=sum(report["visible_turns"].values()),
            p4_trees=report["p4_trees"],
            formal_requests=item["observed_workspaces"]["requests"],
        )
        if not row["imported"]:
            facts = report["publication"]
            publications.update(
                {
                    k: facts[k]
                    for k in (
                        "code_sessions",
                        "offered",
                        "abandoned",
                        "published",
                        "closed",
                    )
                }
            )
            publications.update(authors=1, eligible=int(facts["eligible"]))
    require(
        counts["verified"] + counts["not_run"] + len(issues) == len(assigned) == SLOTS,
        "coverage",
    )
    return {
        "scripted": root != ROOT,
        "terminal": end,
        "observed": dict(counts),
        "authors": dict(publications),
        "unresolved": issues,
    }


if __name__ == "__main__":
    require(sys.argv[1:] == ["--study"], "use --study after terminal")
    print(json.dumps(audit(ROOT), indent=2))
