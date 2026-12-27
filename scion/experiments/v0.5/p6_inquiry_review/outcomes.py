"""Read just this completed batch. Recompute attempts, costs, screening and retained versions.
Python 3.12, no dependencies. No evaluation or model calls, no solver code loaded.
"""

import json
from collections import Counter
from pathlib import Path
from random import Random
from statistics import median

ROOT = Path("/home/clawd/research/scion-experiments/v05-p6-inquiry-sol62-20261227")
LOG = ROOT / "operator/execution"
if not __debug__ or (LOG / "active-slot.json").exists():
    raise RuntimeError("require full checks and a closed batch")


def read(path):
    assert path.resolve().is_relative_to(ROOT)
    return json.loads(path.read_bytes())


def tree(folder):
    assert folder.resolve().is_relative_to(ROOT) and folder.is_dir()
    items = {}
    for f in folder.rglob("*"):
        assert not f.is_symlink()
        if f.is_file():
            items[str(f.relative_to(folder))] = f.read_bytes()
    assert items
    return items


def compare(n):
    return "win" if n > 0 else "loss" if n < 0 else "tie"


def screening(base, row, step, history):
    p = step["protocol_result"]
    m = read(base / p["raw_metrics_ref"])
    cv = row["problem"] == "cvrp"
    primary, effect = (
        ("fleet_violation", "total_distance")
        if cv
        else ("subcategory_splits", "total_cost")
    )
    assert m["effect_metric"] == p["statistical_metric"] == effect
    assert m["case_aggregation"]["method"] == (
        "paired_effect_median" if cv else "seed_vote_majority"
    )
    assert m["stage"] == "screening" and m["complete"] and not m["failures"]
    assert not m["failed_pairs"] and not m["protected_objective_regressions"]
    assert m["seed_set"] == ([320009, 320011, 320027, 320039] if cv else [42, 137])
    pairs, cases = m["pairs"], m["case_level_results"]
    assert len(pairs) == m["total_pairs"] == p["valid_pairs"] == (20 if cv else 12)
    assert len(cases) == (5 if cv else 6)
    for pair in pairs:
        d = pair["metric_deltas"]
        assert (
            pair["comparison"] == compare(d[primary] or d[effect])
            and pair["time_limit_sec"] == 5
        )
    for case in cases:
        group = [t for t in pairs if Path(t["case"]).name == case["case_id"]]
        assert sorted(t["seed"] for t in group) == m["seed_set"]
        delta = {
            k: median(t["metric_deltas"][k] for t in group) for k in (primary, effect)
        }
        assert delta == case["metric_deltas"]
        votes = {t["comparison"] for t in group}
        # Warehouse has two seeds. Any disagreement, including win + tie, is a case tie.
        direction = (
            compare(delta[effect])
            if cv
            else (votes.pop() if len(votes) == 1 else "tie")
        )
        assert case["comparison"] == direction
    medians = {}
    for stat in p["metric_stats"]:
        name = stat["metric_name"]
        vals = [c["metric_deltas"][name] for c in cases]
        rng = Random(42)
        boot = sorted(median(rng.choice(vals) for _ in vals) for _ in range(1000))
        assert (median(vals), boot[25], boot[974]) == (
            stat["median_delta"],
            stat["ci_low"],
            stat["ci_high"],
        )
        medians[name] = [median(vals), boot[25], boot[974]]
    assert medians[effect] == [p["median_delta"], p["ci_low"], p["ci_high"]]
    hist = history["protocol"]["evidence"]["objective_outcome"]["aggregate"]
    assert hist["metric_stats"] == p["metric_stats"]

    def counts(kind, rows):
        result = Counter(v["comparison"] for v in rows)
        for k, suffix in zip(("win", "tie", "loss"), ("wins", "ties", "losses")):
            assert (
                p[f"screening_{kind}_{suffix}"]
                == result[k]
                == hist[("pair_" if kind == "pair" else "") + suffix]
            )
        return [result[k] for k in ("win", "tie", "loss")]

    pc, cc = counts("pair", pairs), counts("case", cases)
    assert cc[0] / len(cases) == hist["win_rate"] == p["screening_case_win_rate"]
    if cv:
        assert cc == [0, 5, 0] and medians[effect] == [0, 0, 0]
        gate, code = "fail", "SCREENING_FAIL_CASE_QUALITY"
    elif hist["win_rate"] >= 0.6 and p["median_delta"] >= 0.001:
        gate, code = "pass", "SCREENING_PASS"
    elif hist["win_rate"] < 0.5 or p["ci_high"] < 0:
        gate, code = "fail", "SCREENING_FAIL_WIN_RATE"
    else:
        gate, code = "expand", "SCREENING_EXPAND_CASE_LEVEL_UNCERTAIN"
    assert gate == m["gate_outcome"] == p["gate_outcome"]
    assert (
        [code]
        == step["decision_reason_codes"]
        == m["reason_codes"]
        == history["decision"]["reason_codes"]
    )
    assert (
        step["contract_passed"]
        and step["verification_passed"]
        and step["canary_result"]["passed"]
    )
    return {
        "metrics": p["raw_metrics_ref"],
        "pair_WTL": pc,
        "case_WTL": cc,
        "median_ci": medians,
        "status": p["statistical_status"],
        "decision": step["decision"],
        "reason": code,
        "diagnostics": step["diagnostic_reason_codes"],
        "versions": m["solver_workdirs"],
    }


