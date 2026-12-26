"""I9. Full entrances and explicit stage probes, on public copies only."""

import json
import shutil
import signal
from pathlib import Path

import pytest
import run_fixed_candidate_funnel as fixed
import yaml
from scion.cli.commands.init_run import _CampaignOuterHardwall
from scion.cli.main import app
from scion.observation.sandbox import ObservationSandbox
from scion.proposal.mock_client import MockLLMClient
from scion.runtime.formal import FormalIsolationError
from scion.runtime.isolated_solver import IsolatedSolverRunner
from scion.runtime.subprocess_runner import LocalSubprocessRunner
from scion.tests import test_fixed_candidate_funnel as scenarios
from test_formal import cv, setup, wh
from test_routes import instrument
from typer.testing import CliRunner


def options(values):
    return [x for k, v in values.items() for x in ("--" + k.replace("_", "-"), str(v))]


def read(path):
    return json.loads(path.read_text())


@pytest.fixture
def probes(tmp_path, monkeypatch):
    # Capture the instrumented executable's first line, independent of the
    # host's metrics writer. No changes to the child or evaluator result.
    real = ObservationSandbox.run
    reports = []

    def capture(self, **kwargs):
        result = real(self, **kwargs)
        if kwargs["module"] == "formal_entry" and result.started:
            assert result.returncode == 0, result.stderr[-500:]
            reports.append(json.loads(result.stdout.splitlines()[0]))
        return result

    def forbid(*args, **kwargs):
        pytest.fail("unexpected local fallback")

    monkeypatch.setattr(ObservationSandbox, "run", capture)
    monkeypatch.setattr(LocalSubprocessRunner, "run_solver", forbid)
    monkeypatch.setenv("SCION_REHEARSAL_ONLY", "synthetic")
    return reports


def data(tmp_path, warehouse):
    root, case, adapter = setup(tmp_path, warehouse)
    spec = adapter.spec
    template = Path(spec.root_dir)
    for path in spec.development_problem_package_paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(template / path, root / path)
    (root / "tests").mkdir()
    for path in {
        spec.unit_test_path,
        spec.regression_test_path,
        spec.development_unit_test_path,
        spec.development_regression_test_path,
    }:
        shutil.copyfile(template / path, root / path)
    (root / "data").mkdir()
    support = adapter.formal_solver_spec().regression_test_support
    split = {
        "screening": ["data/s0.json", "data/s1.json"],
        "validation": ["data/v.json"],
        "frozen": ["data/f.json"],
        "canary": ["data/c.json"],
    }
    seeds = {"screening": [1, 2], "validation": [3], "frozen": [4], "canary": [5]}
    retained = {
        "screening": [],
        "validation": [],
        "frozen": ["data/r.json"],
        "canary": [],
    }
    for path in (
        *support,
        "data/instance_development.json",
        "data/r.json",
        *(v for group in split.values() for v in group),
    ):
        shutil.copyfile(case, root / path)
    markers = {
        "other_input": str(root / "data/s1.json"),
        "unassigned": str(root / "data/r.json"),
    }
    for kind in ("other_result", "log"):
        marker = tmp_path / kind / "marker"
        marker.parent.mkdir()
        marker.write_text("sentinel")
        markers[kind] = str(marker)
    entry = root / "solver.py"
    future = "from __future__ import annotations\n"
    payload = instrument(markers, "sys.argv[1]", case.read_bytes())
    payload += "\nassert os.listdir('/input') == ['case.json']\n"
    code = (
        future
        + "import sys\nif __name__ == '__main__':\n    exec("
        + repr(payload)
        + ")\n"
    )
    entry.write_text(entry.read_text().replace(future, code))

    def save(name, mapping):
        dest = tmp_path / (name + ".yaml")
        dest.write_text(yaml.safe_dump({"version": "I9", **mapping}))
        return dest

    config = wh.WAREHOUSE_CONFIG_DIR if warehouse else cv.CVRP_DIR
    definition = yaml.safe_load((config / "problem-v1.yaml").read_text())
    definition.update(root_dir=str(root), canary_case_path=support[0])
    problem = tmp_path / "problem-v1.yaml"
    problem.write_text(yaml.safe_dump(definition))
    protocol = yaml.safe_load((wh.FIXTURE_DIR / "protocol.yaml").read_text())
    protocol["screening"].update(
        expand_to_modify=2,
        expand_to_create=2,
        expand_n_seeds=2,
        require_expanded_for_pass=True,
    )
    return {
        "label": "public",
        "baseline_source": root,
        "problem_spec": problem,
        "protocol": save("protocol", protocol),
        "split": save("split", split),
        "seeds": save("seeds", seeds),
        "retained_split": save("retained_split", retained),
        "retained_seeds": save("retained_seeds", {**retained, "frozen": [6]}),
        "selected_surface": "vehicle_level" if warehouse else "solver_design",
        "time_limit_sec": 1,
        "outer_hardwall_sec": 300,
    }


