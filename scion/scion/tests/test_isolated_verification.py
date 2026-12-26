"""Isolated VerificationGate exercises on public development inputs only."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from scion.core.models import PatchProposal
from scion.observation.source import SourceCopier
from scion.problem.loader import load_problem_adapter
from scion.runtime.formal import FormalIsolationError
from scion.runtime.isolated_solver import IsolatedSolverRunner
from scion.tests.test_cvrp_direct_outer_smoke import _problem_v1 as cvrp
from scion.tests.test_warehouse_direct_outer_smoke import _problem_v1 as warehouse
from scion.verification import isolated_pytest
from scion.verification.candidate_canary import (
    CandidateCanaryExecution,
    run_candidate_canary,
)
from scion.verification.feasibility import check_feasibility
from scion.verification.gate import VerificationGate
from scion.verification.nondeterminism import check_nondeterminism
from scion.verification.objective import check_objective
from scion.verification.perf_guard import check_perf
from scion.verification.state_mutation import check_state_mutation
from scion.verification.tests import check_regression_tests, check_unit_tests


def _fixture(tmp_path, problem=cvrp):
    spec = problem()
    src, root, work = Path(spec.root_dir), tmp_path / "problem", tmp_path / "candidate"
    closure = load_problem_adapter(spec).formal_solver_spec()
    copier = SourceCopier(forbidden_files=(), max_files=8192, max_bytes=128 * 1024**2)
    for folder in (root, work):
        for path in closure.workspace_paths:
            copier.copy(src, path, folder)
        for path in closure.optional_workspace_paths:
            copier.copy(src, path, folder, optional=True)
    for path in (spec.unit_test_path, spec.regression_test_path):
        copier.copy(src, path, root)

    # Place a public development example under every filename the original
    # suite expects. Do not read any of the original Warehouse fixture files.
    public = "tiny_development.json" if problem is cvrp else "instance_development.json"
    (root / "data").mkdir()
    for path in closure.regression_test_support:
        (root / path).write_bytes((src / "data" / public).read_bytes())
    spec = spec.model_copy(
        update={
            "root_dir": str(root),
            "canary_case_path": closure.regression_test_support[0],
        }
    )
    adapter = load_problem_adapter(spec)
    runner = IsolatedSolverRunner(adapter, tmp_path / "records", data_roots=(root,))
    gate = VerificationGate(runner, adapter=adapter, runtime_time_limit_sec=2)
    if problem is cvrp:
        surface, path = "solver_design", "policies/baseline_modules/construction.py"
    else:
        surface, path = "vehicle_level", "operators/change_vehicle_type.py"
    patch = PatchProposal(path, "modify", (work / path).read_text())
    return SimpleNamespace(
        spec=spec,
        root=root,
        work=work,
        runner=runner,
        gate=gate,
        surface=surface,
        patch=patch,
        unit=root / spec.unit_test_path,
        regression=root / spec.regression_test_path,
    )


@pytest.mark.parametrize("problem", [cvrp, warehouse], ids=["cvrp", "warehouse"])
def test_original_suites_run_in_gate_with_public_examples(tmp_path, problem):
    f = _fixture(tmp_path, problem)
    f.gate.run_preflight()
    result = f.gate.run(str(f.work), str(f.root), f.patch, selected_surface=f.surface)
    assert result.passed, [(c.name, c.detail) for c in result.checks]
    suites = result.checks[3:5]
    assert [c.name for c in suites] == ["V3_unit_tests", "V4_regression_tests"]
    assert [c.metadata["collected"] for c in suites] == (
        [26, 2] if problem is cvrp else [19, 14]
    )
    for check in suites:
        m = check.metadata
        assert m["isolated"] and m["collected"] == m["passed"] > 0
        assert m["failed"] == m["skipped"] == m["collection_errors"] == 0
        assert m["wall_seconds"] > 0 and m["cpu_seconds"] > 0
        assert m["captured_bytes"] > 0 and m["peak_memory_bytes"] > 0


@pytest.mark.parametrize("problem", [cvrp, warehouse], ids=["cvrp", "warehouse"])
def test_suite_visibility_and_candidate_selection(tmp_path, monkeypatch, problem):
    f = _fixture(tmp_path, problem)
    module = f.patch.file_path.split("/")[0]
    (f.work / module / "trial.py").write_text("choice = 'current'")
    (f.root / module / "trial.py").write_text("choice = 'baseline'")
    (f.work / "tests").mkdir()
    (f.work / f.spec.unit_test_path).write_text("raise AssertionError('wrong suite')")
    (f.work / "data").mkdir()
    hidden = (
        f.root / "other-cell",
        f.work / "data" / "case",
        tmp_path / "other-result",
        tmp_path / "run-log",
    )
    for path in hidden:
        path.write_text("unrelated")
    monkeypatch.setenv("SCION_P7_TEST_MARKER", "parent")
    for is_regression, suite, check in (
        (False, f.unit, check_unit_tests),
        (True, f.regression, check_regression_tests),
    ):
        other = f.unit if is_regression else f.regression
        suite.write_text(f"""
