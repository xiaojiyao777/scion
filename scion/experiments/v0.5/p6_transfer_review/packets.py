"""Two distinct offline views, with stable labels across stages. No trial writes."""

import json
import os
from collections import Counter
from pathlib import Path
from random import Random

from packet_loop import HIDDEN, attempts, clean, event, executions
from pilot_plan import ROOT, plan, save
from tools.p6_loop_evidence import read, require, same, timeline

REVIEW = ROOT.parent / "v05-p6-transfer-review-20261227"


def allocation():
    schedule = read(ROOT, "run-plan.json")
    require(same(schedule, plan(ROOT)), "allocation")
    rows = schedule["sequential_runs"]
    logs = ROOT / "operator/execution"
    terminal = read(logs, "batch-terminal.json")
    require(
        terminal["status"] == "complete"
        and terminal["started"] == len(rows) == 12
        and not (logs / "active-slot.json").exists(),
        "not a completed trial",
    )
    ds = read(logs, "results.json")["dispositions"]
    require(Counter(d["disposition"] for d in ds) == terminal["dispositions"], "counts")
    paired = list(zip(rows, ds, strict=True))
    for row, d in paired:
        saved = read(logs, f"{row['sequence']:02}.json")
        require(
            d["run_ref"] == row["run_ref"]
            and same(d, saved["disposition"])
            and d["evidence_status"] == "usable"
            and not saved["retention"]["issues"]
            and not saved["observed_workspaces"]["issues"],
            "settlement",
        )
    Random("review/2026122619").shuffle(paired)
    require(
        [r["run_ref"] for r, d in paired]
        == read(ROOT, "private/mapping.json")["review_order"],
        "review order",
    )
    return {f"{i:03}": pair for i, pair in enumerate(paired, 1)}


def view(row, d, details):
    root = Path(row["campaign_dir"])
    require(
        [str(p) for p in sorted((root / "llm_traces").glob("*.json"))]
        == d["trace_refs"],
        "traces",
    )
    log = timeline(root)
    require(
        len(log.turns) == d["costs"]["physical_calls"]
        and all(t.question == row["question"] for t in log.turns.values()),
        "turns",
    )
    history = (
        {"import-000001": Path(row["previous_library"])} if row["imported"] else {}
    )
    cases = [
        read(p.parent, p.name)
        for p in sorted(
            (Path(row["initial_tree_ref"]) / "data/research").glob("*.json")
        )
    ]
    require(len(cases) == (1 if row["role"] == "prior" else 4), "orders")
    spec = {
        "seed": 29,
        "public_args": {"time_limit_sec": 0.25}
        if row["problem"] == "cvrp"
        else {"time_limit_sec": 2, "max_iterations": 150},
    }
    bundle = {
        "question": row["question"],
        "orders": cases,
        **spec,
        "events": [event(log, t, history, details) for t in log.turns.values()],
    }
    if details:
        checks, pairs = executions(log, {**spec, "instance": cases[0]})
        for check in checks:
            check.pop("current", None)
            check["current_positions"] = [
                i
                for i, case in enumerate(cases, 1)
                if same(check.get("instance"), case)
            ]
        bundle.update(
            executions=checks,
            pairs=pairs,
            attempts=attempts(root, len(log.turns)),
            disposition=d["disposition"],
            terminal_reason=d["terminal_reason"],
        )
    return bundle


def packet(row, d, details=False):
    aliases = {}
    initial = clean(view(row, d, False), aliases)
    if not details:
        return initial
    source = clean(view(row, d, True))
    source["first_view_documents"] = {v: k for k, v in aliases.items()}
    return source


def publish(details=False):
    stage = "source" if details else "initial"
    if details:
        require(
            (REVIEW / "records/initial-closed.json").is_file(),
            "initial reviews not closed",
        )
    mapping = allocation()
    if not details:
        save(
            REVIEW / "records/map.json",
            {k: r["run_ref"] for k, (r, _) in mapping.items()},
        )
    for k, (r, d) in mapping.items():
        data = packet(r, d, details)
        if details:
            checks = read(REVIEW, "records/links.json")[k]
            for e in data["events"]:
                for doc in e.get("complete_before_response", []):
                    if "missing_origin" in doc:
                        corrected = [
                            v
                            for v in checks["previous_and_handoff"]
                            if v["turn"] == e["turn"] and v["ref"] == doc["ref"]
                        ]
                        require(len(corrected) == 1, "unresolved origin")
                        doc["legacy_origin_warning"] = doc.pop("missing_origin")
                        doc["origin"] = corrected[0]["scope"]
            data["verified_records"] = clean(checks)
        body = json.dumps(data, ensure_ascii=False)
        require(not HIDDEN.search(body), "unexpected identifier")
        save(REVIEW / stage / (k + ".json"), data)


if __name__ == "__main__":
    import sys

    os.umask(0o077)
    require(sys.argv[1:] in (["initial"], ["source"]), "choose view")
    publish(sys.argv[1] == "source")
