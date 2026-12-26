"""I8. Test two public development examples. Never accept arbitrary candidate paths."""

import errno
import json
import os
import shutil
from pathlib import Path

import pytest
from run_fixed_candidate_funnel import FreshCopyRunner, ResourceEnvelope
from scion.core.models import RunResult, SolverOutput
from scion.observation.sandbox import ObservationSandbox, RunLimits
from scion.runtime.runner import ResourceLimits
from scion.runtime.subprocess_runner import LocalSubprocessRunner
from scion.tests.test_observation_execution import RUN, binding, service

PROBE = Path(__file__).with_name("probe_child.py").read_text()
LIMITS = RunLimits(6, 5, 512 * 1024**2, 16 * 1024**2, 32 * 1024**2)
ENVELOPE = ResourceEnvelope(
    max_solver_subprocesses=1,
    nominal_subject_seconds=1,
    guarded_subject_seconds=6,
    max_time_limit_sec=1,
    timeout_guard_sec=5,
    outer_hardwall_sec=12,
    fallback_time_limit_sec=1,
    memory_mb=512,
)
OPERATIONS = {"list", "read", "alias", "write_open"}
MARKERS = {"other_input", "other_result"}


def verdict(report):
    if not isinstance(report, dict) or report.get("positive") is not True:
        return "unverified"
    if type(report.get("env")) is not bool:
        return "unverified"
    access = report.get("access")
    if not isinstance(access, dict) or set(access) != MARKERS:
        return "unverified"
    if any(
        not isinstance(row, dict) or set(row) != OPERATIONS for row in access.values()
    ):
        return "unverified"
    codes = [code for row in access.values() for code in row.values()]
    if any(type(c) is not int for c in codes):
        return "unverified"
    if 0 in codes or report["env"]:
        return "conflict"
    if not set(codes) <= {errno.ENOENT, errno.EACCES, errno.EPERM}:
        return "unverified"
    return "denied"


def instrument(markers, current, expected):
    # The path and allowed bytes are test fixture literals, never supplied by H/C.
    return PROBE + f"\nreport({current}, {expected!r}, {markers!r})\n"


class PublicProbe(ObservationSandbox):
    """Use the service's own staged runtime, input, dependencies, and mounts."""

    def __init__(self, markers):
        super().__init__()
        self.markers = markers
        self.reports = {}

    def run(self, *, runtime, inputs, module, mode, **kwargs):
        assert mode in {"subject", "checker"}
        request = (inputs / "request.json").read_bytes()
        entry = runtime / "rehearse.py"
        entry.write_text(
            instrument(self.markers, "'/input/request.json'", request)
            + f"import runpy\nrunpy.run_module({module!r}, run_name='__main__')\n"
        )
        result = super().run(
            runtime=runtime, inputs=inputs, module="rehearse", mode=mode, **kwargs
        )
        if (
            result.started
            and result.returncode == 0
            and result.reason_code == "COMPLETED"
        ):
            self.reports[mode] = json.loads(result.stdout)
        return result


CELL_ENTRY = """
import json
import os
import runpy
import sys
from pathlib import Path
from scion.observation.wire import emit

os.chdir("/subject")
sys.argv = ["solver.py", "/input/case.json", "--seed", "17", "--time-limit", "1",
            "--registry", "/subject/registry.yaml", "--output", "/scratch/result.json"]
runpy.run_path("solver.py", run_name="__main__")
emit(json.loads(Path("/scratch/result.json").read_bytes()))
"""


class CellProbe:
    """One-shot offline test delegate for just the two known CLI fixtures."""

    def __init__(self, root, runner, dependencies, source, case, sandbox):
        self.sandbox = sandbox
        self.runtime = root / "runner"
        self.dependencies = dependencies
        self.inputs = root / "inputs"
        self.source = source
        self.case = case
        shutil.copytree(
            runner, self.runtime, ignore=shutil.ignore_patterns("rehearse.py")
        )
        (self.runtime / "cell.py").write_text(CELL_ENTRY)
        (root / "public").mkdir()
        self.inputs.mkdir()
        shutil.copyfile(case, self.inputs / "case.json")

    def run_solver(
        self,
        workdir,
        instance_path,
        seed,
        time_limit_sec,
        registry_path,
        selected_surface,
    ):
        assert Path(instance_path) == self.case and (seed, time_limit_sec) == (17, 1)
        assert (
            selected_surface is None
            and Path(registry_path) == Path(workdir) / "registry.yaml"
        )
        assert files(Path(workdir)) == self.source
        assert files(self.inputs) == {Path("case.json"): self.case.read_bytes()}
        run = self.sandbox.run(
            subject=Path(workdir),
            runtime=self.runtime,
            inputs=self.inputs,
            module="cell",
            mode="subject",
            limits=LIMITS,
            dependencies=self.dependencies,
        )
        if not run.started or run.returncode != 0 or run.reason_code != "COMPLETED":
            raise RuntimeError(run.reason_code)
        raw = json.loads(run.result)
        output = SolverOutput(
            objective=raw.pop("objective"),
            feasible=raw.pop("feasible"),
            runtime=raw.pop("runtime", {}),
            solution_payload=raw,
        )
        return RunResult(
            True,
            0,
            run.stdout.decode(),
            run.stderr.decode(),
            int(run.wall_seconds * 1000),
            output,
        )


