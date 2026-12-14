"""Read terminal H/C, screening and source evidence. Never replay a patch or a solver."""

import json
import marshal
import os
import struct
import sys
from collections import Counter
from importlib.util import MAGIC_NUMBER, cache_from_source
from pathlib import Path

import handoff_plan as h
from scion.core.public_refs import public_case_ref, redact_public_refs
from tools.p6_material_reuse import file_bytes, require
from tools.p7_confirmation_audit import (
    COUNT_FIELDS,
    bounded_path,
    original_candidate_workspace,
    resolved_workspace,
    stage_audit,
)

H = "hypothesis_research_turn"
C = "code_research_turn"
FINAL = "code_research_finalize"
COUNTS = ("hypotheses_exported", "patches_completed", "code_candidates_ready")


def screening(campaign, step):
    """Check native raw pairs even when the candidate failed the gate."""
    p = step["protocol_result"]
    path = bounded_path(p["raw_metrics_ref"], (campaign,))
    require(path.parent == campaign / "metrics", "wrong metric directory")
    raw = h.read(path)
    require(p["stage"] == raw["stage"] == "screening", "unexpected stage")
    require(
        p["case_ids"] == [public_case_ref(case, base_dir=campaign) for case in raw["case_ids"]],
        "different case grid",
    )
    keys = ("gate_outcome", "reason_codes", "seed_set", "total_pairs", *COUNT_FIELDS)
    require(all(p[k] == raw[k] for k in keys), "different stage summaries")
    # The existing grid checker calls screening "expanded_screening" internally.
    # It checks coverage of the recorded cells only. No expansion is inferred.
    grid = {"stage": "expanded_screening", "cases": raw["case_ids"], "seeds": raw["seed_set"]}
    checked = stage_audit(grid, path, raw)
    roots = raw["solver_workdirs"]
    candidate = original_candidate_workspace(roots["candidate"], campaign)
    require(roots["champion"] == str(campaign / "champions/champion_v1"), "different baseline")
    for pair in raw.get("case_path_resolution", {}).get("cases", {}).values():
        for side in ("candidate", "champion"):
            root = resolved_workspace(pair.get(side, {}))
            require(root in (None, roots[side]), "different solver workspaces")
    return {
        "metrics": str(path.relative_to(campaign)),
        "pairs": checked["pair_outcomes"],
        "coverage": checked["disposition"],
        **{
            k: raw[k]
            for k in ("stage", "gate_outcome", "reason_codes", "total_pairs", *COUNT_FIELDS)
        },
    }, candidate


def verify_copy(workspace: Path, tree: Path | dict[Path, bytes]) -> list[str]:
    """P4 omits __pycache__. Check every extra against its retained source without executing it."""
    original = h.files(workspace)
    saved = h.files(tree) if isinstance(tree, Path) else tree
    require(
        saved and all(original.get(k) == v for k, v in saved.items()), "candidate source changed"
    )
    caches = {
        Path(cache_from_source(str(k), optimization="")): k for k in saved if k.suffix == ".py"
    }
    extras = sorted(original.keys() - saved.keys())
    for path in extras:
        require(path in caches, "unexpected candidate file")
        key = caches[path]
        source = workspace / key
        stat = source.stat()
        header = struct.pack("<4sIII", MAGIC_NUMBER, 0, int(stat.st_mtime), stat.st_size)
        # Match CPython timestamp caches byte-for-byte. Never unmarshal supplied bytecode.
        code = compile(saved[key], str(source), "exec", dont_inherit=True, optimize=0)
        require(original[path] == header + marshal.dumps(code), "candidate bytecode differs")
    return list(map(str, extras))


