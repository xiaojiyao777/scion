"""Read-only audit of the completed eight allocations. Never execute proposal text."""

import json
from collections import Counter
from pathlib import Path

import yaml
from loop_study import ROOT, study
from tools.p6_loop_evidence import measure, require, same, timeline, tree
from tools.p6_research_loop import _edits, acted


def verify_delta(before, after, edits, problem):
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    require(
        all(k in changed and after.get(k) == v for k, v in edits.items()),
        "unmatched patch",
    )
    extra = changed - edits.keys()
    if extra:
        require(
            problem == "wh" and extra == {"registry.yaml"}, "unexpected source changes"
        )
        original = yaml.safe_load(before["registry.yaml"])
        for item in original["operators"]:
            item.setdefault("category", "")
        require(
            same(original, yaml.safe_load(after["registry.yaml"])),
            "registry values changed",
        )
    return sorted(extra)


def confirm_tree(h, row, log, entry):
    root = log.root
    baseline = tree(root, "champions/champion_v1")
    require(baseline == tree(h.fixture(row["pair"]), "tree"), "different baseline")
    start = root / "public_research/retained_sources/retained-000001"
    require(tree(start, "tree") == baseline, "P4 start mismatch")
    require(
        entry["projection_available"] and entry["workspace_still_present"],
        "no P4 match",
    )
    require(entry["history_patch_matches_screened_files"], "history differs")
    candidate = tree(root, entry["screened_tree"])
    end = log.at(len(log.turns))
    require(
        end.response["action"] == "ready"
        and end.state["draft_revision"] == entry["exported_revision"],
        "ready mismatch",
    )
    edits = _edits(end, end.state["latest_draft_patch"])
    require(sorted(edits) == entry["history_patch_files"], "history inventory")
    extra = verify_delta(baseline, candidate, edits, row["pair"])
    require(
        sorted([*edits, *extra]) == sorted(entry["changed_files"]), "unlisted changes"
    )
    require(len(entry["drafts"]) == 1, "unexpected draft coverage")
    draft = entry["drafts"][0]
    require(
        draft["exported_revision"]
        and draft["matches_screened_projection"]
        and not draft["changed_paths_outside_execution"],
        "draft projection",
    )
    return {
        "ready_turn": end.number,
        "revision": entry["exported_revision"],
        "executed_draft": draft["observation"],
        "projected_files": draft["executed_files"],
        "complete_tree_files": len(candidate),
        "changed_by_patch": sorted(edits),
        "registry_reserialized_with_empty_category": bool(extra),
        "same_draft_projection_and_screened_files": True,
        "submitted_edits_match_history_and_full_tree": True,
        "start_and_candidate_checked": True,
    }


def inspect_turns(h, row, log, entry):
    measurements, errors, prior, attempts, reads = [], [], [], [], []
    actions = Counter()
    case = h.cases()[row["pair"]]
    ready = log.at(len(log.turns))
    selected = (log.root / entry["screened_tree"]).parent
    projections = {
        "draft": tree(selected, "projection"),
        "start": tree(log.public, "retained_sources/retained-000001/projection"),
    }
    for n, t in log.turns.items():
        require(t.ok and t.question == case["question"], "missing or different request")
        raw = t.response
        act = raw["action"]
        actions[t.phase[0] + "." + (raw["mode"] if act == "observe" else act)] += 1
        for fb in t.public_delta + t.state_delta:
            if (
                fb.get("ok") is False
                and fb.get("result_available_in") != "public_observation"
            ):
                errors.append(
                    [
                        n - 1,
                        fb["action"],
                        fb.get("reason_code") or fb.get("reason") or fb.get("error"),
                    ]
                )
        if act == "read_research":
            pages = raw.get("pages", [raw])
            reads.append([n, "pages" in raw, len(pages)])
        if act == "finalize_hypothesis" and log.at(n + 1).phase == "code":
            acted(log, t)
            attempts.append({"H": n, "C": n + 1, "refs": raw.get("handoff_refs", [])})
        if act == "abandon":
            acted(log, t)
            attempts[-1]["abandon"] = n
        if act != "observe" or raw["mode"] != "subject_run":
            continue
        m = measure(log, n)
        require(
            same(m.condition["instance"], case["instance"])
            and m.condition["seed"] == case["seed"]
            and m.condition["public_args"] == case["public_args"],
            "not current main order",
        )
        require(
            m.subject == projections["draft" if m.role == "draft" else "start"],
            "source mismatch",
        )
        expected = {} if row["pair"] == "cv" else {"operator_selection": "registry"}
        require(same(m.condition["source_config"], expected), "config drift")
        folder = log.public / Path(m.checker_ref).parent
        ref = (
            h.OFFLINE
            / "hc"
            / row["run_ref"]
            / "campaign/public_research/observation-000001"
        )
        require(
            m.runner == tree(ref, "runner") and m.checker == tree(ref, "checker"),
            "runner or checker drift",
        )
        usage = h.read(folder / "record.json")["usage"]
        measurements.append(
            {
                "turn": n,
                "session": t.session,
                "role": m.role,
                "receipt": m.receipt,
                "checker": m.checker_ref,
                "read_checker": raw.get("read_checker", False),
                "objective": m.objective,
                "budgets": m.budgets,
                "subject_wall": usage["subject"]["wall_seconds"],
                "subject_cpu": usage["subject"]["cpu_seconds"],
            }
        )
    for (session, ref), n in log.delivered.items():
        if ref.startswith(("continuity/", "handoff-")):
            e = log.at(n).index[ref]
            prior.append(
                [session, n, ref, e["kind"], e.get("origin_scope"), e.get("origin_ref")]
            )
    return {
        "measurements": measurements,
        "received_material": prior,
        "actions": actions,
        "failures": errors,
        "reads": reads,
        "links": attempts,
        "last": ready.number,
    }