import os
from pathlib import Path
import socket
import pytest
from {module} import trial

def test_isolation():
    assert trial.choice == 'current'
    assert Path(trial.__file__).is_relative_to('/subject')
    assert 'SCION_P7_TEST_MARKER' not in os.environ
    assert 'PYTHONPATH' not in os.environ
    assert 'SCION_OBSERVATION_RESULT_FD' not in os.environ
    assert not Path('/subject/data/case').exists()
    assert not Path('/subject/tests/{other.name}').exists()
    assert not Path('/scratch/previous').exists()
    Path('/scratch/previous').write_text('private scratch')
    with pytest.raises(OSError):
        Path(trial.__file__).write_text('modified')
    with pytest.raises(OSError):
        socket.socket()
    for index, target in enumerate({[str(p) for p in hidden]!r}):
        alias = Path('/scratch') / str(index)
        alias.symlink_to(target)
        for path in (Path(target),alias):
            with pytest.raises(OSError):
                path.read_bytes()
            with pytest.raises(OSError):
                path.write_bytes(b"changed")
    for path in {f.runner.spec.regression_test_support!r}:
        assert (Path('/subject') / path).is_file() == {is_regression}
""")
        result = check(f.spec, f.runner, str(f.work))
        assert result.passed and result.metadata["collected"] == 1
    assert all(p.read_text() == "unrelated" for p in hidden)


@pytest.mark.parametrize("suite", ["unit", "regression"])
def test_light_rejection_without_raw_diagnostics(tmp_path, suite):
    f = _fixture(tmp_path)
    if suite == "regression":
        f.unit.write_text("def test_ok(): pass")
    getattr(f, suite).write_text("""
def test_failure():
    import sys
    print('tainted-report')
    print('tainted-stderr',file=sys.stderr)
    assert False, 'tainted-assertion'
