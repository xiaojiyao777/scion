"""Read the four completed slots. Do not use the prelaunch tree equality check after screening."""

import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import dispatch
import formal_audit
import handoff_plan as h
from evidence import REVIEW
from tools.p6_material_reuse import require


def frozen_files():
    # The archived program must still match every original byte. The only extra files
    # accepted by this post-run reader are reproducible CPython timestamp caches.
    with h.archive() as archive:
        expected = {Path(m.name): archive.extractfile(m).read() for m in archive if m.isfile()}
    caches = formal_audit.verify_copy(h.SOURCE, expected)
    actual = h.files

    def verified(root):
        files = actual(root)
        if root.is_relative_to(h.SOURCE):
            for path in caches:
                absolute = h.SOURCE / path
                if absolute.is_relative_to(root):
                    del files[absolute.relative_to(root)]
        return files

    with patch.object(h, "files", verified):
        dispatch.audit(h.read(h.ROOT / "run-plan.json"))
    return caches


def outcomes():
    end = h.read(h.EXEC / "batch-terminal.json")
    require(
        not (h.EXEC / "active-slot.json").exists()
        and end["started"] == 4
        and end["stop_reason"] is None,
        "expected completed December 14 batch",
    )
    clock = h.read(h.EXEC / "batch-clock.json")
    elapsed = (
        datetime.fromisoformat(end["finished_utc"]) - datetime.fromisoformat(clock["started_utc"])
    ).total_seconds()
    require(0 < elapsed <= 14400, "batch deadline")
    health = h.read(h.EXEC / "health.json")
    require(
        health["model"] == h.base.MODEL
        and health["success"]
        and health["dispatches_upper_bound"] == 1,
        "probe",
    )
    caches = frozen_files()
    post = h.read(h.PRIVATE / "postrun-exposure.json")
    require(not any(post["matches"].values()) and not post["unrecognized"], "exposure")
    formal = h.read(h.PRIVATE / "formal-audit.json")
    require(formal == formal_audit.batch(), "formal evidence changed")
    runs = h.read(h.EXEC / "results.json")["dispositions"]
    totals = Counter()
    by_slot = {}
    for row, d in zip(h.plan()["sequential_runs"], runs, strict=True):
        ref = row["run_ref"]
        (label,) = [k for k, r in h.labels().items() if r == ref == d["run_ref"]]
        log = h.read(h.EXEC / f"{ref[-2:]}.json")
        require(
            log["disposition"] == d
            and log["evidence"]["trace_budget_matches"]
            and log["evidence"]["terminal_projection_matches"]
            and log["exit_status"] == 0,
            "terminal",
        )
        capture = h.read(h.OP / f"source-retention/{ref}/capture.json")
        require(not capture["missing"], "missing champion")
        for copy in capture["copied"]:
            require(
                h.files(Path(copy["original_ref"])) == h.files(Path(copy["retained_ref"])) != {},
                "retained tree differs",
            )
        path = REVIEW / "packets/process" / label
        timeline = h.read(path / "timeline.json")
        data = timeline["observations"]
        cost = d["costs"]
        require(
            len(d["trace_refs"]) == len(timeline["events"]) == cost["physical_calls"] <= 144
            and cost["outer_wall_seconds"] <= 3600
            and cost["formal_evaluated_rounds"] == 1
            and cost["public_storage_bytes"] <= 2**30,
            "slot cap",
        )
        for component in ("subject", "analysis", "checker"):
            field = "started_" + ("analyses" if component == "analysis" else component + "s")
            count = sum(a["resources"].get(component, {}).get("started", False) for a in data)
            require(count == cost[field] <= 48, "process count")
        tokens = Counter()
        for file in d["trace_refs"]:
            trace = h.read(Path(file))
            usage = trace["llm_usage"]
            for k, name in (
                ("input_tokens", "input_tokens"),
                ("output_tokens", "output_tokens"),
                ("reasoning_tokens", "reasoning_output_tokens"),
                ("cache_tokens", "cache_read_input_tokens"),
            ):
                tokens[k] += usage[name]
        require(all(cost[k] == v for k, v in tokens.items()), "token reconciliation")
        first = next(e for e in timeline["events"] if "approved_hypothesis" in e)
        snap = h.read(Path(d["trace_refs"][int(first["id"][1:]) - 1]))
        observe = [
            a["properties"]["source_role"]["enum"]
            for a in snap["tool_schema"]["oneOf"]
            if "source_role" in a["properties"]
        ]
        ctx = snap["structured_context"]
        require(observe == [["base", "draft"]], "C observe options")
        (attempt,) = formal[ref]["attempts"]
        raw = h.read(Path(row["campaign_dir"]) / attempt["stage"]["metrics"])
        by_slot[ref] = {
            "label": label,
            "costs": {k: v for k, v in cost.items() if v is not None},
            "checkpoints": log["evidence"]["public_usage_checkpoints"],
            "c_remaining": ctx["code_research"]["remaining_research_turns"],
            "physical_remaining": ctx["public_observation"]["research_run"]["provider_calls"][
                "remaining"
            ],
            "case_counts": dict(Counter(x["comparison"] for x in raw["case_level_results"])),
            "pair_counts": dict(Counter(x["comparison"] for x in raw["pairs"])),
            "verified_extra_candidate_caches": len(attempt["verified_workspace_bytecode"]),
            "failed_executions": {
                a["id"]: a["reason"] for a in data if a["execution"] != "completed"
            },
        }
        totals.update(by_slot[ref]["costs"])
    require(
        end["admitted_dispatch_accounting_upper_bound"] == totals["physical_calls"] <= 576,
        "dispatch accounting",
    )
    require(
        post["runtime"]
        == {"subject": totals["started_subjects"], "checker": totals["started_checkers"]},
        "inputs",
    )
    return {
        "verified_source_caches": caches,
        "batch_seconds": elapsed,
        "totals": dict(totals),
        "slots": by_slot,
    }


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] == ["check"], "check after formal review and packet export")
    report = outcomes()
    target = h.PRIVATE / "outcomes.json"
    if target.exists():
        require(h.read(target) == report, "outcomes changed")
    else:
        h.save(target, report)
    print(report["batch_seconds"], report["totals"])
