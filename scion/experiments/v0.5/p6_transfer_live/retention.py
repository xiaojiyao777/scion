"""Read the native evidence after reaping. Never run campaign code or select on merit."""

import math
from collections import Counter
from pathlib import Path

import custody
from custody import child, files, raw, read, require
from pilot_plan import save
from scion.proposal.context_snapshot import validate_public_research_projection
from tools.p6_loop_evidence import same, timeline


def _tree(root):
    return {str(f.relative_to(root)): raw(f) for f in files(root)}


def _capture(p, target, report):
    """Keep surviving native trees in place, plus independent copies for later replay."""
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    for folder in ("champions", "candidate_workspaces", "workspaces"):
        base = child(p.output, folder)
        if not base.exists():
            continue
        for source in sorted(base.iterdir()):
            rel = source.relative_to(p.output)
            dest = target / rel
            dest.mkdir(parents=True)
            data = _tree(source)
            for name, body in data.items():
                save(dest / name, body)
            require(_tree(dest) == data)
            report["copies"][str(rel)] = len(data)


def _sources(p, metrics, report):
    baseline = p.output / "champions/champion_v1"
    require(_tree(baseline) == _tree(p.tree))
    expected = {str(baseline): "initial_baseline"}
    for m in metrics:
        sources = m["solver_workdirs"]
        require(sources["champion"] == str(baseline))
        candidate = child(p.output / "candidate_workspaces", sources["candidate"])
        require(candidate.parent == p.output / "candidate_workspaces")
        expected[str(candidate)] = "accepted_head"
    retained = child(p.output, "public_research/retained_sources")
    for entry in sorted(retained.iterdir()):
        src = read(entry / "source.json")
        data = _tree(entry / "tree")
        projection = _tree(entry / "projection")
        require(projection == {name: data[name] for name in src["public_paths"]})
        original = child(p.output, src["original_path"])
        if original.exists():
            require(data == _tree(original))
        if str(original) in expected and src["kind"] == expected[str(original)]:
            require(
                original.is_dir()
                and str(original.relative_to(p.output)) in report["copies"]
            )
            del expected[str(original)]
        report["p4_trees"] += 1
    require(not expected)


def _imports(p):
    if p.imported is None:
        return []
    entries = read(p.imported / "index.json")["entries"]
    mapping = {
        e["ref"]: f"continuity/files/set-000001/{n:06}.bin"
        for n, e in enumerate(entries)
    }
    scope = "import-000001"
    for e in entries:
        old = e["ref"]
        e.update(
            ref=mapping[old],
            origin_scope=scope + "/" + e["origin_scope"],
            source_availability="projection_only",
        )
        if e["source_condition"]:
            e["source_condition"]["source_ref"] = (
                scope + "/" + e["source_condition"]["source_ref"]
            )
        for origin in e["reference_origins"]:
            origin["scope"] = scope + "/" + origin["scope"]
        e["reference_origins"].append({"scope": scope, "ref": old})
        e["dependencies"] = [mapping[ref] for ref in e["dependencies"]]
        if "supersedes_ref" in e:
            e["supersedes_ref"] = mapping[e["supersedes_ref"]]
    return entries


def _access(context, phase, current, imported):
    validate_public_research_projection(context, phase=phase)
    index = context["research_material_index"]
    require(same(index[: len(current)], current))
    history, handoff = [], []
    for e in index[len(current) :]:
        ref = e["ref"]
        if ref.startswith("continuity/"):
            require(phase == "hypothesis" and "origin_scope" in e)
            if e["origin_scope"].startswith("import-"):
                history.append(e)
        else:
            require("origin_scope" not in e and "reference_origins" not in e)
            if ref.startswith("handoff-"):
                require(phase == "code" and e["phase"] == "hypothesis")
                handoff.append(ref)
            else:
                require(e["phase"] == phase)
    if phase == "hypothesis":
        require(same(history, imported))
    else:
        require(handoff == context["research_handoff"])


