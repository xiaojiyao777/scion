"""No stored runs or subprocesses required. Only synthetic records in tmp_path."""

import json
import shutil
from collections import Counter
from pathlib import Path

import custody as audit
import pytest
import yaml

SCION = Path(__file__).resolve().parents[3] / "scion"
EXAMPLE = SCION / "tests/fixtures/warehouse_direct_outer_smoke/protocol.yaml"


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


def change(file, **fields):
    save(file, {**audit.read(file), **fields})


def support(tree, problem="cvrp"):
    definition = yaml.safe_load((SCION / "problems" / problem / "problem-v1.yaml").read_bytes())
    definition["root_dir"] = str(tree)
    for field in ("unit_test_path", "regression_test_path", "canary_case_path"):
        save(tree / definition[field], {})
    for name in definition["development_regression_test_support_paths"]:
        save(tree / name, {})
    save(tree.parent / "problem-v1.yaml", definition)


@pytest.fixture
def campaign(tmp_path):
    tree = tmp_path / "algorithm"
    support(tree)
    save(tmp_path / "development.json", {})
    change(tree.parent / "problem-v1.yaml", canary_case_path="data/tiny_development.json")
    protocol = yaml.safe_load(EXAMPLE.read_bytes())
    protocol["screening"].update(expand_n_seeds=2, expand_to_create=2, expand_to_modify=2)
    save(tmp_path / "protocol.yaml", protocol)
    save(tmp_path / "seeds.yaml", {"screening": [1, 2], "canary": [5], "validation": [3], "frozen": [4]})
    cases = {
        "screening": ["data/s0.json", "data/s1.json"],
        "canary": ["data/c.json"],
        "validation": ["data/v.json"],
        "frozen": ["data/f.json"],
    }
    save(tmp_path / "split.yaml", cases)
    for group in cases.values():
        for case in group:
            save(tree / case, {})
    out = tmp_path / "campaign"
    candidate = out / "candidate_workspaces/candidate-fake"
    champion = out / "champions/champion_v1"
    ws = {"champion": champion, "candidate": candidate}
    save(tree / "solver.py", {})
    save(tree / "policies/extra.py", {})
    for root in ws.values():
        shutil.copytree(tree, root)
    (candidate / "policies/extra.py").write_text("pass")
    screen = "data/s1.json"
    detail = {
        side: {
            "safe": True,
            "source": "workspace",
            "status": "resolved_workspace",
            "matched_root": str(root),
            "original": screen,
            "resolved": str(root / screen),
        }
        for side, root in ws.items()
    }
    common = {
        "case_ids": [screen],
        "seed_set": [1],
        "stage": "screening",
        "attempted_pairs": 1,
        "valid_pairs": 1,
        "failed_pairs": 0,
        "gate_outcome": "fail",
        "reason_codes": [],
    }
    summary = {
        "n_experiments": 1,
        "run_result": {
            "evaluated_rounds": 1,
            "scheduled_calls": 1,
            "protocol_stage_counts": {"screening": 1, "validation": 0, "frozen": 0},
            "status": "completed",
            "requested_rounds": 1,
        },
        "n_steps": 1,
    }
    save(
        out / "metrics/test.json",
        {
            **common,
            "complete": True,
            "failures": [],
            "total_pairs": 1,
            "selected_surface": "solver_design",
            "solver_workdirs": {s: str(r) for s, r in ws.items()},
            "case_path_resolution": {"strict": True, "cases": {screen: detail}},
            "pairs": [
                {
                    "case": screen,
                    "seed": 1,
                    "time_limit_sec": 1,
                    "candidate_elapsed_ms": 200,
                    "champion_elapsed_ms": 200,
                }
            ],
        },
    )
    save(
        out / "status.json",
        {**summary, "branches": [{"id": "b", "source_tree": str(candidate.relative_to(out))}]},
    )
    save(
        out / "campaign_summary.json",
        {
            **summary,
            "champion_source_tree": "champions/champion_v1",
            "steps": [
                {
                    "branch_id": "b",
                    "changed_files": ["policies/extra.py"],
                    "execution_outcome": {"outcome": "evaluated"},
                    "hypothesis": {"action": "modify", "change_locus": "solver_design"},
                    "verification_passed": True,
                    "contract_passed": True,
                    "canary_result": {"passed": True},
                    "base_champion_version": 1,
                    "protocol_result": {**common, "raw_metrics_ref": "metrics/test.json"},
                }
            ],
        },
    )
    save(
        out / "research_history.jsonl",
        {
            "problem_id": "cvrp",
            "outcome": {"outcome": "evaluated"},
            "patch": {"changes": [{"file_path": "policies/extra.py", "source": "pass"}]},
        },
    )
    for i, kind in enumerate(("hypothesis", "code")):
        save(
            out / f"llm_traces/{i}.json",
            {"request_kind": kind, "structured_context": {}, "user_prompt": "ok"},
        )
    for n, work in enumerate((candidate, candidate, candidate, champion, champion, candidate), 1):
        folder = out / f"formal_execution/execution-{n:06}"
        instance = (
            tree / "data/tiny_development.json" if n <= 2 else work / ("data/c.json" if n <= 4 else screen)
        )
        save(
            folder / "request.json",
            {
                "workspace": str(work),
                "instance": str(instance),
                "time_limit_sec": 1,
                "registry": "" if n <= 2 else str(work / "registry.yaml"),
                "selected_surface": "solver_design",
                "seed": (77, 77, 5, 5, 1, 1)[n - 1],
            },
        )
        save(
            folder / "result.json",
            {
                "started": True,
                "dispatched": True,
                "reason_code": "COMPLETED",
                "status": "completed",
                "returncode": 0,
                "cpu_seconds": 0.1,
                "wall_seconds": 0.19,
                "total_wall_seconds": 0.21,
                "captured_bytes": 22,
                "peak_memory_bytes": 12,
                "error_category": None,
                "limits": {
                    "wall_seconds": 15.95,
                    "cpu_seconds": 26,
                    "memory_bytes": 4096 * 2**20,
                    "output_bytes": 16 * 2**20,
                    "scratch_bytes": 32 * 2**20,
                },
            },
        )
        save(folder / "files.json", ["solver.py", "policies/extra.py"])
        save(folder / "case.json", {})
    return audit.Plan(tmp_path, tree, out, tmp_path, "cvrp", "cli", 1)