def fixed_data(tmp_path, warehouse):
    inputs = data(tmp_path, warehouse)
    candidate = tmp_path / "candidate"
    shutil.copytree(inputs["baseline_source"], candidate)
    change = (
        "operators/change_vehicle_type.py"
        if warehouse
        else "policies/baseline_modules/local_search.py"
    )
    with (candidate / change).open("a") as stream:
        stream.write("\n# I9 public no-op\n")
    return dict(**inputs, candidate_source=candidate, changed_file=change)


def audit(output, probes):
    records = sorted((output / "formal_execution").glob("execution-*"))
    assert len(records) == len(probes) > 0
    requests = []
    for record, report in zip(records, probes):
        assert report["positive"] and not report["env"]
        assert set(report["access"]) == {
            "other_input",
            "unassigned",
            "other_result",
            "log",
        }
        assert all(list(row.values()) == [2] * 4 for row in report["access"].values())
        request = read(record / "request.json")
        assert (record / "case.json").read_bytes() == (
            output.parent / "development.json"
        ).read_bytes()
        assert read(record / "result.json")["status"] == "completed"
        requests.append(request)
    return requests


@pytest.mark.parametrize("warehouse", [False, True])
def test_fixed(tmp_path, probes, warehouse):
    inputs = fixed_data(tmp_path, warehouse)
    output = tmp_path / "funnel"
    args = [*options(inputs), "--output-dir", str(output), "--isolate-formal"]
    assert fixed.main(args + ["--check"]) == 0
    assert not output.exists() and not probes
    assert fixed.main(args) == 0
    terminal = read(output / "terminal.json")
    assert read(output / "input.json")["isolate_formal"]
    assert terminal["canary"]["passed"] and terminal["stages"]
    requests = audit(output, probes)
    assert len(requests) == terminal["counters"]["solver_subprocesses"] >= 10
    assert {Path(r["workspace"]).name for r in requests[:10]} == {
        "baseline",
        "candidate",
    }
    assert {r["seed"] for r in requests[:10]} == {1, 2, 5}
    assert not list((output / "subject_workspaces").iterdir())