def retained(base, row, item, step, screen):
    basepath = "champions/champion_v1"
    copies = {basepath: tree(base / basepath)}
    assert tree(Path(row["initial_tree_ref"])) == copies[basepath]
    if screen:
        refs = screen["versions"]
        head = Path(refs["candidate"])
        assert (
            refs["champion"] == str(base / basepath)
            and head.parent == base / "candidate_workspaces"
        )
        data = tree(head)
        copies[str(head.relative_to(base))] = data
        assert data.keys() == copies[basepath].keys()
        assert {k for k, v in data.items() if v != copies[basepath][k]} == set(
            step["changed_files"]
        )
        saved = item["observed_workspaces"]["copies"][head.name]
        assert (
            saved["original_present"]
            and saved["copy_matches"]
            and tree(Path(saved["copy"])) == data
        )
    assert {k: len(v) for k, v in copies.items()} == item["retention"]["copies"]
    for k, v in copies.items():
        assert tree(Path(row["operator_source_retention_root"]) / k) == v
    kinds = Counter()
    paths = {}
    for p in sorted((base / "public_research/retained_sources").glob("*/source.json")):
        source = read(p)
        kind, origin = source["kind"], Path(source["original_path"])
        data = tree(p.parent / "tree")
        assert (
            data == copies[basepath]
            if kind == "previous_head"
            else data == copies[str(origin.relative_to(base))]
        )
        assert tree(p.parent / "projection") == {
            k: data[k] for k in source["public_paths"]
        }
        kinds[kind] += 1
        paths[kind] = [
            str(p.parent.relative_to(base)),
            str(origin.relative_to(base)),
            origin.exists(),
        ]
    assert sum(kinds.values()) == item["retention"]["p4_trees"]
    return paths


