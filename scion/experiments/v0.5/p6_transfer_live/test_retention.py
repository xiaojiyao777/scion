"""Temporary evidence only. No provider, frozen directory or campaign invocation."""

from pathlib import Path
from types import SimpleNamespace

import pytest
import retention as r
from custody import Use, read
from pilot_plan import save


def fixture(root):
    p = SimpleNamespace(
        output=root / "runs/slot-01",
        tree=root / "input",
        root=root,
        seconds=5,
        imported=None,
    )
    save(p.tree / "solver.py", b"base")
    base = p.output / "champions/champion_v1"
    candidate = p.output / "candidate_workspaces/candidate-screen"
    for i, (src, kind, data) in enumerate(
        (
            (base, "initial_baseline", b"base"),
            (candidate, "accepted_head", b"candidate"),
        ),
        1,
    ):
        save(src / "solver.py", data)
        folder = p.output / f"public_research/retained_sources/retained-{i:06}"
        save(
            folder / "source.json",
            {"original_path": str(src), "kind": kind, "public_paths": ["solver.py"]},
        )
        save(folder / "tree/solver.py", data)
        save(folder / "projection/solver.py", data)
    save(p.output / "workspaces/surviving/solver.py", b"partial")
    return p, [
        {"solver_workdirs": {"champion": str(base), "candidate": str(candidate)}}
    ]


@pytest.mark.parametrize(
    "fault", ["none", "missing_p4", "wrong_candidate", "alias", "partial", "redirect"]
)
def test_retain_keeps_native_trees_and_typed_stop(tmp_path, monkeypatch, fault):
    p, metrics = fixture(tmp_path)
    target = tmp_path / "operator/source-retention/slot-01"
    row = {
        "run_ref": "slot-01",
        "sequence": 1,
        "operator_source_retention_root": str(target),
    }
    record = {"batch_stop": None}
    save(tmp_path / "inputs/public.json", {})
    original = Path(metrics[0]["solver_workdirs"]["candidate"]) / "solver.py"
    if fault == "missing_p4":
        (
            p.output / "public_research/retained_sources/retained-000002/tree/solver.py"
        ).unlink()
    if fault == "wrong_candidate":
        original.write_bytes(b"edited")
    if fault == "alias":
        (original.parent / "alias").symlink_to(original)
    if fault == "partial":
        record["batch_stop"] = "operator_interrupt"
    if fault == "redirect":
        row["operator_source_retention_root"] = str(tmp_path / "elsewhere")
    monkeypatch.setattr(r.custody, "allocation", lambda *_: p)
    monkeypatch.setattr(r, "_isolation", lambda *_: None)
    monkeypatch.setattr(r, "_visibility", lambda *_: None)
    if fault != "partial":
        monkeypatch.setattr(r, "_account", lambda *_: None)
    report, stop = r.retain(tmp_path, row, record, {}, metrics)
    assert original.is_file() and report["p7_admission"] is False
    if fault == "redirect":
        assert not target.exists() and not (tmp_path / "elsewhere").exists()
    elif fault != "alias":
        assert (target / "workspaces/surviving/solver.py").read_bytes() == b"partial"
        assert (
            target / original.relative_to(p.output)
        ).read_bytes() == original.read_bytes()
    if fault == "none":
        assert stop is None and report["p4_trees"] == 2
        assert r.retain(tmp_path, row, record, {}, metrics)[1] == "retention_failure"
    elif fault == "partial":
        assert stop == "operator_interrupt" and "native_account" in report["issues"]
    else:
        assert stop == "retention_failure"


def test_history_access_requires_complete_assigned_set_and_never_reaches_code(tmp_path):
    current = [
        {
            "ref": "materials/000001.input",
            "phase": "public",
            "kind": "input",
            "bytes": 4,
            "source_condition": None,
        }
    ]
    entry = {
        "ref": "files/a",
        "kind": "note",
        "phase": "hypothesis",
        "bytes": 3,
        "origin_scope": "session-000001",
        "reference_origins": [
            {"scope": "session-000001", "ref": "materials/000002.note"}
        ],
        "dependencies": [],
        "source_condition": None,
    }
    save(tmp_path / "index.json", {"entries": [entry]})
    imported = r._imports(SimpleNamespace(imported=tmp_path))
    ctx = {
        "public_observation": {
            "phase": "hypothesis",
            "schema_version": 1,
            "observation_enabled": True,
            "materials_enabled": True,
            "input_description": "",
            "args_description": "",
            "limits": {},
            "usage": {},
            "remaining_actions": 1,
            "tool_results": [],
        },
        "research_material_index": current + imported,
    }
    r._access(ctx, "hypothesis", current, imported)
    with pytest.raises(ValueError):
        r._access(ctx, "hypothesis", current, [])
    with pytest.raises(ValueError):
        r._access(
            dict(ctx, research_material_index=current), "hypothesis", current, imported
        )
    ctx["public_observation"]["phase"] = "code"
    ctx["research_handoff"] = []
    with pytest.raises(ValueError):
        r._access(ctx, "code", current, imported)
    ctx["research_material_index"] = current
    r._access(ctx, "code", current, imported)