def retained(campaign, branch, workspace):
    """Find the actual executed workspace or its P4 copy. Never fall back to a sibling."""
    base = campaign / "public_research/retained_sources"
    trees = []
    for src in sorted(base.glob("*/source.json")):
        info = h.read(bounded_path(src, (base,)))
        if info["original_path"] != str(workspace):
            continue
        require(info["branch"] == branch and info["kind"] == "accepted_head", "wrong retained head")
        tree = bounded_path(src.parent / "tree", (base,))
        projection = h.files(bounded_path(src.parent / "projection", (base,)))
        names = info["public_paths"]
        require(
            names
            and len(set(names)) == len(names)
            and projection == {Path(name): file_bytes(tree, name) for name in names},
            "different retained projection",
        )
        trees.append((tree, projection))
    require(len(trees) <= 1, "ambiguous retained head")
    if trees:
        tree, projection = trees[0]
        caches = verify_copy(workspace, tree) if workspace.is_dir() else None
        return tree, projection, caches
    if workspace.is_dir():
        # No P4 projection. Do not assume the measured file list covers this whole tree.
        return workspace, None, None
    return None, None, None


def screening_changes(campaign, step):
    # This single-stage study can have at most one screening entry. History
    # deliberately omits some steps, so never use its line number as the round.
    history = campaign / "research_history.jsonl"
    if not history.is_file():
        return {}
    found = [
        r
        for line in history.read_text().splitlines()
        if (r := json.loads(line)).get("protocol") is not None
    ]
    if not found:
        return {}
    require(len(found) == 1, "ambiguous screening history")
    row = found[0]
    require(
        all(
            redact_public_refs(row["hypothesis"][k], base_dir=campaign) == v
            for k, v in step["hypothesis"].items()
        )
        and row["decision"]["value"] == step["decision"],
        "different screening history",
    )
    changes = row["patch"]["changes"]
    sources = {Path(c["file_path"]): c["source"].encode() for c in changes}
    require(len(sources) == len(changes) and sources, "screening patch inventory")
    return sources


def compare(campaign, received, revision, tree, projection, changed, sources):
    """Compare each same-C draft's executed bytes, including all projected configuration."""
    public = campaign / "public_research"
    rows = []
    for item in received:
        if not (
            item.get("ok")
            and item["action"] == "observe"
            and item.get("mode") == "subject_run"
            and item["source_condition"]["role"] == "draft"
        ):
            continue
        ref = item["ref"]
        actual = json.loads(file_bytes(public, ref))
        require(
            actual == {k: v for k, v in item.items() if k not in {"action", "ok"}},
            "draft feedback mismatch",
        )
        folder = public / Path(ref).parent
        cond = actual["source_condition"]
        row = {
            "observation": folder.name,
            "source": cond["source_ref"],
            "revision": cond["draft_revision"],
            "exported_revision": cond["draft_revision"] == revision
            if revision is not None
            else None,
            "execution": actual["execution"],
            "data": actual["data"],
            "matches_screened_projection": None,
        }
        rows.append(row)
        if actual["execution"] != "completed":
            continue
        names = h.read(folder / "source_files.json")
        executed = h.files(bounded_path(folder / "subject", (folder,)))
        require(
            names and len(executed) == len(names) and set(executed) == {Path(n) for n in names},
            "draft inventory mismatch",
        )
        row["executed_files"] = len(names)
        row["matches_screening_patch_files"] = (
            all(executed.get(k) == v for k, v in sources.items()) if sources else None
        )
        if tree is None:
            continue
        row["changed_paths_outside_execution"] = sorted(set(changed) - set(names))
        if projection is None:
            row["listed_files_match"] = all(
                file_bytes(tree, name) == executed[Path(name)] for name in names
            )
            continue
        row["different_paths"] = sorted(
            str(k) for k in set(executed) | set(projection) if projection.get(k) != executed.get(k)
        )
        row["matches_screened_projection"] = not row["different_paths"]
    return rows


def response(trace):
    raw = trace.get("response")
    return raw if trace.get("ok") is True and isinstance(raw, dict) else {}