def calls(base, attempts, steps, disp):
    paths = sorted((base / "llm_traces").glob("*.json"))
    assert disp["trace_refs"] == list(map(str, paths))
    rows, actions, totals, rejected = [], Counter(), Counter(), []
    i = 0
    for a, s in zip(attempts, steps, strict=True):
        assert a["accounting_state"] == "closed" and a["round_num"] == s["round"]
        kinds = a["provider_calls"]["by_request_kind"]
        h, c = kinds["hypothesis_research_turn"], kinds["code_research_turn"]
        assert a["provider_calls"]["budget_admitted"] == h + c
        rows.append(
            {
                "turns": [i + 1, i + h + c],
                "H": h,
                "C": c,
                "exported": a["hypotheses_exported"],
                "ready": a["code_candidates_ready"],
                "outcome": s["execution_outcome"]["reason_code"],
            }
        )
        for role, num in (("hypothesis_research", h), ("code_research", c)):
            for j in range(num):
                t = read(paths[i])
                i += 1
                assert (
                    t["ok"] and t["attempt_index"] == 0 and t["model"] == "gpt-6.2-sol"
                )
                ctx = t["structured_context"]
                assert (
                    t["request_kind"] == role + "_turn" and ctx[role]["turn_index"] == j
                )
                action = t["response"]["action"]
                actions[action] += 1
                if action == "finalize_hypothesis" and not t["response"][
                    "hypothesis"
                ].get("target_file"):
                    rejected.append([i, action, "missing_target_file"])
                if j:
                    res = ctx[role]["tool_results"][-1]
                    if not res["ok"] and res["action"] != "finalize_hypothesis":
                        if res.get("result_available_in") == "public_observation":
                            res = ctx["public_observation"]["tool_results"][-1]
                        rejected.append(
                            [
                                i - 1,
                                res["action"],
                                res.get("reason", res.get("reason_code")),
                                res.get("limit_violations"),
                            ]
                        )
                u = t["llm_usage"]
                totals.update(
                    input_tokens=u["input_tokens"],
                    output_tokens=u["output_tokens"],
                    cache_tokens=u["cache_read_input_tokens"],
                    reasoning_tokens=u["reasoning_output_tokens"],
                )
    assert i == len(paths) == disp["costs"]["physical_calls"]
    assert all(disp["costs"][k] == v for k, v in totals.items())
    return rows, actions, rejected


