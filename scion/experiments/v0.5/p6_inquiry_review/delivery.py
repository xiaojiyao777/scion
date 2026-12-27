"""Post-run descriptive checks on the public solver runs. No scoring or solver execution."""

import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from inquiry_plan import ROOT
from review_inquiry import allocation
from tools.p6_loop_evidence import (
    approved_projection,
    binary,
    handoff_copies,
    measure,
    read,
    require,
    same,
    timeline,
    tree,
)
from tools.p6_research_loop import _edits
from tools.p6_warehouse_registry import synchronized_registry


def execution(log, t):
    m = measure(log, t.number)
    request = read(log.public, m.checker_ref.split("/")[0] + "/input/request.json")
    return replace(
        m, budgets=dict(m.budgets, diagnostics=request.get("subject_output_bytes"))
    )


def version(before, draft):
    """H current and C base are different roles. Do not manufacture a same-C pair."""
    require(
        before.role in {"current", "base"} and draft.role == "draft", "wrong versions"
    )
    expected = before.subject.copy()
    for key, body in _edits(draft.turn, draft.turn.state["latest_draft_patch"]).items():
        if body is None:
            del expected[key]
        else:
            expected[key] = body
    return (
        before.runner == draft.runner
        and before.checker == draft.checker
        and expected != before.subject
        and (
            draft.subject == expected or synchronized_registry(before, expected, draft)
        )
    )


def handoff(log, h, t, baseline):
    """A reference, a delivered file, and a number in the H narrative are distinct."""
    require(same(approved_projection(h), t.approved), "H/C mismatch")
    require(
        not {"research_basis", "material_delta"}.intersection(t.approved), "projection"
    )
    # Find the measured cost or distance in prose for manual review, not evidence of use.
    target = baseline.get("total_distance", baseline.get("total_cost"))
    digits = list(str(int(target)))
    pattern = re.compile(r"\b" + "[, ]?".join(digits) + r"\b")
    files = []
    for ref in t.handoff:
        item = t.index[ref]
        origin = item["origin_ref"]
        old = h.index[origin]
        require(binary(log.public, ref) == binary(log.public, origin), "changed copy")
        files.append(
            {
                "kind": old["kind"],
                "origin": origin,
                "received": log.delivered.get((t.session, ref)),
                "dependency_counts": [
                    len(x.get("dependencies", [])) for x in (old, item)
                ],
                "supersedes": [x.get("supersedes_ref") for x in (old, item)],
                "number_in_note": old["kind"] == "note"
                and bool(pattern.search(binary(log.public, ref).decode())),
            }
        )
    return {
        "groups": h.response.get("handoff_observations", []),
        "files": files,
        "number_in_hypothesis": [
            k for k, v in t.approved.items() if pattern.search(str(v))
        ],
    }


def choices(root, log, runs):
    """Count actual offers separately from choices and H's eventual explanation."""
    traces = root / "llm_traces"
    offers, writes, hypotheses = Counter(), Counter(), []
    for t, name in zip(log.turns.values(), sorted(traces.glob("*.json")), strict=True):
        trace = read(traces, name.name)
        options = [rule["properties"] for rule in trace["tool_schema"]["oneOf"]]
        kinds = {
            kind
            for rule in options
            if "write_research" in rule.get("action", {}).get("enum", [])
            for kind in rule.get("kind", {}).get("enum", [])
        }
        if "input" in kinds:
            offers[t.phase] += 1
        if "public_judgment" in t.options:
            offers["public_judgment"] += 1
        if t.response.get("action") == "write_research":
            writes[t.response.get("kind", "unspecified")] += 1
        if t.phase == "code" and not t.state["turn_index"]:
            h = log.at(t.number - 1)
            basis = h.response["research_basis"]
            hypotheses.append(
                {
                    "turn": h.number,
                    "alternatives": len(basis["alternatives_considered"]),
                    "falsifier": bool(basis["falsification_condition"]),
                    "delta": bool(basis["material_delta"]),
                    "handoff": handoff(
                        log,
                        h,
                        t,
                        next(
                            r["objective"]
                            for r in runs.values()
                            if r["current"] and r["role"] == "current"
                        ),
                    ),
                }
            )
    return {"offers": offers, "writes": writes, "approved": hypotheses}