@pytest.mark.parametrize("warehouse", [False, True])
def test_disjoint_stage_probes(tmp_path, probes, warehouse):
    inputs = fixed_data(tmp_path, warehouse)
    prepared = fixed.prepare(
        fallback_time_limit_sec=inputs.pop("time_limit_sec"),
        timeout_guard_sec=15,
        memory_mb=4096,
        changed_files=[inputs.pop("changed_file")],
        **inputs,
    )
    output = tmp_path / "stages"
    output.mkdir()
    delegate = IsolatedSolverRunner(prepared.adapter, output / "formal_execution")
    runner = fixed.FreshCopyRunner(output, prepared.envelope, delegate=delegate)
    main, retained = fixed._make_protocols(prepared, runner, output)
    for i, (protocol, stage, case, seed) in enumerate(
        (
            (main, fixed.ExperimentStage.SCREENING, "s0", 1),
            (main, fixed.ExperimentStage.VALIDATION, "v", 3),
            (main, fixed.ExperimentStage.FROZEN, "f", 4),
            (retained, fixed.ExperimentStage.FROZEN, "r", 6),
        )
    ):
        result = protocol.run_experiment(
            stage,
            str(prepared.candidate),
            str(prepared.baseline),
            "modify",
            selected_surface=prepared.selected_surface,
            paired_execution=fixed._paired_spec(
                label="probe",
                ordinal=i,
                cases=prepared.split_manifest.screening
                if not i
                else [f"data/{case}.json"],
                seeds=[seed],
            ),
        )
        assert result.stats.valid_pairs == 1
    requests = audit(output, probes)
    assert [r["seed"] for r in requests] == [1, 1, 3, 3, 4, 4, 6, 6]
    assert runner.calls == 8 and not list(runner.temp_root.iterdir())


def test_fixed_isolation_missing(tmp_path, probes, monkeypatch):
    inputs = fixed_data(tmp_path, True)
    output = tmp_path / "funnel"
    monkeypatch.setattr(ObservationSandbox, "_argv", lambda *args: ["/absent/bwrap"])
    assert (
        fixed.main([*options(inputs), "--output-dir", str(output), "--isolate-formal"])
        == 2
    )
    terminal = read(output / "terminal.json")
    assert terminal["status"] == "blocked_infra" and not probes
    assert terminal["terminal_type"] == "FORMAL_ISOLATION_UNAVAILABLE"
    assert terminal["counters"]["solver_subprocesses"] == 1


@pytest.mark.parametrize(
    "warehouse,stop_at",
    [
        (False, None),
        (True, None),
        (True, 1),
        (True, 2),
        (True, 4),
        (True, 6),
        (True, 9),
        (True, "suite"),
        (True, "solver"),
    ],
)
def test_cli(tmp_path, probes, monkeypatch, warehouse, stop_at):
    # Preflight, V3, V4, two Verification calls, paired canary and screening.
    argv = ObservationSandbox._argv
    launches = []

    def dispatch(self, *args):
        launches.append(args[3])
        if len(launches) == stop_at:
            return ["/absent/bwrap"]
        return argv(self, *args)

    monkeypatch.setattr(ObservationSandbox, "_argv", dispatch)
    if isinstance(stop_at, str):
        enter = _CampaignOuterHardwall.__enter__
        register = IsolatedSolverRunner.register_child

        def capture_wall(self):
            self_context.append(self)
            return enter(self)

        self_context = []

        def stop(self, pid):
            register(self, pid)
            if len(launches) == (2 if stop_at == "suite" else 4):
                self_context[0].expired.set()
                signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        monkeypatch.setattr(_CampaignOuterHardwall, "__enter__", capture_wall)
        monkeypatch.setattr(IsolatedSolverRunner, "register_child", stop)
    inputs = data(tmp_path, warehouse)
    output = tmp_path / "campaign"
    orig = MockLLMClient.__init__
    problem = wh if warehouse else cv

    def init(self, **kw):
        orig(
            self,
            hypothesis_response=problem._hypothesis_response(),
            patch_response=problem._patch_response(),
            **kw,
        )

    monkeypatch.setattr(MockLLMClient, "__init__", init)
    args = dict(
        problem=inputs["problem_spec"],
        campaign_dir=output,
        rounds=1,
        provider_call_cap=4,
        **{
            k: inputs[k]
            for k in (
                "split",
                "seeds",
                "protocol",
                "time_limit_sec",
                "outer_hardwall_sec",
            )
        },
    )
    result = CliRunner().invoke(
        app,
        ["run", "--mock-llm", "--isolate-formal", *options(args)],
        catch_exceptions=False,
    )
    status = read(output / "status.json")["run_result"]
    if isinstance(stop_at, str):
        assert result.exit_code == 124, result.output
        assert status["stop_reason"] == "OUTER_HARDWALL_EXCEEDED"
        assert status["execution_outcome_counts"]["interrupted"] == 1
        assert not probes
        return
    if stop_at:
        assert result.exit_code == 20, result.output
        assert len(launches) == stop_at
        assert not status["evaluated_rounds"]
        if stop_at == 1:
            assert status["stop_reason"] == "execution_blocked_infra"
            assert status["last_execution_outcome"]["stage"] == "preflight"
            assert status["scheduled_calls"] == 0
            assert not (output / "llm_traces").exists()
        else:
            assert status["last_execution_outcome"]["outcome"] == "blocked_infra"
            assert status["execution_outcome_counts"]["blocked_infra"] == 1
        return
    assert result.exit_code == 0, result.output
    assert status["evaluated_rounds"] == 1
    requests = audit(output, probes)
    assert (
        len([r for r in requests if Path(r["instance"]).name in {"s0.json", "s1.json"}])
        == 2
    )