def audit():
    batch = read(LOG / "batch-terminal.json")
    plan = read(ROOT / "run-plan.json")["sequential_runs"]
    rows = read(LOG / "results.json")["dispositions"]
    assert (
        batch["started"] == len(rows) == len(plan) == 16
        and batch["status"] == "complete"
    )
    assert (
        not batch["stop_reason"]
        and read(LOG / "dispositions-progress.json")["dispositions"] == rows
    )
    assert (
        read(LOG / "route.json")["dispatches_upper_bound"] == 0
        and read(LOG / "health.json")["success"]
    )
    results = {}
    allcosts, allcounts, allactions, errors, gaps, outcomes = (
        Counter() for _ in range(6)
    )
    for n, (row, d) in enumerate(zip(plan, rows, strict=True), 1):
        ref = f"slot-{n:02}"
        base = ROOT / "runs" / ref
        item = read(LOG / f"{n:02}.json")
        assert (
            row["run_ref"] == ref == d["run_ref"] and str(base) == row["campaign_dir"]
        )
        assert (
            not item["exit_code"] and item["disposition"] == d and not d["batch_stop"]
        )
        c = read(base / "campaign_summary.json")
        st = read(base / "status.json")
        for k in (
            "proposal_runtime",
            "run_result",
            "branches",
            "champion_version",
            "n_steps",
            "total_rounds",
        ):
            assert st[k] == c[k]
        assert (
            c["champion_version"] == 1
            and c["run_result"]["stop_reason"] == d["terminal_reason"]
        )
        assert (
            c["proposal_runtime"]["provider_calls"]["budget_admitted"]
            == d["costs"]["physical_calls"]
        )
        assert c["n_steps"] == len(c["steps"]) == c["run_result"]["scheduled_calls"]
        attempts, actions, refusals = calls(
            base, c["proposal_runtime"]["attempts"], c["steps"], d
        )
        outcomes.update(a["outcome"] for a in attempts)
        allactions.update(actions)
        step = c["steps"][-1]
        history = read(base / "research_history.jsonl")
        assert (
            history["outcome"]["reason_code"]
            == step["execution_outcome"]["reason_code"]
        )
        evaluated = d["disposition"] == "evaluated"
        assert c["run_result"]["evaluated_rounds"] == int(evaluated) and c[
            "run_result"
        ]["protocol_stage_counts"] == {
            "screening": int(evaluated),
            "validation": 0,
            "frozen": 0,
        }
        screen = screening(base, row, step, history) if evaluated else None
        assert not item["evidence"]["verification_diagnostic_refs"] and not list(
            (base / "metrics").glob("v8_failure_*.json")
        )
        paths = retained(base, row, item, step, screen)
        if screen:
            branch = next(b for b in c["branches"] if b["id"] == step["branch_id"])
            assert str(base / branch["source_tree"]) == screen["versions"]["candidate"]
            screen.update(branch=branch["state"], changed=step["changed_files"])
        else:
            assert (
                base / "public_research" / c["run_result"]["conclusion_ref"]
            ).is_file()
        custody = item["retention"]["custody"]
        counts = custody["counts"]
        assert (
            not custody["issues"]
            and not custody["failed_ordinals"]
            and not item["retention"]["issues"]
        )
        assert (
            not item["evidence"]["issues"] and not item["observed_workspaces"]["issues"]
        )
        ex = sorted((base / "formal_execution").glob("execution-*"))
        assert (
            len(ex)
            == counts["records"]
            == counts["expected"]
            == item["observed_workspaces"]["requests"]
        )
        if evaluated:
            r0, r1 = (read(e / "request.json") for e in ex[:2])
            assert (
                r0 == r1
                and r0["seed"] == 77
                and r0["workspace"] == screen["versions"]["candidate"]
            )
        for e in ex:
            assert (
                read(e / "result.json")["status"] == "completed"
                and len(list(e.glob("case.*"))) == 1
            )
        gaps.update(custody["gaps"])
        allcounts.update(
            {
                k: v
                for k, v in counts.items()
                if k
                in (
                    "originals",
                    "owner_writable_cases",
                    "verification_checked",
                    "canary_checked",
                    "screening_checked",
                    "screen_pairs",
                    "records",
                    "missing",
                    "unexpected",
                    "imports_checked",
                )
            }
        )
        public = base / "public_research"
        failed = {}
        starts = Counter()
        for rec in sorted(public.glob("observation-*/record.json")):
            x = read(rec)
            for k, name in (
                ("subject", "started_subjects"),
                ("checker", "started_checkers"),
                ("analysis", "started_analyses"),
            ):
                starts[name] += int(x["usage"].get(k, {}).get("started", False))
            if x["mode"] == "subject_run":
                assert x["reason_code"] == "COMPLETED" and x["data"] == "valid"
            elif x["reason_code"] != "COMPLETED":
                failed[rec.parent.name] = x["reason_code"]
                errors[x["reason_code"]] += 1
        assert all(d["costs"][k] == v for k, v in starts.items())
        tests = []
        for path in sorted(public.glob("development-tests/*/*/result.json")):
            test = read(path)["feedback"]
            assert test["outcome"] == "passed"
            tests.append(
                [
                    test["draft_revision"],
                    test["falsifier_outcome"],
                    test.get("falsifier_diagnostic"),
                ]
            )
        assert actions["test_patch"] == len(tests)
        allcosts.update({k: v for k, v in d["costs"].items() if v is not None})
        results[ref] = {
            "arm": row["arm"],
            "pair": row["pair"],
            "disposition": d["disposition"],
            "validity": c["run_result"]["run_validity"]["reason"],
            "attempts": attempts,
            "local_rejections": refusals,
            "analyses_failed": failed,
            "dev_test_falsifiers": tests,
            "costs": d["costs"],
            "source_paths": paths,
            "custody_gaps": custody["gaps"],
            "screen": screen,
        }
    assert all(v is None or allcosts[k] == v for k, v in batch["costs"].items())
    summary = {
        "start_utc": read(LOG / "start.json")["utc"],
        "finished_utc": batch["finished_utc"],
        "elapsed_seconds": batch["elapsed_seconds"],
        "costs": batch["costs"],
        "probe": batch["probe"],
        "outcomes": outcomes,
        "H": sum(a["H"] for r in results.values() for a in r["attempts"]),
        "C": sum(a["C"] for r in results.values() for a in r["attempts"]),
        "actions": allactions,
        "analysis_errors": errors,
        "custody": allcounts,
        "custody_gaps": gaps,
        "p4_trees": sum(len(r["source_paths"]) for r in results.values()),
    }
    return {"summary": summary, "slots": results}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, ensure_ascii=False))