""")
    result = f.gate.run(str(f.work), str(f.root), f.patch, selected_surface=f.surface)
    assert not result.passed and result.checks[-1].severity == "light"
    assert result.checks[-1].name == (
        "V3_unit_tests" if suite == "unit" else "V4_regression_tests"
    )
    assert result.checks[-1].metadata["failed"] == 1
    assert "tainted" not in repr(result)
    assert not f.runner.records.exists()


@pytest.mark.parametrize(
    "source",
    [
        "# nothing collected",
        "import pytest\ndef test_skipped(): pytest.skip()",
        "import missing_module_for_verification",
        "import os\ndef test_premature_exit(): os._exit(0)",
    ],
)
def test_incomplete_suite_never_succeeds(tmp_path, source):
    f = _fixture(tmp_path)
    f.unit.write_text(source)
    with pytest.raises(FormalIsolationError):
        check_unit_tests(f.spec, f.runner, str(f.work))


@pytest.mark.parametrize("missing", ["declared", "support", "alias", "directory"])
def test_no_fallback_after_successful_preflight(tmp_path, missing):
    f = _fixture(tmp_path)
    f.gate.run_preflight()
    if missing == "declared":
        f.spec = f.spec.model_copy(update={"regression_test_path": "tests/missing.py"})
    elif missing == "support":
        (f.root / f.runner.spec.regression_test_support[0]).unlink()
    elif missing == "alias":
        f.regression.unlink()
        f.regression.symlink_to(f.unit)
    else:
        f.regression.unlink()
        f.regression.mkdir()
    with pytest.raises(FormalIsolationError):
        check_regression_tests(f.spec, f.runner, str(f.work))
    with pytest.raises(FormalIsolationError):
        isolated_pytest.preflight_isolated_pytest(f.spec, f.runner)


def test_unavailable_isolation_stops_preflight_and_execution(tmp_path, monkeypatch):
    f = _fixture(tmp_path)

    class Unavailable(isolated_pytest._FormalTestSandbox):
        def __init__(self, **kwargs):
            super().__init__(bwrap="/missing-bwrap", **kwargs)

    monkeypatch.setattr(isolated_pytest, "_FormalTestSandbox", Unavailable)
    with pytest.raises(
        FormalIsolationError, match="VERIFICATION_ISOLATION_UNAVAILABLE"
    ):
        f.gate.run_preflight()
    with pytest.raises(
        FormalIsolationError, match="VERIFICATION_ISOLATION_UNAVAILABLE"
    ):
        f.gate.run(str(f.work), str(f.root), f.patch, selected_surface=f.surface)
    assert not f.runner.records.exists()


@pytest.mark.parametrize(
    "check",
    [
        check_state_mutation,
        check_feasibility,
        check_objective,
        check_nondeterminism,
        check_perf,
        run_candidate_canary,
    ],
)
def test_solver_infrastructure_errors_propagate(tmp_path, monkeypatch, check):
    f = _fixture(tmp_path)

    def unavailable(**kwargs):
        raise FormalIsolationError("FORMAL_EXECUTION_CANCELLED")

    monkeypatch.setattr(f.runner, "run_solver", unavailable)
    monkeypatch.delenv("SCION_PERF_GUARD_CASE", raising=False)
    with pytest.raises(FormalIsolationError, match="FORMAL_EXECUTION_CANCELLED"):
        if check is run_candidate_canary:
            check(
                f.runner,
                candidate_workspace=str(f.work),
                case_path=str(f.root / f.spec.canary_case_path),
                registry_path="",
                selected_surface=None,
                runtime_time_limit_sec=1,
            )
        elif check is check_perf:
            check(f.spec, f.runner, str(f.work), str(f.root))
        else:
            check(f.spec, f.runner, str(f.work))


def test_interrupted_malformed_and_timed_out_suites(tmp_path, monkeypatch):
    f = _fixture(tmp_path)
    sandbox = isolated_pytest._FormalTestSandbox
    run = isolated_pytest.SandboxResult(
        "COMPLETED", 0, True, b"", b"", b"", 1, 1, 1024, isolated_pytest._LIMITS
    )

    def exercise(**overrides):
        monkeypatch.setattr(
            sandbox, "run", lambda _self, **kwargs: replace(run, **overrides)
        )
        return check_unit_tests(f.spec, f.runner, str(f.work))

    with pytest.raises(KeyboardInterrupt):
        exercise(reason_code="USER_INTERRUPTED", started=False)
    for reason in ("CPU_LIMIT", "WALL_LIMIT"):
        result = exercise(reason_code=reason, returncode=-9)
        assert not result.passed and result.severity == "light"
    with pytest.raises(FormalIsolationError):
        exercise(reason_code="OUTPUT_LIMIT")
    for data in (
        b"",
        b"{}",
        b"x" * 1025,
        b'{"collected":2,"passed":1,"failed":0,"skipped":0,"collection_errors":0}',
    ):
        with pytest.raises(FormalIsolationError):
            exercise(result=data)


def test_cancellation_and_cleanup_failure(tmp_path, monkeypatch):
    f = _fixture(tmp_path)
    f.unit.write_text("def test_ok(): pass")
    original = f.runner.unregister_child

    def cancelled(pid):
        original(pid)
        return True

    monkeypatch.setattr(f.runner, "unregister_child", cancelled)
    with pytest.raises(FormalIsolationError, match="FORMAL_EXECUTION_CANCELLED"):
        check_unit_tests(f.spec, f.runner, str(f.work))
    monkeypatch.setattr(f.runner, "unregister_child", original)

    class BrokenCleanup(isolated_pytest.TemporaryDirectory):
        def cleanup(self):
            super().cleanup()
            raise OSError("tainted-path")

    monkeypatch.setattr(isolated_pytest, "TemporaryDirectory", BrokenCleanup)
    with pytest.raises(FormalIsolationError, match="VERIFICATION_STAGING_OR_IO_FAILED"):
        check_unit_tests(f.spec, f.runner, str(f.work))


@pytest.mark.parametrize(
    "problem,entry",
    [(cvrp, "policies/baseline_algorithm.py"), (warehouse, "solver.py")],
    ids=["cvrp", "warehouse"],
)
def test_unchanged_regression_suite_rejects_broken_candidate(tmp_path, problem, entry):
    f = _fixture(tmp_path, problem)
    with (f.work / entry).open("a", encoding="utf-8") as stream:
        stream.write(
            "\n\ndef solve(*args, **kwargs): raise AssertionError('broken candidate')\n"
        )
    result = check_regression_tests(f.spec, f.runner, str(f.work))
    assert not result.passed and result.severity == "light"
    assert result.metadata["failed"] > 0
    assert "broken candidate" not in repr(result)


def test_real_remaining_tests_required_with_partial_skip(tmp_path):
    f = _fixture(tmp_path)
    f.unit.write_text(
        "import pytest\ndef test_ok(): pass\ndef test_skip(): pytest.skip()\n"
    )
    result = check_unit_tests(f.spec, f.runner, str(f.work))
    assert result.passed
    assert result.metadata["collected"] == 2
    assert result.metadata["passed"] == result.metadata["skipped"] == 1


@pytest.mark.parametrize("fault", ["unset", "missing", "linked", "invalid_json"])
def test_canary_configuration_never_rejects_branch(tmp_path, monkeypatch, fault):
    f = _fixture(tmp_path)
    f.unit.write_text("def test_unit(): pass")
    f.regression.write_text("def test_regression(): pass")
    fallback = tmp_path / "undeclared"
    fallback.mkdir()
    example = f.root / f.spec.canary_case_path
    (fallback / "probe.json").write_bytes(example.read_bytes())
    monkeypatch.chdir(fallback)
    monkeypatch.setenv("SCION_TEST_DATA_ROOT", str(fallback))
    if fault == "linked":
        (f.root / "probe.json").symlink_to(example)
    elif fault == "invalid_json":
        (f.root / "probe.json").write_text("invalid")
    path = "" if fault == "unset" else "probe.json"
    adapter = load_problem_adapter(f.spec.model_copy(update={"canary_case_path": path}))
    gate = VerificationGate(f.runner, adapter=adapter)
    if fault != "invalid_json":
        with pytest.raises(FormalIsolationError):
            gate.run_preflight()
    with pytest.raises(FormalIsolationError):
        gate.run(str(f.work), str(f.root), f.patch, selected_surface=f.surface)
    assert not f.runner.records.exists()


@pytest.mark.parametrize("remove_input", [False, True])
def test_shared_solver_failure_with_and_without_input_loss(
    tmp_path, monkeypatch, remove_input
):
    f = _fixture(tmp_path)
    f.unit.write_text("def test_unit(): pass")
    f.regression.write_text("def test_regression(): pass")

    def rejected(**kwargs):
        if remove_input:
            Path(kwargs["instance_path"]).unlink()
        return SimpleNamespace(success=False, stderr="candidate error")

    monkeypatch.setattr(f.runner, "run_solver", rejected)
    if remove_input:
        with pytest.raises(FormalIsolationError):
            f.gate.run(str(f.work), str(f.root), f.patch, selected_surface=f.surface)
    else:
        result = f.gate.run(
            str(f.work), str(f.root), f.patch, selected_surface=f.surface
        )
        assert not result.passed and result.failure_severity == "heavy"
        assert result.first_failure == "V5_solution_consistency"


@pytest.mark.parametrize(
    "check",
    [check_state_mutation, check_feasibility, check_objective, check_nondeterminism],
)
@pytest.mark.parametrize("fault", ["lost", "load", "output"])
def test_shared_canary_checks_separate_input_and_candidate_errors(
    tmp_path, monkeypatch, check, fault
):
    f = _fixture(tmp_path)
    path = f.root / f.spec.canary_case_path
    shared = CandidateCanaryExecution(str(path), 77, None, {})
    arg = "first_execution" if check is check_nondeterminism else "canary_execution"
    adapter = load_problem_adapter(f.spec)

    def broken(*args):
        raise ValueError("failed")

    if fault == "lost":
        path.unlink()
    elif fault == "load":
        monkeypatch.setattr(adapter, "load_instance", broken)
    else:
        monkeypatch.setattr(adapter, "deserialize_solver_output", broken)
    output = SimpleNamespace(to_raw_mapping=dict)
    monkeypatch.setattr(
        f.runner,
        "run_solver",
        lambda **kwargs: SimpleNamespace(success=True, output=output),
    )

    def exercise():
        return check(f.spec, f.runner, str(f.work), adapter=adapter, **{arg: shared})

    if fault == "output":
        result = exercise()
        assert not result.passed and result.severity == "heavy"
    else:
        with pytest.raises(FormalIsolationError):
            exercise()


def test_canary_uses_explicit_root_and_never_switches_after_dispatch(tmp_path):
    f = _fixture(tmp_path)
    data = tmp_path / "declared"
    data.mkdir()
    relative = "probe.json"
    (data / relative).write_bytes((f.root / f.spec.canary_case_path).read_bytes())
    spec = f.spec.model_copy(update={"canary_case_path": relative})
    adapter = load_problem_adapter(spec)
    runner = IsolatedSolverRunner(adapter, tmp_path / "records", data_roots=(data,))
    VerificationGate(runner, adapter=adapter).run_preflight()
    shared = CandidateCanaryExecution(str(data / relative), 77, None, {})
    (f.root / relative).write_bytes((data / relative).read_bytes())
    with pytest.raises(FormalIsolationError, match="VERIFICATION_CANARY_CHANGED"):
        check_state_mutation(
            spec, runner, str(f.work), adapter=adapter, canary_execution=shared
        )


@pytest.mark.parametrize("dependency", ["config.py", "registry.yaml", "operators"])
def test_dependency_cannot_change_kind(tmp_path, dependency):
    f = _fixture(tmp_path, warehouse)
    path = f.work / dependency
    if path.is_dir():
        path.rename(f.work / "original")
        path.write_text("")
    else:
        path.unlink(missing_ok=True)
        path.mkdir()
    f.unit.write_text("def test_ok(): pass")
    with pytest.raises(FormalIsolationError):
        check_unit_tests(f.spec, f.runner, str(f.work))