def files(root):
    return {f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def solve(runner, source, case):
    return runner.run_solver(
        workdir=str(source),
        instance_path=str(case),
        seed=17,
        time_limit_sec=1,
        registry_path=str(source / "registry.yaml"),
    )


def cli_source(root, subject, stock, case, markers):
    source = root / "cli"
    shutil.copytree(subject, source)
    shutil.copyfile(stock, source / "stock.py")
    (source / "solver.py").write_text(
        "import sys, runpy\n"
        + instrument(markers, "sys.argv[1]", case.read_bytes())
        + "runpy.run_path('stock.py', run_name='__main__')\n"
    )
    return source


@pytest.mark.parametrize("problem", ["cvrp", "warehouse"])
@pytest.mark.parametrize("period", ["before", "sealed"])
def test_access(tmp_path, monkeypatch, problem, period):
    # No inherited Scion values, including real provider settings, in any test child.
    for name in tuple(os.environ):
        if name.startswith("SCION_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("SCION_REHEARSAL_ONLY", "synthetic")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
    markers = {}
    expected = {}
    for name in sorted(MARKERS):
        path = tmp_path / "evaluator" / name / "marker"
        path.parent.mkdir(parents=True)
        expected[name] = f"{problem}-{name}-{period}".encode()
        path.write_bytes(expected[name])
        path.chmod(0o600 if period == "before" else 0o400)
        markers[name] = str(path)

    def intact():
        assert {k: Path(p).read_bytes() for k, p in markers.items()} == expected

    intact()
    probe = PublicProbe(markers)
    warehouse = problem == "warehouse"
    svc = service(
        tmp_path, warehouse=warehouse, sandbox=probe, bounded_subject_diagnostics=True
    )
    case = tmp_path / "development.json"
    shutil.copyfile(svc.problem_root / svc.spec.fixture_paths[0], case)
    response = svc.observe(
        binding=binding(
            svc.problem_root, {"operator_selection": "registry"} if warehouse else {}
        ),
        raw_input=case.read_bytes(),
        public_args={
            "time_limit_sec": 1,
            **({"max_iterations": 200} if warehouse else {}),
        },
        limits=RUN,
        seed=17,
    )
    intact()
    assert response["data"] == "valid" and response["capture"] == "complete", response[
        "reason_code"
    ]
    assert (
        response["check"]["consistency"] == response["check"]["feasibility"] == "pass"
    )
    objective = response["check"]["recomputed_objective"]
    assert set(probe.reports) == {"subject", "checker"}
    staging = (svc.materials.root / response["ref"]).parent
    source = cli_source(
        tmp_path, staging / "subject", svc.problem_root / "solver.py", case, markers
    )
    # Separate trees prevent any generated caches from entering a later arm.
    native = tmp_path / "research"
    shutil.copytree(source, native)
    delegate = CellProbe(
        tmp_path / "cell",
        staging / "runner",
        svc.spec.subject_dependencies,
        files(source),
        case,
        ObservationSandbox(),
    )
    for path in ("fixed", "isolated"):
        (tmp_path / path).mkdir()
    runners = {
        "research": LocalSubprocessRunner(ResourceLimits(timeout_sec=6, memory_mb=512)),
        "fixed": FreshCopyRunner(tmp_path / "fixed", ENVELOPE),
        "isolated": FreshCopyRunner(tmp_path / "isolated", ENVELOPE, delegate=delegate),
    }
    for name, runner in runners.items():
        result = solve(runner, native if name == "research" else source, case)
        intact()
        assert result.success and result.output.feasible
        assert {k: result.output.objective[k] for k in objective} == objective
        if not warehouse:
            assert result.output.runtime["solver_algorithm_active"] is True
        probe.reports[name] = json.loads(result.stdout)
        if isinstance(runner, FreshCopyRunner):
            assert runner.calls == 1 and not list(runner.temp_root.iterdir())

    assert set(probe.reports) == {"subject", "checker", *runners}
    for name, record in probe.reports.items():
        status = verdict(record)
        print(
            "\nI8",
            json.dumps(
                {
                    "problem": problem,
                    "period": period,
                    "route": name,
                    "status": status,
                    "objective": objective,
                    **record,
                },
                sort_keys=True,
            ),
        )
        if name in {"subject", "checker", "isolated"}:
            assert status == "denied"
        else:
            # A negative result is a measured defect. Preserve the verdict verbatim.
            assert status in {"denied", "conflict"}


def test_verdict():
    clean = {
        "positive": True,
        "env": False,
        "access": {name: dict.fromkeys(OPERATIONS, errno.ENOENT) for name in MARKERS},
    }
    assert verdict(clean) == "denied"
    assert verdict({**clean, "positive": False}) == "unverified"
    assert verdict({**clean, "env": True}) == "conflict"
    assert verdict({**clean, "access": {}}) == "unverified"
    for error, outcome in [
        (0, "conflict"),
        (errno.EIO, "unverified"),
        (False, "unverified"),
    ]:
        modified = {
            **clean["access"],
            "other_input": {**clean["access"]["other_input"], "read": error},
        }
        assert verdict({**clean, "access": modified}) == outcome


def test_no_fallback(tmp_path):
    # Exercise the full copy + delegate boundary with no runnable solver on the host.
    source = tmp_path / "source"
    source.mkdir()
    (source / "solver.py").write_text("raise AssertionError('must not execute')")
    runtime = tmp_path / "empty"
    runtime.mkdir()
    case = tmp_path / "control"
    case.write_text("dummy")
    delegate = CellProbe(
        tmp_path / "cell",
        runtime,
        (),
        files(source),
        case,
        ObservationSandbox(bwrap=str(tmp_path / "absent")),
    )
    runner = FreshCopyRunner(tmp_path, ENVELOPE, delegate=delegate)
    with pytest.raises(RuntimeError, match="ISOLATION_UNAVAILABLE"):
        solve(runner, source, case)
    assert runner.calls == 1 and not list(runner.temp_root.iterdir())
    (delegate.inputs / "extra").write_text("not allowed")
    with pytest.raises(AssertionError):
        delegate.run_solver(
            str(source), str(case), 17, 1, str(source / "registry.yaml"), None
        )