@pytest.mark.parametrize("fault", ["infra", "deadline"])
def test_retained_stop_preserves_prior_decisions(tmp_path, probes, monkeypatch, fault):
    # Simulated Decisions for exception persistence only. No stage admissions.
    inputs = fixed_data(tmp_path, True)
    output = tmp_path / "funnel"
    protocol = scenarios._Protocol(
        [
            scenarios._result(stage)
            for stage in (
                fixed.ExperimentStage.SCREENING,
                fixed.ExperimentStage.VALIDATION,
                fixed.ExperimentStage.FROZEN,
            )
        ]
    )
    retained = scenarios._Protocol([])

    def failure(*args, **kwargs):
        if fault == "deadline":
            raise fixed.Interrupted("OUTER_HARDWALL")
        raise FormalIsolationError("FORMAL_STORAGE_UNAVAILABLE")

    monkeypatch.setattr(retained, "run_experiment", failure)
    monkeypatch.setattr(fixed, "_make_protocols", lambda *args: (protocol, retained))
    scenarios._install_decisions(
        monkeypatch,
        fixed.Decision.QUEUE_VALIDATE,
        fixed.Decision.QUEUE_FROZEN,
        fixed.Decision.PROMOTE,
    )
    rc = fixed.main([*options(inputs), "--output-dir", str(output), "--isolate-formal"])
    terminal = read(output / "terminal.json")
    assert rc == (130 if fault == "deadline" else 2)
    assert terminal["status"] == (
        "interrupted" if fault == "deadline" else "blocked_infra"
    )
    assert terminal["canary"]["passed"]
    assert len(terminal["stages"]) == 3
    assert terminal["promotion"]["decision"] == fixed.Decision.PROMOTE.value
    assert terminal["stop_stage"] == "retained" and "retained" not in terminal
    assert not probes


@pytest.mark.parametrize("alias", ["symlink", "hardlink", "traversal"])
def test_protocol_rejects_aliased_case_before_dispatch(tmp_path, probes, alias):
    inputs = fixed_data(tmp_path, True)
    prepared = fixed.prepare(
        fallback_time_limit_sec=inputs.pop("time_limit_sec"),
        timeout_guard_sec=15,
        memory_mb=4096,
        changed_files=[inputs.pop("changed_file")],
        **inputs,
    )
    delegate = IsolatedSolverRunner(prepared.adapter, tmp_path / "formal_execution")
    runner = fixed.FreshCopyRunner(tmp_path, prepared.envelope, delegate=delegate)
    main, _ = fixed._make_protocols(prepared, runner, tmp_path)
    root = inputs["baseline_source"]
    path = root / "data/c.json"
    if alias == "traversal":
        name = "data/../data/c.json"
    else:
        name = "data/c.json"
        path.unlink()
        if alias == "symlink":
            path.symlink_to(root / "data/v.json")
        else:
            path.hardlink_to(root / "data/v.json")
    with pytest.raises(FormalIsolationError):
        main._resolve_case_path_status(name, workspace=str(root))
    assert not runner.calls and not probes