def verify_frozen(h, formal_audit):
    # The launch audit insists on an empty bytecode cache. Post-run, retain and
    # verify every generated cache against the archived source without loading it.
    from launch_loop import designs, snapshot_name

    with h.archive() as archive:
        source = {
            Path(f.name): archive.extractfile(f).read() for f in archive if f.isfile()
        }
    caches = formal_audit.verify_copy(h.SOURCE, source)
    require(
        h.files(h.PRIVATE / "design")
        == {Path(snapshot_name(f)): f.read_bytes() for f in designs()},
        "design drift",
    )
    require(h.files(ROOT / "inputs") == h.inputs(), "inputs differ")
    return {"source_files": len(source), "verified_cache_files": len(caches)}


def audit():
    with study() as h:
        import formal_audit
        from health_loop import snapshot

        frozen = verify_frozen(h, formal_audit)
        state = snapshot(ROOT)
        require(
            state["settled"] == 8
            and not state["issues"]
            and state["terminal"]["stop_reason"] is None
            and not state["missing_capture_items"]
            and state["captures"] == 8
            and state["dispatch_exit"] == state["exposure_exit"] == 0,
            "incomplete batch",
        )
        exposure = h.read(h.PRIVATE / "postrun-exposure.json")
        require(
            not exposure["unrecognized"] and not any(exposure["matches"].values()),
            "exposure conflict",
        )
        plan = h.read(ROOT / "run-plan.json")
        require(plan == h.plan(), "plan changed")
        rows = h.read(h.EXEC / "results.json")["dispositions"]
        out = {}
        for row, d in zip(plan["sequential_runs"], rows, strict=True):
            ref = row["run_ref"]
            r = ROOT / "runs" / ref
            require(d["run_ref"] == ref and str(r) == row["campaign_dir"], "allocation")
            summary = h.read(r / "campaign_summary.json")
            status = h.read(r / "status.json")
            require(
                all(
                    status[k] == summary[k]
                    for k in (
                        "run_result",
                        "proposal_runtime",
                        "campaign_id",
                        "champion_version",
                    )
                ),
                "native conflict",
            )
            paths = sorted((r / "llm_traces").glob("*.json"))
            require([str(p) for p in paths] == d["trace_refs"], "trace coverage")
            f = formal_audit.audit(r, summary, paths)
            require(
                not f["unlinked_metrics"] and f["formal_count"] == 1, "screening count"
            )
            final = f["attempts"][-1]
            log = timeline(r)
            binding = confirm_tree(h, row, log, final)
            observations = inspect_turns(h, row, log, final)
            require(
                len(observations["links"]) == len(f["attempts"]), "different H/C count"
            )
            raw = h.read(r / final["stage"]["metrics"])
            require(
                raw["complete"]
                and raw["total_pairs"] == raw["valid_pairs"] == len(raw["pairs"]),
                "metric gap",
            )
            protocol = summary["steps"][-1]["protocol_result"]
            costs = d["costs"]
            record = h.read(h.EXEC / f"{row['sequence']:02}.json")
            require(
                record["disposition"] == d and record["exit_status"] == 0, "slot record"
            )
            checkpoints = record["evidence"]["public_usage_checkpoints"]
            require(
                len(observations["measurements"])
                == costs["started_subjects"]
                == costs["started_checkers"],
                "observation gap",
            )
            records = [
                h.read(p) for p in (log.public).glob("observation-*/record.json")
            ]
            outcomes = Counter((v["mode"] + "." + v["reason_code"]) for v in records)
            out[ref] = {
                "formal": f,
                "frozen": frozen,
                "binding": binding,
                **observations,
                "costs": costs,
                "checkpoints": checkpoints,
                "execution_outcomes": outcomes,
                "metric_stats": protocol["metric_stats"],
                "runtime_ratio_median": protocol.get("runtime_ratio_median"),
            }
        return out


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