def invocation(root, index, workspace, case):
    folder = root / f"execution-{index:06}"
    save(
        folder / "request.json",
        {
            "workspace": str(workspace),
            "registry": "",
            "instance": str(case),
            "selected_surface": "pool",
            "seed": 77,
            "time_limit_sec": 5,
        },
    )
    save(folder / "files.json", ["solver.py"])
    save(folder / "case.json", case.read_bytes())
    save(
        folder / "result.json",
        {
            "status": "completed",
            "reason_code": "COMPLETED",
            "started": True,
            "dispatched": True,
            "returncode": 0,
            "error_category": None,
            "wall_seconds": 1.0,
            "cpu_seconds": 1,
            "total_wall_seconds": 1.1,
            "peak_memory_bytes": 128,
            "captured_bytes": 16,
            "limits": {
                "wall_seconds": 19.0,
                "cpu_seconds": 30,
                "memory_bytes": 4096 * r.custody.MIB,
                "output_bytes": 16 * r.custody.MIB,
                "scratch_bytes": 32 * r.custody.MIB,
            },
        },
    )


@pytest.mark.parametrize("screen", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing",
        "wrong_case",
        "shifted",
        "extra",
        "missing_diagnostic",
        "bad_seed",
        "bad_metering",
    ],
)
def test_rejected_v8_before_terminal(tmp_path, monkeypatch, screen, fault):
    p, metrics = fixture(tmp_path)
    checks = [{"name": name, "passed": i < 3} for i, name in enumerate(r._RUNTIME)]
    diagnostic = p.output / "metrics/v8_failure_123.json"
    save(diagnostic, {"error": "different", "selected_surface": "pool"})
    checks[-1].update(
        detail=diagnostic.read_text(), metadata={"diagnostic_ref": str(diagnostic)}
    )
    step = {
        "failure_stage": "verification",
        "failure_detail": "V8_nondeterminism",
        "changed_files": ["solver.py"],
        "verification_passed": False,
        "hypothesis": {"change_locus": "pool"},
        "execution_outcome": {
            "outcome": "research_rejected",
            "provenance": {"verification_checks": checks},
        },
    }
    save(p.output / "campaign_summary.json", {"steps": [step]})
    case = p.tree / "canary.json"
    save(case, b"case")
    formal = p.output / "formal_execution"
    rejected = p.output / "candidate_workspaces/candidate-rejected"
    for n in (1, 2):
        invocation(formal, n, rejected, case)
    accepted = Path(metrics[0]["solver_workdirs"]["candidate"])
    if screen:
        invocation(formal, 3, accepted, case)
    if fault == "missing":
        (formal / "execution-000002/request.json").unlink()
    if fault == "wrong_case":
        (formal / "execution-000001/case.json").write_bytes(b"wrong")
    if fault == "shifted":
        (
            formal
            / ("execution-000003" if screen else "execution-000002")
            / "files.json"
        ).write_text("[]")
    if fault == "extra":
        invocation(formal, 4, rejected, case)
    if fault == "missing_diagnostic":
        diagnostic.unlink()
    if fault == "bad_seed":
        request = formal / "execution-000001/request.json"
        data = read(request)
        request.unlink()
        save(request, dict(data, seed=123))
    if fault == "bad_metering":
        (formal / "execution-000002/result.json").write_text("{}")
    spec = SimpleNamespace(canary_case_path="canary.json")
    solver = SimpleNamespace(workspace_paths=["solver.py"], optional_workspace_paths=[])
    monkeypatch.setattr(
        r.custody,
        "slot",
        lambda _: {
            "issues": ["execution_inventory", "execution_mismatch"],
            "failed_ordinals": [1],
            "gaps": ["same_owner", "writable_records"],
        },
    )
    monkeypatch.setattr(r.custody, "planned", lambda *_: (spec, solver))
    monkeypatch.setattr(r.custody, "terminal", lambda *_: screen)
    monkeypatch.setattr(
        r.custody,
        "expected",
        lambda *_: [
            Use("verification", "candidate", accepted, case, case, 77, 5, "pool")
        ],
    )
    report = {}
    if fault == "none":
        r._isolation(p, report)
        assert report["reconciled_execution"]["rejected_verification_calls"] == 2
        assert report["reconciled_execution"]["screening_path_calls"] == int(screen)
    else:
        with pytest.raises(r.custody.INVALID):
            r._isolation(p, report)


def test_ordinary_failure_is_not_loss_of_evidence(tmp_path, monkeypatch):
    p, _ = fixture(tmp_path)
    save(
        p.output / "campaign_summary.json",
        {"steps": [{"failure_stage": "proposal_code"}]},
    )
    report = {
        "gaps": [
            "no_screen",
            "public_observation_incomplete",
            "same_owner",
            "writable_records",
        ],
        "issues": [],
        "failed_ordinals": [],
    }
    monkeypatch.setattr(r.custody, "slot", lambda _: report)
    r._isolation(p, {})
    report["issues"].append("execution_inventory")
    with pytest.raises(ValueError):
        r._isolation(p, {})