def decisions(turns, exported):
    """A ready request is not a submission until the native attempt actually returns C."""
    events = []
    revision = None
    for i, (tag, t) in enumerate(turns):
        ctx = t["structured_context"]["code_research"]
        result = response(t)
        choice = result.get("outcome") if t["request_kind"] == FINAL else result.get("action")
        if choice != "ready" and t["request_kind"] != FINAL:
            continue
        row = {"call": tag, "choice": choice, "revision": ctx["draft_revision"], "export": False}
        events.append(row)
        if i + 1 < len(turns):
            nxt = turns[i + 1][1]["structured_context"]["code_research"]["tool_results"]
            for item in nxt[len(ctx["tool_results"]) :]:
                if item["action"] == "ready":
                    row["feedback"] = item
            continue
        if exported:
            require(
                choice in {"ready", "finalize_patch"}
                and ctx.get("latest_draft_patch")
                and ctx["draft_revision"] > 0,
                "missing delivery action or draft",
            )
            if choice == "finalize_patch":
                require(
                    ctx.get("frozen_ready_patch") == ctx["latest_draft_patch"],
                    "different final draft",
                )
            revision = ctx["draft_revision"]
            row["export"] = True
    require(not exported or revision is not None, "missing C export")
    return events, revision


def attempt(campaign, telemetry, step, turns):
    counts = {key: telemetry[key] for key in COUNTS}
    exported, delivered, materialized = counts.values()
    require(0 <= materialized <= delivered <= exported <= 1, "candidate counters")
    hs = [(tag, t) for tag, t in turns if t["request_kind"] == H]
    cs = [(tag, t) for tag, t in turns if t["request_kind"] in (C, FINAL)]
    require(turns == hs + cs and (not cs or exported), "attempt role order")
    code = step["execution_outcome"]
    out = {
        "round": telemetry["round_num"],
        "accounting": telemetry["accounting_state"],
        "calls": len(turns),
        "c_calls": len(cs),
        **counts,
        "h_export_call": hs[-1][0] if hs and exported else None,
        "first_c_call": cs[0][0] if cs else None,
        "approved_h_in_c_request": bool(cs),
        "approved_h_in_successful_c_request": any(t["ok"] for _, t in cs),
        "h_contract_passed": None,
        "step_contract_passed": step["contract_passed"],
        "verification_passed": step["verification_passed"],
        "canary_passed": (step.get("canary_result") or {}).get("passed"),
        "failure_stage": step["failure_stage"],
        "outcome": code["outcome"],
        "reason": code["reason_code"],
        "decision": step["decision"],
        "decision_reasons": step["decision_reason_codes"],
        "changed_files": step["changed_files"],
        "stage": None,
    }
    if exported:
        if step["failure_stage"] == "hypothesis_contract":
            out["h_contract_passed"] = False
        elif cs or delivered or step["contract_passed"] is True:
            out["h_contract_passed"] = True
        proposal = response(hs[-1][1])
        require(proposal.get("action") == "finalize_hypothesis", "missing H export")
        raw = proposal["hypothesis"]
        core = {key: raw.get(key) for key in ("action", "target_file", "change_locus")}
        expected = redact_public_refs(dict(core, text=raw["hypothesis_text"]), base_dir=campaign)
        require(step["hypothesis"] == expected, "H and step differ")
        if cs:
            approved = cs[0][1]["structured_context"]["approved_hypothesis"]
            require(
                all(approved.get(k) == v for k, v in raw.items() if v not in (None, ""))
                and all(t["structured_context"]["approved_hypothesis"] == approved for _, t in cs),
                "different approved hypothesis",
            )
            require(step["failure_stage"] != "hypothesis_contract", "C after H reject")
    out["c_decisions"], revision = decisions(cs, delivered)
    out["exported_revision"] = revision
    feedback = cs[-1][1]["structured_context"]["public_observation"]["tool_results"] if cs else []
    tree = projection = None
    sources = {}
    if step.get("protocol_result"):
        require(
            materialized and step["contract_passed"] and step["verification_passed"], "formal entry"
        )
        out["stage"], workspace = screening(campaign, step)
        tree, projection, caches = retained(campaign, step["branch_id"], workspace)
        out["verified_workspace_bytecode"] = caches
        sources = screening_changes(campaign, step)
        out["history_patch_files"] = sorted(map(str, sources))
        out["history_patch_matches_screened_files"] = (
            all(file_bytes(tree, str(k)) == v for k, v in sources.items())
            if tree and sources
            else None
        )
        out["candidate_workspace"] = str(workspace.relative_to(campaign))
        out["workspace_still_present"] = workspace.is_dir()
        out["screened_tree"] = str(tree.relative_to(campaign)) if tree else None
        out["projection_available"] = projection is not None
    out["drafts"] = compare(
        campaign, feedback, revision, tree, projection, step["changed_files"], sources
    )
    return out


