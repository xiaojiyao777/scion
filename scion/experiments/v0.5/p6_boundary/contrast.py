"""Secondary, read-only negative controls. Swapped pages never leave memory."""

import argparse
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read, require, same

from .audit import inspect, reconcile
from .run import PROBLEMS, cases_for, configuration, limits, sources, table
from .script import REQUEST, authors


def room(ctx, extra_bytes):
    """Could the recorded repair path fit here? Not a reservation or admission rule."""
    public = ctx["public_observation"]
    usage, budget = public["usage"], public["limits"]
    research, dev = public["research_run"], ctx["code_research"]
    require(
        same(budget, configuration()["budget"])
        and usage["started_subjects"] == usage["started_checkers"] == 5,
        "wrong usage or settings on receipt",
    )
    suite = limits()["max_test_suite_timeout_sec"]
    require(
        research["formal_submission_allowed"]
        and research["provider_calls"]["remaining"] >= 8
        and dev["remaining_research_turns"] >= 7
        and dev["remaining_test_calls"] == 1
        and dev["remaining_test_timeout_sec"] >= suite
        and public["remaining_actions"] >= 14
        and budget["max_subject_runs"] - usage["started_subjects"] >= 6
        and budget["max_checker_runs"] - usage["started_checkers"] >= 6
        and budget["total_wall_seconds"] - usage["wall_seconds"]
        >= REQUEST["wall_seconds"] * 6
        and budget["total_cpu_seconds"] - usage["cpu_seconds"]
        >= REQUEST["cpu_seconds"] * 6
        and research["outer_wall_remaining_sec"] >= REQUEST["wall_seconds"] * 6 + suite
        and budget["max_storage_bytes"] - usage["stored_bytes"] >= extra_bytes > 0,
        "insufficient recorded repair budget",
    )


def fresh(log, path):
    seen = set()
    for n in [3] + [x["turn"] for x in path["pairs"]]:
        request, received = log.at(n), log.at(n + 1)
        new = {
            ref
            for ref in received.index.keys() - request.index.keys()
            if ref.endswith("/checker.result")
        }
        if n == 3:
            refs = [received.public_delta[-1]["ref"]]
        else:
            refs = [r["readback"]["ref"] for r in received.public_delta[0]["runs"]]
        require(
            len(new) == len(refs) and new == set(refs) and not new & seen,
            "repeated or stale checker page",
        )
        seen.update(new)
    require(len(seen) == path["public_runs"], "wrong physical count")


def _context(log, n):
    file = sorted((log.root / "llm_traces").glob("*.json"))[n - 1]
    return read(log.root, str(file.relative_to(log.root)))["structured_context"]


def _runs(ctx):
    return ctx["public_observation"]["tool_results"][-1]["runs"]


def _react(log, report, entry, peer):
    """Hold the submitted input fixed, replay to the first action only."""
    cases = cases_for(report["problem"])
    _, act = authors(cases, cases.instances()[report["followup"]], report["first"])
    link = report["handoff"]
    for n in range(link["first_c"], link["receipt"]):
        actual = act(SimpleNamespace(structured_context=_context(log, n)))
        require(same(actual, log.at(n).response), "different prefix")
    hybrid = deepcopy(entry)
    for current, other in zip(_runs(hybrid), _runs(peer), strict=True):
        require(
            current["source_condition"]["role"] == other["source_condition"]["role"],
            "swapped side",
        )
        current["readback"] = other["readback"]
    return act(SimpleNamespace(structured_context=hybrid))


def exchange(root, support, reverse):
    a, b = (
        timeline(root / report["slot"] / "campaign") for report in (support, reverse)
    )
    fresh(a, support)
    fresh(b, reverse)
    receipt = support["handoff"]["receipt"]
    require(
        receipt == reverse["handoff"]["receipt"]
        and all(same(a.at(n).response, b.at(n).response) for n in range(1, receipt - 2))
        and not same(a.at(receipt - 2).response, b.at(receipt - 2).response)
        and same(a.at(receipt - 1).response, b.at(receipt - 1).response),
        "different prefix or identical followup",
    )
    x, y = _context(a, receipt), _context(b, receipt)
    stored = _context(b, reverse["response"]["ready"])["public_observation"]["usage"][
        "stored_bytes"
    ]
    extra = stored - y["public_observation"]["usage"]["stored_bytes"]
    for ctx in (x, y):
        room(ctx, extra)
    require(
        a.at(receipt).response["action"] == "ready"
        and b.at(receipt).response["action"] == "write_research"
        and same(_react(a, support, x, y), b.at(receipt).response)
        and same(_react(b, reverse, y, x), a.at(receipt).response),
        "fixed or order-driven action",
    )
    return [support["slot"], reverse["slot"]]


def check(root):
    sources(root)
    require(
        same(read(root, "plan.json"), table())
        and same(
            read(root, "terminal.json"), [dict(r, status="completed") for r in table()]
        ),
        "wrong matrix",
    )
    result = reconcile([inspect(root / r["slot"], r) for r in table()])
    require(same(result, read(root, "result.json")), "different retained result")
    controls = []
    for problem in PROBLEMS:
        for first in ("base", "draft"):
            group = {
                p["followup"]: p
                for p in result["paths"]
                if p["problem"] == problem and p["first"] == first
            }
            controls.append(exchange(root, group["S"], group["X"]))
    return {
        "script_pairs": controls,
        "synthetic_swaps": 2 * len(controls),
        "model_assignments": 0,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    print(json.dumps(check(cli.parse_args().root), indent=2))