def test_evidence_is_read_only_and_never_grants_access(campaign):
    def contents():
        return {p: p.read_bytes() for p in audit.files(campaign.root)}

    before = contents()
    row = audit.slot(campaign)
    assert not row["issues"] and row["counts"]["originals"] == 6
    assert {"same_owner", "writable_records", "per_suite_mounts_unrecorded"} <= set(row["gaps"])
    result = audit.report([row])
    assert result["custody"] == "unverified" and result["admission"] is False
    assert str(campaign.root) not in json.dumps(result)
    assert contents() == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("started", False),
        ("started", 1),
        ("dispatched", None),
        ("status", "interrupted"),
        ("status", "solver_failure"),
        ("status", "blocked_infra"),
        ("reason_code", "WALL_LIMIT"),
        ("returncode", 124),
        ("cpu_seconds", -1),
        ("cpu_seconds", float("inf")),
        ("total_wall_seconds", 0.1),
        ("peak_memory_bytes", 8192 * 2**20),
        ("captured_bytes", 17 * 2**20),
        ("limits", {}),
    ],
)
def test_failed_or_missing_resources(campaign, field, value):
    change(campaign.output / "formal_execution/execution-000002/result.json", **{field: value})
    row = audit.slot(campaign)
    assert row["failed_ordinals"] == [2]
    assert row["counts"]["screening_checked"] == 2