def audit(campaign, summary, paths):
    runtime = summary["proposal_runtime"]
    require(runtime["provider_calls"]["budget_admitted"] == len(paths), "trace gap")
    steps = summary["steps"]
    attempts = runtime["attempts"]
    require(len(attempts) == len(steps), "step/attempt count")
    rows, offset = [], 0
    for tel, step in zip(attempts, steps, strict=True):
        require(tel["round_num"] == step["round"], "attempt and step differ")
        cost = tel["provider_calls"]
        end = offset + cost["budget_admitted"]
        turns = [(f"T{i + 1:03}", h.read(paths[i])) for i in range(offset, end)]
        require(
            Counter(t["request_kind"] for _, t in turns) == Counter(cost["by_request_kind"]),
            "attempt dispatch types",
        )
        rows.append(attempt(campaign, tel, step, turns))
        offset = end
    require(offset == len(paths), "unallocated dispatches")
    run = summary["run_result"]
    stages = [r["stage"] for r in rows if r["stage"] and r["outcome"] == "evaluated"]
    require(
        run["formal_stage_limit"] == 1
        and run["evaluated_rounds"] == len(stages) <= 1
        and run["formal_screened_candidates"] == len(stages)
        and Counter(run["protocol_stage_counts"]) == Counter(screening=len(stages)),
        "stage counters",
    )
    used = {r["stage"]["metrics"] for r in rows if r["stage"]}
    extra = sorted(
        str(p.relative_to(campaign))
        for p in (campaign / "metrics").glob("*.json")
        if str(p.relative_to(campaign)) not in used
    )
    return {
        "attempts": rows,
        "unlinked_metrics": extra,
        "formal_count": len(stages),
        "stop_reason": run["stop_reason"],
        "champion_version": summary["champion_version"],
        "totals": {key: sum(r[key] for r in rows) for key in COUNTS},
    }


def batch():
    terminal = h.read(h.EXEC / "batch-terminal.json")
    require(not (h.EXEC / "active-slot.json").exists(), "still running")
    allocations = h.read(h.ROOT / "run-plan.json")["sequential_runs"]
    dispositions = h.read(h.EXEC / "results.json")["dispositions"]
    require(
        len(allocations) == len(dispositions) == 4
        and terminal["started"] == sum(d["disposition"] != "not_run" for d in dispositions),
        "allocation coverage",
    )
    result = {}
    for row, d in zip(allocations, dispositions, strict=True):
        ref = row["run_ref"]
        require(d["run_ref"] == ref, "different disposition order")
        item = {"disposition": d["disposition"], "terminal_reason": d["terminal_reason"]}
        result[ref] = item
        if d["disposition"] == "not_run":
            continue
        try:
            campaign = bounded_path(row["campaign_dir"], (h.ROOT / "runs",))
            require(campaign.name == ref, "campaign path")
            status = h.read(campaign / "status.json")
            summary = h.read(campaign / "campaign_summary.json")
            require(
                all(
                    status[k] == summary[k]
                    for k in ("run_result", "proposal_runtime", "campaign_id", "champion_version")
                ),
                "conflicting native records",
            )
            paths = [
                bounded_path(p, (campaign,))
                for p in sorted((campaign / "llm_traces").glob("*.json"))
            ]
            require([str(p) for p in paths] == d["trace_refs"], "trace coverage")
            item.update(audit(campaign, summary, paths))
            require(
                item["formal_count"] == d["costs"]["formal_evaluated_rounds"],
                "operator stage count",
            )
        except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
            item["unresolved"] = f"{type(exc).__name__}: {exc}"
    return result


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] not in (["report"], ["check"]):
        raise SystemExit("use report or check after full batch termination")
    report = batch()
    path = h.PRIVATE / "formal-audit.json"
    if sys.argv[1:] == ["report"]:
        h.save(path, report)
    elif path.exists():
        require(h.read(path) == report, "recalculation differs")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(item.get("unresolved") for item in report.values()):
        raise SystemExit("one or more slots unresolved")