def _visibility(p, row, config, report):
    log = timeline(p.output)
    imported = _imports(p)
    current = [
        {
            "ref": f"materials/{n:06}.input",
            "kind": "input",
            "bytes": len(raw(f)),
            "phase": "public",
            "source_condition": None,
        }
        for n, f in enumerate(sorted((p.tree / "data/research").iterdir()), 1)
    ]
    sessions = {}
    for t, path in zip(
        log.turns.values(),
        sorted((p.output / "llm_traces").glob("*.json")),
        strict=True,
    ):
        trace = read(path)
        c = trace["structured_context"]
        public = c["public_observation"]
        run = public["research_run"]
        require(t.question == row["question"] and same(t.limits, config["budget"]))
        require(
            public["materials_enabled"] is True
            and public["observation_enabled"] is True
        )
        require(
            run["run_intent"] == "investigation"
            and run["formal_stage_limit"] == 1
            and run["formal_stages_used"] == 0
            and run["formal_submission_allowed"] is True
        )
        require(run["provider_calls"]["cap"] == row["budget"]["physical_calls"])
        _access(c, t.phase, current, imported)
        schema = {
            k
            for rule in trace["tool_schema"].get("oneOf", [])
            for k in rule["properties"]
        }
        if not trace["request_kind"].endswith("_finalize"):
            require(
                ("pages" in schema)
                == (t.phase == "hypothesis" and config["read_research_set"])
            )
            require(("read_checker" in schema) == config["checker_readback"])
            require(("read_script" in schema) == config["script_readback"])
        if t.phase == "code" and not t.state["turn_index"]:
            previous = log.turns[t.number - 1]
            require(previous.phase == "hypothesis" and previous.ok)
            selected = [t.index[name] for name in c["research_handoff"]]
            require(
                [entry["origin_ref"] for entry in selected]
                == previous.response.get("handoff_refs", [])
            )
            for entry in selected:
                source = previous.index[entry["origin_ref"]]
                require(
                    source["phase"] == "hypothesis"
                    and source["kind"] != "source"
                    and "origin_scope" not in source
                )
                require("dependencies" not in entry and "supersedes_ref" not in entry)
            if selected:
                require(
                    same(
                        read(
                            child(log.public, selected[0]["ref"]).parent / "index.json"
                        ),
                        selected,
                    )
                )
        if t.session not in sessions:
            sessions[t.session] = read(
                log.public / f"session-{t.session:06}-index.json"
            )
        closed = sessions[t.session]
        require(
            closed["phase"] == t.phase
            and same(closed["entries"][: len(t.index)], list(t.index.values()))
        )
        report["visible_turns"][t.phase] += 1
    report["imported_refs"] = len(imported)
    report["complete_readbacks"] = len(log.delivered)