@pytest.mark.parametrize(
    "fault",
    [
        "remove",
        "extra",
        "swap",
        "alias",
        "link",
        "content",
        "source",
        "registry",
        "unsafe",
        "time",
        "files",
        "malformed",
        "seed",
        "surface",
    ],
)
def test_actual_use_not_inferred_from_other_side(campaign, fault):
    records = campaign.output / "formal_execution"
    target = records / "execution-000005"
    case = target / "case.json"
    request = target / "request.json"
    if fault == "remove":
        shutil.rmtree(records / "execution-000001")
    elif fault == "extra":
        shutil.copytree(target, records / "execution-000007")
    elif fault == "swap":
        shutil.copyfile(records / "execution-000006/request.json", request)
    elif fault in ("alias", "link"):
        case.unlink()
        (case.symlink_to if fault == "alias" else case.hardlink_to)(campaign.root / "development.json")
    elif fault == "content":
        save(case, {"last": 1})
    elif fault == "source":
        save(Path(audit.read(request)["instance"]), {"last": 1})
    elif fault == "files":
        save(target / "files.json", ["solver.py"])
    elif fault == "malformed":
        request.write_text('{"seed":0,"seed":1}')
    else:
        changes = {
            "unsafe": {"instance": "../secret"},
            "time": {"time_limit_sec": 99},
            "registry": {"registry": ""},
            "seed": {"seed": True},
            "surface": {"selected_surface": None},
        }
        change(request, **changes[fault])
    row = audit.slot(campaign)
    assert row["issues"] and "secret" not in json.dumps(row)


@pytest.mark.parametrize(
    "file",
    [
        "algorithm/data/f.json",
        "algorithm/data/tiny_development.json",
        "algorithm/tests/test_solver.py",
        "campaign/llm_traces/0.json",
        "campaign/status.json",
        "campaign/metrics/test.json",
        "campaign/research_history.jsonl",
        "seeds.yaml",
        "protocol.yaml",
    ],
)
def test_omitted_dependencies(campaign, file):
    (campaign.root / file).unlink()
    assert audit.slot(campaign)["issues"]


def test_missing_directory_is_in_the_denominator(tmp_path):
    report = audit.rehearsal(tmp_path)
    assert len(report["slots"]) == 6 and all(r["issues"] for r in report["slots"])


def test_missing_metric_pair(campaign):
    change(campaign.output / "metrics/test.json", pairs=[])
    assert "terminal_or_metrics" in audit.slot(campaign)["issues"]


def test_inconsistent_status(campaign):
    change(campaign.output / "status.json", n_experiments=0)
    assert "terminal_or_metrics" in audit.slot(campaign)["issues"]


def test_private_marker_in_projection(campaign):
    change(campaign.output / "llm_traces/0.json", user_prompt="formal_execution/private")
    assert "materials_or_projection" in audit.slot(campaign)["issues"]


def test_continuity_copy_not_only_size(campaign):
    p = campaign.output / "public_research"
    f = save(p / "materials/1.note", "a")
    ref = "files/set-000001/000000.bin"
    target = save(p / "continuity" / ref, "a")
    index = {
        "ref": ref,
        "availability": "available",
        "missing_dependencies": [],
        "reference_origins": [{"scope": "session-000001", "ref": "materials/1.note"}],
        "bytes": f.stat().st_size,
    }
    save(p / "continuity/index.json", {"entries": [index]})
    audit.continuity(campaign, p, Counter())
    save(target, "b")
    with pytest.raises(ValueError):
        audit.continuity(campaign, p, Counter())