def delivery(row, disposition):
    log = timeline(Path(row["campaign_dir"]))
    require(
        len(log.turns) == disposition["costs"]["physical_calls"], "missing dispatch"
    )
    case = read(log.public, "materials/000001.input")
    require(
        same(case, read(Path(row["initial_tree_ref"]), "data/research/01.json")),
        "assignment",
    )
    older = None
    if row["imported"]:
        previous = Path(row["previous_library"]).parent
        older = read(previous, "materials/000001.input")
        require(not same(case, older), "identical assignments")
    args = (
        {"time_limit_sec": 0.25}
        if row["problem"] == "cvrp"
        else {"time_limit_sec": 2, "max_iterations": 150}
    )
    initial = tree(log.public, "retained_sources/retained-000001/projection")
    final = None
    if disposition["disposition"] == "evaluated":
        (head,) = [
            p
            for p in (log.public / "retained_sources").glob("retained-*")
            if read(p, "source.json")["kind"] == "accepted_head"
        ]
        final = tree(head, "projection")
    hands, runs, pairs = {}, {}, []
    for i, t in log.turns.items():
        if t.phase == "code" and not t.state["turn_index"]:
            copies = (
                handoff_copies(log, t, t.index[t.handoff[0]]["origin_ref"])
                if t.handoff
                else {}
            )
            hands[t.session] = (
                log.at(i - 1).session,
                {k: log.delivered.get((t.session, v)) for k, v in copies.items()},
            )
        if t.response.get("mode") == "subject_run":
            runs[i] = execution(log, t)
    output = {}
    require(
        len(runs)
        == disposition["costs"]["started_subjects"]
        == disposition["costs"]["started_checkers"],
        "unclassified public execution",
    )
    for n, m in runs.items():
        if m.role != "draft":
            require(m.subject == initial, "initial solver drift")
        ref = m.request["input_ref"]
        entry = m.turn.index[ref]
        previous_input = (
            older is not None
            and same(older, m.condition["instance"])
            and entry.get("origin_scope", "").startswith("import-")
        )

        output[n] = {
            "session": m.turn.session,
            "role": m.role,
            "receipt": m.receipt,
            "current": same(m.condition["instance"], case),
            "prior_order": previous_input,
            "seed": m.condition["seed"],
            "settings": m.condition["public_args"] == args,
            "matched": "match_ref" in m.request,
            "limits": m.budgets["request"],
            "objective": m.objective,
            "revision": m.turn.state.get("draft_revision"),
            "submitted": m.role == "draft" and m.subject == final,
        }
        if m.role != "draft":
            continue
        # The initial projection also anchors the version for a later H who made
        # no subject run. It does not give that H a new observation or a pair.
        first = next(b for b in runs.values() if b.role == "current")
        require(first.turn.number < n and version(first, m), "unverified draft")
        output[n]["registry_sync"] = first.subject.get(
            "registry.yaml"
        ) != m.subject.get("registry.yaml")
        prev, links = hands[m.turn.session]
        for k, b in runs.items():
            if (b.role, b.turn.session) not in {
                ("current", prev),
                ("base", m.turn.session),
            }:
                continue
            names = [
                b.checker_ref.rsplit("/", 1)[0] + "/" + s
                for s in ("public.json", "public_request.json", "checker.result")
            ]
            paired = all(name in links for name in names)
            same_limits = same(b.budgets, m.budgets)
            matches = version(b, m)
            equal = same(b.condition, m.condition) and same_limits and matches
            pairs.append(
                {
                    "b": k,
                    "d": n,
                    "origin": b.role,
                    "selected_as_set": paired,
                    "selected": [name in links for name in names],
                    "ref_receipts": [links.get(f) for f in names],
                    "baseline_seen_by_C": b.receipt
                    if b.role == "base"
                    else links.get(b.checker_ref),
                    "equal": equal,
                    "limits_equal": same_limits,
                    "version": matches,
                }
            )
    return {
        "runs": output,
        "comparisons": pairs,
        "choices": choices(Path(row["campaign_dir"]), log, output),
    }


if __name__ == "__main__":
    terminal, blinded = allocation(ROOT)
    require(terminal["status"] == "complete", "incomplete queue")
    print(
        json.dumps(
            {k: delivery(row, d) for k, (row, d) in blinded.items()},
            ensure_ascii=False,
            indent=2,
        )
    )