@pytest.mark.parametrize("problem", [cv, wh], ids=["cvrp", "warehouse"])
def test_materials_and_feedback_with_isolation(tmp_path, monkeypatch, problem):
    """Actual public work, veto, ready, one formal round and the next H."""
    from scion.tests import test_p6_research_arms as arms

    inputs = data(tmp_path, problem is wh)
    source = inputs["baseline_source"]
    definition = yaml.safe_load(inputs["problem_spec"].read_text())
    definition["canary_case_path"] = "data/verification.json"
    inputs["problem_spec"].write_text(yaml.safe_dump(definition))
    shutil.copyfile(tmp_path / "development.json", source / "data/verification.json")
    # Use the original program, without the file access test instrumentation.
    template = wh.WAREHOUSE_WORKSPACE if problem is wh else cv.CVRP_DIR
    shutil.copyfile(template / "solver.py", source / "solver.py")
    output = tmp_path / "campaign"

    def save(name, data):
        dest = tmp_path / f"{name}.json"
        dest.write_text(json.dumps(data))
        return dest

    settings = arms.config(
        research_materials_enabled=True,
        link_research_notes=True,
        group_source_rows=True,
        budget=arms.replace(
            arms.config().budget,
            max_source_bytes=64 * 1024**2,
            max_files_per_action=4000,
            max_storage_bytes=512 * 1024**2,
        ),
    )
    args = {
        "problem": inputs["problem_spec"],
        "campaign_dir": output,
        "rounds": arms.ROUNDS,
        "provider_call_cap": 64,
        "research_input": save(
            "question", {"current_question": arms.QUESTION, "observations": []}
        ),
        "code_research_limits": save(
            "limits",
            arms.asdict(
                arms.CodeResearchLimits(
                    max_turns=18, max_test_calls=2, max_test_files=128
                )
            ),
        ),
        "public_research": save("settings", arms.asdict(settings)),
        **{
            k: inputs[k]
            for k in (
                "split",
                "seeds",
                "protocol",
                "time_limit_sec",
                "outer_hardwall_sec",
            )
        },
    }
    turns = arms.ArmTurns(problem, "C-opt-in")
    roles = []
    marker = "I9_evaluator_private_output"

    def inspect(role, snapshot):
        roles.append(role)
        visible = str(snapshot.structured_context) + snapshot.user_prompt
        assert all(
            term not in visible
            for term in (
                marker,
                "formal_execution/",
                "execution-000001",
                str(output),
            )
        )
        return getattr(turns, role)(snapshot)

    monkeypatch.setattr(
        arms.CreativeLayer,
        "call_hypothesis_research_turn",
        lambda self, snapshot: inspect("hypothesis", snapshot),
    )
    monkeypatch.setattr(
        arms.CreativeLayer,
        "call_code_research_turn",
        lambda self, snapshot: inspect("code", snapshot),
    )
    monkeypatch.setattr(
        arms.CreativeLayer,
        "call_code_research_finalize",
        lambda *_: pytest.fail("ready should export without provider call"),
    )
    run = IsolatedSolverRunner.run_solver

    def tagged(self, **kwargs):
        result = run(self, **kwargs)
        (self.records / marker).write_text(marker)
        return result

    monkeypatch.setattr(IsolatedSolverRunner, "run_solver", tagged)
    result = CliRunner().invoke(
        app,
        ["run", "--mock-llm", "--isolate-formal", *options(args)],
        catch_exceptions=False,
    )
    assert result.exit_code == 20, result.output
    status = read(output / "status.json")["run_result"]
    assert status["evaluated_rounds"] == 1, status
    assert (
        status["last_execution_outcome"]["reason_code"] == "PROVIDER_CALL_BLOCKED_INFRA"
    )
    assert turns.history and roles[-1] == "hypothesis" and "code" in roles
    assert (output / "formal_execution" / marker).exists()
    assert set(turns.observations) == {"current", "base", "draft"}
