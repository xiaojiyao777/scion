"""I9a/b/d. Controlled products of public development inputs, never a panel."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest
import yaml
from run_fixed_candidate_funnel import FreshCopyRunner
from scion.core.evaluation_orchestrator import _execution_outcome_for_exception
from scion.core.execution_outcome import ExecutionOutcome
from scion.observation.sandbox import ObservationSandbox
from scion.problem.loader import load_problem_adapter
from scion.runtime.formal import FormalIsolationError
from scion.runtime.isolated_solver import IsolatedSolverRunner
from scion.runtime.runner import ResourceLimits
from scion.tests import test_cvrp_direct_outer_smoke as cv
from scion.tests import test_warehouse_direct_outer_smoke as wh
from scion.tests.test_cvrp_solver_vrp_smoke import _write_synthetic_vrp
from scion.tests.test_observation_execution import CVRP, WAREHOUSE
from test_routes import ENVELOPE, instrument


def setup(tmp_path, warehouse):
    root = tmp_path / "algorithm"
    root.mkdir()
    template = WAREHOUSE if warehouse else CVRP
    adapter = load_problem_adapter((wh if warehouse else cv)._problem_v1())
    spec = adapter.formal_solver_spec()
    for path in (*spec.workspace_paths, *spec.optional_workspace_paths):
        src = template / path
        if src.is_dir():
            shutil.copytree(
                src, root / path, ignore=shutil.ignore_patterns("__pycache__")
            )
        elif src.exists():
            shutil.copyfile(src, root / path)
    fixture = "instance_development.json" if warehouse else "tiny_development.json"
    case = tmp_path / "development.json"
    shutil.copyfile(template / "data" / fixture, case)
    return root, case, adapter


def solve(runner, root, case, surface=None, *, registry=True):
    return runner.run_solver(
        workdir=str(root),
        instance_path=str(case),
        seed=17,
        time_limit_sec=1,
        selected_surface=surface,
        registry_path=str(root / "registry.yaml") if registry else "",
    )


def recompute(adapter, case, output):
    raw = output.to_raw_mapping()
    instance = adapter.load_instance(str(case))
    artifact = adapter.deserialize_solver_output(raw, instance)
    assert adapter.check_solution_consistency(artifact, instance).passed
    assert adapter.check_feasibility(artifact, instance).passed
    measured = adapter.recompute_objective(artifact, instance)
    assert all(raw["objective"][k] == v for k, v in measured.items())


@pytest.mark.parametrize("warehouse", [True, False])
@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize("explicit", [True, False])
def test_real_solver_access_and_version(
    tmp_path, monkeypatch, warehouse, fixed, explicit
):
    root, case, adapter = setup(tmp_path, warehouse)
    surface = ("vehicle_level" if warehouse else "solver_design") if explicit else None
    records = tmp_path / "private"
    markers = {}
    for label in ("other_input", "other_result", "log", "unassigned"):
        marker = tmp_path / "private-area" / label / "marker"
        marker.parent.mkdir(parents=True)
        marker.write_text("sentinel")
        marker.chmod(0o400)
        markers[label] = str(marker)
    monkeypatch.setenv("SCION_REHEARSAL_ONLY", "test")
    monkeypatch.setenv("SCION_SELECTED_SURFACE", "not-selected")
    monkeypatch.setenv("SCION_PROBLEM_DATA_ROOT", str(case.parent))
    # New module under an admitted directory, read by the actual solver.
    package = "operators" if warehouse else "policies/baseline_modules"
    helper = root / package / "i9_helper.py"
    helper.write_text("FLAG = 713\n")
    if warehouse:
        registry = root / "registry.yaml"
        content = yaml.safe_load(registry.read_text())
        content["operators"][0]["name"] = "i9_selected"
        registry.write_text(yaml.safe_dump(content))
    entry = root / "solver.py"
    # Insert after the original future import, preserve the actual CLI.
    code = entry.read_text()
    future = "from __future__ import annotations\n"
    assert code.count(future) == 1
    probe = (
        "import sys, runpy\n"
        + instrument(markers, "sys.argv[1]", case.read_bytes())
        + f"assert runpy.run_path('{package}/i9_helper.py')['FLAG'] == 713\n"
        + f"assert os.getenv('SCION_SELECTED_SURFACE') == {surface!r}\n"
        + "assert not any(k.endswith('_DATA_ROOT') for k in os.environ)\n"
        + "assert sys.argv[1] == '/input/case.json'\n"
        + "assert os.listdir('/input') == ['case.json']\n"
        + "assert not Path('/scratch/previous').exists()\n"
        + "Path('/scratch/previous').touch()\n"
    )
    entry.write_text(code.replace(future, future + probe))
    delegate = IsolatedSolverRunner(adapter, records, data_roots=[tmp_path])
    runner = (
        FreshCopyRunner(tmp_path, ENVELOPE, delegate=delegate) if fixed else delegate
    )
    result = solve(runner, root, case, surface, registry=explicit)
    assert result.success, result.stderr[-1200:]
    report = json.loads(result.stdout.splitlines()[0])
    assert report["positive"] and not report["env"]
    assert set(report["access"]) == set(markers)
    for access in report["access"].values():
        assert set(access) == {"list", "read", "alias", "write_open"}
        assert set(access.values()) == {2}
    recompute(adapter, case, result.output)
    if warehouse:
        assert (
            "i9_selected" in str(result.output.runtime["operator_registry"])
        ) == explicit
    else:
        assert result.output.runtime["solver_algorithm_active"]
    if fixed:
        assert runner.calls == 1 and not list(runner.temp_root.iterdir())
    folder = records / "execution-000001"
    assert (folder / "case.json").read_bytes() == case.read_bytes()
    assert str(helper.relative_to(root)) in json.loads(
        (folder / "files.json").read_text()
    )
    actual = json.loads((folder / "result.json").read_text())
    assert actual["started"] and actual["status"] == "completed"
    assert actual["cpu_seconds"] > 0 and actual["peak_memory_bytes"] > 0
    assert actual["total_wall_seconds"] >= actual["wall_seconds"] > 0
    assert actual["captured_bytes"] > 0
    assert all(Path(p).read_text() == "sentinel" for p in markers.values())


def test_vrp_and_fallback(tmp_path):
    root, _, adapter = setup(tmp_path, False)
    case = _write_synthetic_vrp(tmp_path)
    runner = IsolatedSolverRunner(adapter, tmp_path / "records", data_roots=[tmp_path])
    success = solve(runner, root, case, "solver_design")
    assert success.success and success.output.runtime["solver_algorithm_active"]
    recompute(adapter, case, success.output)
    (root / "policies/baseline_algorithm.py").write_text(
        "raise ValueError('unavailable')"
    )
    fallback = solve(runner, root, case, "solver_design")
    assert fallback.success and not fallback.output.runtime["solver_algorithm_active"]
    assert (
        runner.records / "execution-000002/case.vrp"
    ).read_bytes() == case.read_bytes()


@pytest.mark.parametrize(
    "fault", ["registry", "missing", "alias", "root", "isolation", "cleanup"]
)
def test_fail_closed_before_learning(tmp_path, monkeypatch, fault):
    root, case, adapter = setup(tmp_path, True)
    runner = IsolatedSolverRunner(
        adapter, tmp_path / "records", data_roots=[] if fault == "root" else [tmp_path]
    )
    if fault == "registry":
        (root / "registry.yaml").unlink()
    if fault == "missing":
        (root / "models.py").unlink()
    if fault == "alias":
        (root / "operators/link.py").symlink_to(root / "models.py")
    if fault == "isolation":
        monkeypatch.setattr(
            ObservationSandbox, "_argv", lambda *args: ["/absent/bwrap"]
        )
    if fault == "cleanup":
        cleanup = tempfile.TemporaryDirectory.cleanup

        def fail(self):
            cleanup(self)
            raise OSError("synthetic cleanup failure")

        monkeypatch.setattr(tempfile.TemporaryDirectory, "cleanup", fail)
    with pytest.raises(FormalIsolationError) as caught:
        solve(runner, root, case)
    assert _execution_outcome_for_exception(caught.value) == (
        ExecutionOutcome.BLOCKED_INFRA,
        caught.value.code,
    )
    log = json.loads((runner.records / "execution-000001/result.json").read_text())
    assert log["status"] == "blocked_infra" and log["started"] == (fault == "cleanup")


@pytest.mark.parametrize("fault", ["bad_output", "offload", "timeout", "cancel"])
def test_child_output_and_cancel(tmp_path, fault):
    root, case, adapter = setup(tmp_path, True)
    code = "import sys, time\nfrom pathlib import Path\n"
    if fault == "bad_output":
        code += "Path(sys.argv[-1]).write_text('invalid')"
    elif fault == "offload":
        code += (
            "print('__offloaded__:/private/never-open', end='')\nraise SystemExit(2)"
        )
    else:
        code += "time.sleep(10)"
    (root / "solver.py").write_text(code)
    runner = IsolatedSolverRunner(
        adapter,
        tmp_path / "records",
        data_roots=[tmp_path],
        limits=ResourceLimits(timeout_sec=1),
    )
    if fault == "cancel":
        runner.set_progress_callback(
            lambda **p: runner.terminate_active_processes() if p["child_pid"] else None
        )
        with pytest.raises(FormalIsolationError, match="FORMAL_EXECUTION_CANCELLED"):
            solve(runner, root, case)
        assert runner.terminate_active_processes() == 0
        return
    result = solve(FreshCopyRunner(tmp_path, ENVELOPE, delegate=runner), root, case)
    assert not result.success and result.output is None
    assert result.error_category == ("timeout" if fault == "timeout" else "crash")
    if fault == "offload":
        assert result.stdout.strip() == "__offloaded__:/private/never-open"


def test_other_runner_cannot_replace_isolated_verification(tmp_path):
    from types import SimpleNamespace

    from scion.core.verification_factory import CampaignVerificationFactory
    from scion.runtime.subprocess_runner import LocalSubprocessRunner
    from scion.verification.gate import VerificationGate

    _, _, adapter = setup(tmp_path, False)
    isolated = IsolatedSolverRunner(adapter, tmp_path / "records")
    with pytest.raises(ValueError, match="must share the formal runner"):
        CampaignVerificationFactory.build(
            verification_gate=VerificationGate(
                LocalSubprocessRunner(), adapter=adapter
            ),
            experiment_protocol=SimpleNamespace(runner=isolated),
            campaign_dir=str(tmp_path),
            adapter=adapter,
        )