def test_full_allocation_and_unrun_suffix(tmp_path):
    """The independent roster includes all planned inputs even without a launch."""
    plan = {"sequential_runs": [], "rules": {"p7_nominations": 0, "independent_confirmations": 0}}
    for group, block in enumerate(("cv1", "wh1", "cv2", "wh2")):
        problem = "cvrp" if block.startswith("cv") else "warehouse_delivery"
        config = tmp_path / "inputs" / ("cvrp" if problem == "cvrp" else "warehouse")
        data = config / "formal-data"
        split = {"safe_data_roots": [str(data)]}
        seeds = {}
        stages = ("screening", "validation", "frozen", "canary")
        lengths = (
            [(6, 8), (6, 4), (12, 4), (1, 1)] if problem == "cvrp" else [(17, 2), (10, 3), (17, 3), (3, 1)]
        )
        for stage, (n, count) in zip(stages, lengths, strict=True):
            split[stage] = [str(save(data / f"{stage}_{i}.json", {})) for i in range(n)]
            seeds[stage] = list(range(count))
        save(config / "split.yaml", split)
        save(config / "seeds.yaml", seeds)
        shutil.copyfile(EXAMPLE, config / "open-protocol.yaml")
        successors = ("with", "empty") if group in (0, 3) else ("empty", "with")
        for role in ("prior", *successors):
            n = len(plan["sequential_runs"]) + 1
            ref = f"slot-{n:02}"
            phase = "prior" if role == "prior" else "current"
            tree = tmp_path / f"fixtures/{block}/{phase}/tree"
            support(tree, problem)
            spec = tree.parent / "problem-v1.yaml"
            adapter = audit.read(spec)["adapter"]
            cls = "OrderAdapter" if role == "prior" else "OrderSetAdapter"
            adapter["import_path"] = f"scion.problems.{problem}.research_orders:{cls}"
            change(spec, adapter=adapter)
            public = SCION / "problems/cvrp/data/tiny_development.json"
            if problem != "cvrp":
                public = SCION.parents[1] / "surrogate/data/instance_development.json"
                for case in ("small_1", "small_2", "small_3", "medium_1", "medium_2"):
                    save(tree / f"data/instance_{case}.json", {})
            for i in range(1, 2 if role == "prior" else 5):
                save(tree / f"data/research/{i:02}.json", audit.read(public))
            question = save(
                tmp_path / f"questions/{ref}.json", {"current_question": "q", "observations": []}
            )
            campaign = str(tmp_path / "runs" / ref)
            library = (
                str(tmp_path / f"runs/slot-{3 * group + 1:02}/public_research/continuity")
                if role == "with"
                else None
            )
            args = [
                "--problem",
                str(spec),
                "--source-tree",
                str(tree),
                "--campaign-dir",
                campaign,
                "--split",
                str(config / "split.yaml"),
                "--seeds",
                str(config / "seeds.yaml"),
                "--protocol",
                str(config / "open-protocol.yaml"),
                "--research-input",
                str(question),
                "--formal-stage-limit",
                "1",
                "--time-limit-sec",
                "5",
            ]
            if library:
                args += ["--research-materials", library]
            plan["sequential_runs"].append(
                {
                    "sequence": n,
                    "run_ref": ref,
                    "pair": block,
                    "problem": config.name,
                    "role": role,
                    "condition": phase,
                    "imported": role == "with",
                    "initial_tree_ref": str(tree),
                    "campaign_dir": campaign,
                    "previous_library": library,
                    "question": "q",
                    "environment": {"SCION_PROBLEM_DATA_ROOT": str(data)},
                    "argv": args + ["--isolate-formal", "--stop-on-proxy-unavailable"],
                }
            )
    save(tmp_path / "run-plan.json", plan)
    logs = tmp_path / "operator/execution"
    no_run = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in plan["sequential_runs"]]
    save(logs / "results.json", {"dispositions": no_run})
    save(
        logs / "batch-terminal.json",
        {"started": 0, "dispositions": {"not_run": 12}, "status": "incomplete"},
    )
    checked = audit.audit_pilot(tmp_path)
    assert checked["issues"] == ["incomplete_batch"]
    assert all(r["gaps"] == ["not_run"] for r in checked["slots"])
    assert sum(r["counts"]["split_cases"] for r in checked["slots"]) == 432
    assert sum(r["counts"]["assigned_public_inputs"] for r in checked["slots"]) == 36
    assert sum(r["counts"]["planned_imports"] for r in checked["slots"]) == 4
    save(logs / "results.json", {"dispositions": no_run[1:]})
    assert audit.audit_pilot(tmp_path)["issues"] == ["batch_terminal"]
    plan["sequential_runs"][1]["previous_library"] = None
    plan["sequential_runs"][2]["argv"].remove("--isolate-formal")
    result = audit.audit_plan(tmp_path, plan)
    assert [i for i, s in enumerate(result["slots"], 1) if s["issues"]] == [2, 3]
    plan["sequential_runs"].pop()
    assert audit.audit_plan(tmp_path, plan)["issues"] == ["allocation"]