def _account(p, row, evidence, metrics):
    out = p.output
    r = p.disposition
    require(
        not evidence["issues"]
        and evidence["terminal_projection_matches"] is True
        and evidence["trace_budget_matches"] is True
    )
    require(
        r["run_ref"] == row["run_ref"]
        and evidence["original_status"] == str(out / "status.json")
        and r["terminal_ref"]
        == evidence["original_summary"]
        == str(out / "campaign_summary.json")
    )
    require(
        r["trace_refs"] == list(map(str, sorted((out / "llm_traces").glob("*.json"))))
    )
    require(
        same(
            [read(child(out / "metrics", name)) for name in evidence["metric_refs"]],
            metrics,
        )
    )
    require(
        evidence["verification_diagnostic_refs"]
        == list(map(str, sorted((out / "metrics").glob("v8_failure_*.json"))))
    )
    require(
        same(
            read(out / "research_input.json"),
            {"current_question": row["question"], "observations": []},
        )
    )
    require(
        same(
            read(out / "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
    )
    require(
        same(
            read(out / "code_research_limits.json"), read(p.root / "inputs/limits.json")
        )
    )
    require(
        same(
            read(out / "public_research/configuration.json"),
            read(p.root / "inputs/public.json"),
        )
    )


_RUNTIME = (
    "V5_solution_consistency",
    "V6_feasibility",
    "V7_objective",
    "V8_nondeterminism",
)


def _rejections(p):
    # V5..V7 share one call. V8 reuses that result and dispatches a second.
    for step in read(p.output / "campaign_summary.json")["steps"]:
        name = step.get("failure_detail")
        if step.get("failure_stage") != "verification" or name not in _RUNTIME:
            continue
        outcome = step["execution_outcome"]
        require(
            outcome["outcome"] == "research_rejected"
            and step["verification_passed"] is False
        )
        checks = outcome["provenance"]["verification_checks"]
        require(checks[-1]["name"] == name and checks[-1]["passed"] is False)
        require(
            [c["name"] for c in checks if c["name"] in _RUNTIME]
            == list(_RUNTIME[: _RUNTIME.index(name) + 1])
        )
        if name == _RUNTIME[-1]:
            ref = child(p.output / "metrics", checks[-1]["metadata"]["diagnostic_ref"])
            require(
                ref.name.startswith("v8_failure_")
                and ref.parent == p.output / "metrics"
            )
            require(
                raw(ref).decode() == checks[-1]["detail"]
                and read(ref)["selected_surface"] == step["hypothesis"]["change_locus"]
            )
        yield step, 2 if name == _RUNTIME[-1] else 1


def _rejected_call(p, folder, case, step, solver):
    # Native rejection removes the temporary candidate. Check the actual retained
    # manifest and case, never reconstruct a successful tree from a rejected patch.
    req = read(folder / "request.json")
    path = child(p.output / "candidate_workspaces", req["workspace"])
    require(
        path.parent == p.output / "candidate_workspaces"
        and path.name.startswith("candidate-")
    )
    require(
        same(
            req,
            {
                "workspace": str(path),
                "instance": str(case),
                "seed": custody.SHARED_CANARY_SEED,
                "time_limit_sec": p.seconds,
                "registry": str(path / "registry.yaml")
                if (p.tree / "registry.yaml").exists()
                else "",
                "selected_surface": step["hypothesis"]["change_locus"],
            },
        )
    )
    name = "case" + case.suffix.lower()
    require(
        {f.name for f in folder.iterdir()}
        == {name, "files.json", "request.json", "result.json"}
    )
    require(raw(folder / name) == raw(case))
    manifest = read(folder / "files.json")
    base = set(custody.work_files(p.tree, solver))
    require(
        len(manifest) == len(set(manifest))
        and base <= set(manifest) <= base | set(step["changed_files"])
    )
    result = read(folder / "result.json")
    if result["status"] == "solver_failure":
        require(result["started"] is True and result["dispatched"] is True)
        require(result["error_category"] in ("crash", "timeout", "oom"))
        limits = result["limits"]
        require(
            0 < limits["wall_seconds"] <= p.seconds + 15
            and limits["cpu_seconds"] == p.seconds + 25
        )
        require(
            limits["memory_bytes"] == 4096 * custody.MIB
            and limits["scratch_bytes"] == 32 * custody.MIB
            and limits["output_bytes"] == 16 * custody.MIB
        )
        require(0 < result["wall_seconds"] <= result["total_wall_seconds"])
        for field in ("cpu_seconds", "peak_memory_bytes", "captured_bytes"):
            require(
                type(result[field]) in (int, float)
                and math.isfinite(result[field])
                and result[field] >= 0
            )
    else:
        custody.metering(result, p.seconds, None)
    return path, manifest


def _isolation(p, report):
    audit = report["custody"] = custody.slot(p)
    require("group_or_other_bits" not in audit["gaps"])
    rejected = list(_rejections(p))
    if not rejected:
        require(not audit["issues"] and not audit["failed_ordinals"])
        return
    # The fixed I9e auditor expects exactly one successful candidate. Keep its
    # original discrepancies, then account for the full ordered prefix independently.
    require(set(audit["issues"]) <= {"execution_inventory", "execution_mismatch"})
    counts = Counter()
    inputs = custody.planned(p, counts)
    terminal = custody.terminal(p, counts, set())
    uses = list(custody.expected(p, inputs, terminal, counts)) if terminal else []
    root = child(p.output, "formal_execution")
    prefix = sum(n for _, n in rejected)
    require(
        {f.name for f in root.iterdir()}
        == {f"execution-{n:06}" for n in range(1, prefix + len(uses) + 1)}
    )
    case = child(p.tree, inputs[0].canary_case_path)
    number = 0
    seen = set()
    for step, n in rejected:
        calls = []
        for _ in range(n):
            number += 1
            calls.append(
                _rejected_call(
                    p, root / f"execution-{number:06}", case, step, inputs[1]
                )
            )
        path = calls[0][0]
        require(path not in seen and all(c == calls[0] for c in calls))
        seen.add(path)
    require(all(use.workspace not in seen for use in uses))
    for n, use in enumerate(uses, prefix + 1):
        custody.check_record(root / f"execution-{n:06}", use, inputs[1], counts)
    report["reconciled_execution"] = {
        "rejected_verification_calls": prefix,
        "screening_path_calls": len(uses),
        "rejected_tree_bytes_verified": False,
    }


def retain(
    root: Path, row: dict, record: dict, evidence: dict, metrics: list[dict]
) -> tuple[dict, str | None]:
    report = {
        "issues": [],
        "copies": {},
        "p4_trees": 0,
        "visible_turns": {"hypothesis": 0, "code": 0},
        "p7_admission": False,
    }
    stop = record.get("batch_stop")
    try:
        p = custody.allocation(root, row["sequence"], row)
        p.disposition = record
        target = child(root, "operator/source-retention/" + row["run_ref"])
        require(str(target) == row["operator_source_retention_root"])
    except custody.INVALID:
        report["issues"].append("allocation")
        return report, stop or "retention_failure"
    for label, check in (
        ("source_capture", lambda: _capture(p, target, report)),
        ("source_comparison", lambda: _sources(p, metrics, report)),
        ("native_account", lambda: _account(p, row, evidence, metrics)),
        (
            "visible_materials",
            lambda: _visibility(p, row, read(root / "inputs/public.json"), report),
        ),
        ("isolated_execution", lambda: _isolation(p, report)),
    ):
        try:
            check()
        except custody.INVALID:
            report["issues"].append(label)
    return report, stop or ("retention_failure" if report["issues"] else None)
