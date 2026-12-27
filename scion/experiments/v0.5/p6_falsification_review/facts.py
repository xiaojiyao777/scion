"""Read-only observations after the registered audit. No votes, solver or model calls."""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from p6_falsification_live.audit import ROOT, allocate
from p6_inquiry_review.delivery import choices, execution, version
from tools.p6_loop_evidence import handoff_copies, read, require, same, timeline, tree


def screening(root, row, d):
    summary = read(root, "campaign_summary.json")
    metrics = list((root / "metrics").glob("*.json"))
    stages = summary["run_result"]["protocol_stage_counts"]
    require(
        stages == {"screening": len(metrics), "validation": 0, "frozen": 0}
        and len(metrics) == int(d["disposition"] == "evaluated"),
        "unexpected formal path",
    )
    if not metrics:
        return None
    step = summary["steps"][-1]
    m = read(root, str(metrics[0].relative_to(root)))
    require(
        step["contract_passed"]
        and step["verification_passed"]
        and step["decision_reason_codes"] == m["reason_codes"]
        and m["complete"]
        and not m["failures"]
        and not m["failed_pairs"]
        and m["stage"] == "screening",
        "incomplete result",
    )
    pairs, cases = m["pairs"], m["case_level_results"]
    cv = row["problem"] == "cvrp"
    primary, secondary = (
        ("fleet_violation", "total_distance")
        if cv
        else ("subcategory_splits", "total_cost")
    )
    method = "paired_effect_median" if cv else "seed_vote_majority"
    require(
        len(pairs) == m["valid_pairs"] == m["total_pairs"] == (20 if cv else 12)
        and len(cases) == (5 if cv else 6)
        and m["effect_metric"] == secondary
        and m["case_aggregation"]["method"] == method,
        "screen size or aggregation",
    )
    for pair in pairs:
        delta = pair["metric_deltas"]
        effect = delta[primary] or delta[secondary]
        direction = "win" if effect > 0 else "loss" if effect < 0 else "tie"
        require(pair["comparison"] == direction and pair["time_limit_sec"] == 5, "pair")
    for c in cases:
        group = [t for t in pairs if Path(t["case"]).name == c["case_id"]]
        require(sorted(t["seed"] for t in group) == m["seed_set"], "seeds")
        for k, delta in c["metric_deltas"].items():
            require(median(t["metric_deltas"][k] for t in group) == delta, k)
        if cv:
            require(c["delta"] == 0 and c["comparison"] == "tie", "check CVRP")
        else:
            x, y = [t["comparison"] for t in group]
            require(c["comparison"] == (x if x == y else "tie"), "case vote")
    return {
        "pairs": Counter(t["comparison"] for t in pairs),
        "cases": Counter(t["comparison"] for t in cases),
        "effect_median": median(c["metric_deltas"][m["effect_metric"]] for c in cases),
        "gate": m["gate_outcome"],
        "reasons": m["reason_codes"],
    }


def author(row, d):
    root = Path(row["campaign_dir"])
    log = timeline(root)
    counts = d["costs"]
    require(len(log.turns) == counts["physical_calls"], "dispatch count")
    case = read(log.public, "materials/000001.input")
    initial = tree(log.public, "retained_sources/retained-000001/projection")
    submitted = [
        tree(p, "projection")
        for p in (log.public / "retained_sources").glob("retained-*")
        if read(p, "source.json")["kind"] == "accepted_head"
    ]
    require(len(submitted) == counts["formal_evaluated_rounds"], "submitted head")
    runs, failed, copies, sources = {}, {}, {}, {}
    tests, refused = {}, {}
    for n, t in log.turns.items():
        require(t.ok, "failed generation")
        for feedback in [*t.public_delta, *t.state_delta]:
            if feedback.get("action") == "test_patch":
                tests[n - 1] = {
                    k: feedback[k]
                    for k in ("draft_revision", "outcome", "falsifier_outcome")
                }
            if feedback.get("ok") is False:
                refused[n - 1] = feedback["reason"]
        if t.phase == "code" and not t.state["turn_index"]:
            links = (
                handoff_copies(log, t, t.index[t.handoff[0]]["origin_ref"])
                if t.handoff
                else {}
            )
            copies[t.session] = {
                "author": log.at(n - 1).session,
                "read": {
                    k: log.delivered.get((t.session, v)) for k, v in links.items()
                },
            }
        if t.response.get("action") != "observe":
            continue
        (feedback,) = (
            f for f in log.at(n + 1).public_delta if f["action"] == "observe"
        )
        if feedback["reason_code"] != "COMPLETED":
            failed[n] = feedback["reason_code"]
            continue
        if t.response["mode"] != "subject_run":
            continue
        m = sources[n] = execution(log, t)
        if m.role == "draft":
            require(version(next(iter(sources.values())), m), "draft projection")
        else:
            require(m.subject == initial, "current or base drift")
        runs[n] = {
            "role": m.role,
            "current": same(m.condition["instance"], case),
            "matched": "match_ref" in m.request,
            "seed": m.condition["seed"],
            "args": m.condition["public_args"],
            "limits": m.budgets,
            "receipt": m.receipt,
            "objective": m.objective,
            "submitted": m.role == "draft" and m.subject in submitted,
        }
    require(
        len(runs) == counts["started_checkers"]
        and len(runs) + list(failed.values()).count("SUBJECT_ERROR")
        == counts["started_subjects"]
        and all(m.receipt for m in sources.values()),
        "missing public execution",
    )
    comparisons = []
    for n, m in sources.items():
        if m.role != "draft":
            continue
        link = copies[m.turn.session]
        for k, b in sources.items():
            if k >= n or (b.role, b.turn.session) not in {
                ("current", link["author"]),
                ("base", m.turn.session),
            }:
                continue
            refs = [
                b.checker_ref.rsplit("/", 1)[0] + "/" + name
                for name in ("public.json", "public_request.json", "checker.result")
            ]
            comparisons.append(
                {
                    "before": k,
                    "draft": n,
                    "same_condition": same(b.condition, m.condition),
                    "same_limits": same(b.budgets, m.budgets),
                    "selected": [ref in link["read"] for ref in refs],
                    "read": [link["read"].get(ref) for ref in refs],
                }
            )
    return {
        "phases": Counter(t.phase for t in log.turns.values()),
        "choices": choices(root, log, runs),
        "runs": runs,
        "failed": failed,
        "comparisons": comparisons,
        "tests": tests,
        "refused": refused,
        "formal": screening(root, row, d),
    }


if __name__ == "__main__":
    end, assigned = allocate(ROOT)
    require(
        end["conditional_schedule_complete"]
        and end["execution_stop"] is None
        and end["started"] == 8
        and all(
            (
                row["role"] == "prior"
                and d["disposition"] in {"evaluated", "research_concluded"}
            )
            or (
                row["role"] == "current"
                and d["terminal_reason"] == "no_eligible_publication"
            )
            for row, d in assigned.values()
        ),
        "unexpected schedule",
    )
    results = {
        row["run_ref"]: author(row, d) if not row["imported"] else d["terminal_reason"]
        for row, d in assigned.values()
    }
    print(json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True))