def test_changed_candidate_bytes(campaign):
    source = campaign.output / "candidate_workspaces/candidate-fake/policies/extra.py"
    source.write_text("exit")
    assert "terminal_or_metrics" in audit.slot(campaign)["issues"]


def test_group_readability_is_disclosed(campaign):
    # Only mock stat for our synthetic data. No chmod or account changes.
    from unittest.mock import patch

    original = Path.stat

    def reported(path, *args, **kwargs):
        value = original(path, *args, **kwargs)
        if path.name == "formal_execution":
            return type(value)((value.st_mode | 0o040, *value[1:]))
        return value

    with patch.object(Path, "stat", reported):
        assert "group_or_other_bits" in audit.slot(campaign)["gaps"]


def test_unassigned_and_duplicate_script_slots(tmp_path):
    with pytest.raises(ValueError):
        audit.audit_script(tmp_path, selected=(1, 1), formal=True)
    with pytest.raises(ValueError):
        audit.audit_script(tmp_path, selected=(1, 4), formal=False)


def test_fixed_side_parity_is_independent_of_record_order(campaign):
    config = yaml.safe_load((campaign.root / "protocol.yaml").read_bytes())
    config["screening"].update(expand_n_seeds=2, expand_to_modify=2)
    save(campaign.root / "protocol.yaml", config)
    inputs = audit.planned(campaign, Counter())
    _, roots, action, surface = audit.terminal(campaign, Counter(), set())
    campaign.route = "fixed"
    cases, seeds = inputs[3].screening, inputs[4].screening
    save(
        campaign.output / "terminal.json",
        {
            "canary": {
                "details": {
                    "case_ids": ["data/c.json"],
                    "seed_set": [5],
                    "total_pairs": 1,
                    "attempted_pairs": 1,
                    "passed": True,
                }
            }
        },
    )
    metric = audit.read(campaign.output / "metrics/test.json")
    metric.update(case_ids=cases, seed_set=seeds, total_pairs=4, attempted_pairs=4, valid_pairs=4, pairs=[])
    for i, case in enumerate(cases):
        metric["case_path_resolution"]["cases"][case] = {
            side: {
                "safe": True,
                "source": "workspace",
                "status": "resolved_workspace",
                "matched_root": str(workspace),
                "original": case,
                "resolved": str(workspace / case),
            }
            for side, workspace in roots.items()
        }
        for j, seed in enumerate(seeds):
            order = [["AB", "BA"], ["BA", "AB"]][i][j]
            metric["pairs"].append(
                {
                    "case": case,
                    "seed": seed,
                    "time_limit_sec": 1,
                    "candidate_elapsed_ms": 200,
                    "champion_elapsed_ms": 200,
                    "paired_execution": {
                        "scheduled_order": order,
                        "actual_order": order,
                        "block_ordinal": 0,
                        "case_ordinal": i,
                        "seed_ordinal": j,
                        "A": {"success": True, "elapsed_ms": 200},
                        "B": {"success": True, "elapsed_ms": 200},
                    },
                }
            )
    result = metric, roots, action, surface
    assert len(list(audit.expected(campaign, inputs, result, Counter()))) == 10
    metric["pairs"][1]["paired_execution"].update(scheduled_order="AB", actual_order="AB")
    with pytest.raises(ValueError):
        list(audit.expected(campaign, inputs, result, Counter()))


def test_code_analysis_uses_handoff_and_later_h_sees_closed_materials(tmp_path):
    plan = audit.Plan(tmp_path, tmp_path / "tree", tmp_path / "run", tmp_path, "cvrp", "p6", 5)
    p = plan.output / "public_research"
    current = save(plan.tree / "data/research/01.json", {})
    save(p / "materials/000001.input", {})
    note = save(p / "materials/000002.note", "H")
    script = save(p / "materials/000003.script", "pass")
    ref = "handoff-000001/000000.bin"
    save(p / ref, "H")
    save(p / "handoff-000001/index.json", [{"ref": ref, "origin_ref": "materials/000002.note", "bytes": 3}])
    observation = p / "observation-000001"
    save(observation / "public/data/research/01.json", audit.read(current))
    data = {ref: {"encoding": "base64", "data": "Ikgi"}}
    save(observation / "input/instance.json", data)
    save(observation / "input/request.json", {"instance": data})
    (observation / "input/analysis.py").write_bytes(script.read_bytes())
    save(
        observation / "public_request.json",
        {"mode": "analysis", "input_refs": [ref, ref], "script_ref": "materials/000003.script"},
    )
    public = {
        "mode": "analysis",
        "execution": "completed",
        "capture": "complete",
        "data": "not_checked",
        "reason_code": "COMPLETED",
        "output_refs": ["observation-000001/analysis.stdout"],
    }
    save(observation / "public.json", public)
    save(
        observation / "record.json",
        {**public, "usage": {"analysis": {"started": True}, "total_wall_seconds": 0.01}},
    )
    out = save(observation / "analysis.stdout", "H")
    entries = []
    for i, source in enumerate((note, script, out)):
        target = save(p / f"continuity/files/set-000001/{i:06}.bin", audit.read(source))
        entries.append(
            {
                "ref": str(target.relative_to(p / "continuity")),
                "bytes": target.stat().st_size,
                "reference_origins": [
                    {"scope": f"session-00000{1 if not i else 2}", "ref": str(source.relative_to(p))}
                ],
                "missing_dependencies": [],
                "availability": "available",
                "dependencies": [entries[0]["ref"]] if i == 2 else [],
            }
        )
    index = save(p / "continuity/index.json", {"entries": entries})
    save(
        p / "session-000003-index.json",
        {
            "usage": {"started_subjects": 0, "started_analyses": 1, "started_checkers": 0},
            "entries": [{"ref": "continuity/" + e["ref"], "bytes": e["bytes"]} for e in entries],
        },
    )
    counts, gaps = Counter(), set()
    audit.materials(plan, counts, gaps)
    assert not gaps and counts["analysis_inputs"] == counts["handoff_analysis_inputs"] == 2
    assert counts["continuity_copies"] == counts["indexed_refs"] == 3
    save(observation / "input/instance.json", {})
    with pytest.raises(ValueError):
        audit.materials(plan, Counter(), set())
    save(observation / "input/instance.json", data)
    entries[-1]["missing_dependencies"] = [ref]
    save(index, {"entries": entries})
    with pytest.raises(ValueError):
        audit.materials(plan, Counter(), set())


def test_v8_diagnostic_is_not_a_stage_or_an_execution_allowance(campaign):
    root = campaign.output
    save(root / "metrics/v8_failure_123.json", {"error": "local rejection"})
    checked = audit.slot(campaign)
    assert not checked["issues"] and checked["counts"]["v8_diagnostics"] == 1
    assert "v8_failure_recorded" in checked["gaps"]
    records = root / "formal_execution"
    shutil.copytree(records / "execution-000001", records / "execution-000007")
    assert "execution_inventory" in audit.slot(campaign)["issues"]
    (root / "metrics/test.json").unlink()
    assert not audit.stage_files(campaign, Counter())
    assert "terminal_or_metrics" in audit.slot(campaign)["issues"]


@pytest.mark.parametrize(
    "fault", ["symlink", "hardlink", "directory", "stage", "malformed", "suffix", "extra_stage"]
)
def test_v8_name_does_not_hide_invalid_record_or_second_stage(campaign, fault):
    root = campaign.output / "metrics"
    target = root / "v8_failure_123.json"
    if fault == "directory":
        target.mkdir()
    elif fault == "symlink":
        target.symlink_to(root / "test.json")
    elif fault == "hardlink":
        target.hardlink_to(root / "test.json")
    elif fault == "stage":
        save(target, {"error": "malformed stage", "stage": "screening"})
    elif fault == "malformed":
        target.write_text("{")
    elif fault == "suffix":
        save(root / "v8_failure_fake.json", {"error": "local rejection"})
    else:
        save(target, {"error": "rejection"})
        shutil.copyfile(root / "test.json", root / "second.json")
    assert "terminal_or_metrics" in audit.slot(campaign)["issues"]
