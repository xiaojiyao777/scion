"""V3 and V4 with no host pytest fallback and no exposure of other inputs."""

from __future__ import annotations

import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from scion.core.models import CheckResult
from scion.observation.sandbox import ObservationSandbox, RunLimits, SandboxResult
from scion.observation.source import SourceCopier, namespace
from scion.runtime.formal import (
    FormalIsolationError,
    FormalSolverSpec,
    copy_formal_dependency,
    copy_formal_workspace,
    require_formal_file,
)

_FRAMEWORK = Path(__file__).resolve().parents[1]
_MIB = 1024 * 1024
_LIMITS = RunLimits(60, 60, 2048 * _MIB, 4 * _MIB, 64 * _MIB)
_PYTEST_DEPS = (
    "pytest",
    "_pytest",
    "pluggy",
    "iniconfig",
    "pygments",
    "py.py",
    "packaging",
)
_COUNTERS = {"collected", "passed", "skipped", "failed", "collection_errors"}


class _FormalTestSandbox(ObservationSandbox):
    # Only the suite process needs pytest. Ordinary solver runs never get it.
    ALLOWED_DEPENDENCIES = ObservationSandbox.ALLOWED_DEPENDENCIES.union(_PYTEST_DEPS)


def _stage_suite(problem, runner, root, name, workspace=None):
    spec = getattr(runner, "spec", None)
    if not isinstance(spec, FormalSolverSpec):
        raise FormalIsolationError("FORMAL_SPEC_UNAVAILABLE")
    subject, runtime, inputs = (
        root / subdir for subdir in ("subject", "runtime", "input")
    )
    for directory in (subject, runtime, inputs, root / "public"):
        directory.mkdir(parents=True)
    copier = SourceCopier(forbidden_files=(), max_files=8192, max_bytes=128 * _MIB)
    if name != "preflight":
        if not workspace:
            raise FormalIsolationError("FORMAL_SOURCE_UNAVAILABLE")
        copy_formal_workspace(spec, copier, Path(workspace), subject)
    for path in spec.runtime_paths:
        copy_formal_dependency(copier, _FRAMEWORK, path, runtime / "scion")
    copier.copy(_FRAMEWORK / "observation", "bootstrap.py", runtime)
    copier.copy(_FRAMEWORK / "verification", "formal_pytest_child.py", runtime)
    namespace(runtime)

    suites = {
        "V3_unit_tests": (problem.unit_test_path, ()),
        "V4_regression_tests": (
            problem.regression_test_path,
            spec.regression_test_support,
        ),
    }
    if problem.unit_test_path == problem.regression_test_path:
        raise FormalIsolationError("VERIFICATION_SUITE_UNAVAILABLE")
    for check, (test_file, support) in suites.items():
        if name not in (check, "preflight"):
            continue
        if not test_file or not test_file.endswith(".py"):
            raise FormalIsolationError("VERIFICATION_SUITE_UNAVAILABLE")
        destination = root / check if name == "preflight" else subject
        for path in (test_file, *support):
            require_formal_file(
                Path(problem.root_dir) / path, roots=(problem.root_dir,)
            )
            if copier.copy(Path(problem.root_dir), path, destination) != [path]:
                raise FormalIsolationError("VERIFICATION_SUITE_UNAVAILABLE")
    if name == "preflight":
        # The checked suites remain outside all mounts during this probe.
        suite = "test_probe.py"
        (subject / suite).write_text("def test_probe(): pass\n", encoding="utf-8")
    else:
        suite = suites[name][0]
    (inputs / "suite").write_text(suite, encoding="utf-8")
    return {
        "subject": subject,
        "runtime": runtime,
        "inputs": inputs,
        "module": "formal_pytest_child",
        "mode": "verification",
        "limits": _LIMITS,
        "dependencies": (*spec.dependencies, *_PYTEST_DEPS),
    }


def _execute(runner, staged) -> SandboxResult:
    cancelled = False

    def finish(pid):
        nonlocal cancelled
        cancelled = runner.unregister_child(pid)

    run = _FormalTestSandbox(on_start=runner.register_child, on_finish=finish).run(
        **staged
    )
    if cancelled:
        raise FormalIsolationError("FORMAL_EXECUTION_CANCELLED")
    return run


def preflight_isolated_pytest(problem, runner):
    """Check both declarations, then load the test engine without real tests or data."""
    try:
        with TemporaryDirectory(prefix="scion-verification-") as tmp:
            t0 = time.monotonic_ns()
            staged = _stage_suite(problem, runner, Path(tmp), "preflight")
            result = _decode(_execute(runner, staged), "preflight", t0)
            if not result.passed:
                raise FormalIsolationError("VERIFICATION_PREFLIGHT_FAILED")
    except (OSError, TypeError, ValueError, AttributeError):
        raise FormalIsolationError("VERIFICATION_PREFLIGHT_FAILED") from None


def run_isolated_pytest(problem, runner, workspace, name, t0) -> CheckResult:
    try:
        with TemporaryDirectory(prefix="scion-verification-") as tmp:
            staged = _stage_suite(problem, runner, Path(tmp), name, workspace)
            run = _execute(runner, staged)
    except (OSError, TypeError, ValueError, AttributeError):
        raise FormalIsolationError("VERIFICATION_STAGING_OR_IO_FAILED") from None
    return _decode(run, name, t0)


def _decode(run: SandboxResult, name: str, t0: int) -> CheckResult:
    if run.reason_code == "USER_INTERRUPTED":
        raise KeyboardInterrupt
    if not run.started:
        raise FormalIsolationError("VERIFICATION_ISOLATION_UNAVAILABLE")
    metadata = {
        "isolated": True,
        "wall_seconds": run.wall_seconds,
        "cpu_seconds": run.cpu_seconds,
        "peak_memory_bytes": run.peak_memory_bytes,
        "captured_bytes": run.captured_bytes,
        "exit_code": run.returncode,
    }
    elapsed = (time.monotonic_ns() - t0) // 1_000_000
    if run.reason_code in {"WALL_LIMIT", "CPU_LIMIT"}:
        return CheckResult(
            name, False, "light", "pytest timed out after 60 s", elapsed, metadata
        )
    if (run.reason_code, run.returncode) not in {
        ("COMPLETED", 0),
        ("PROCESS_ERROR", 1),
    }:
        raise FormalIsolationError("VERIFICATION_SUITE_INCOMPLETE")
    try:
        summary = json.loads(run.result) if len(run.result) <= 1024 else None
    except (ValueError, RecursionError):
        summary = None
    if (
        not isinstance(summary, dict)
        or summary.keys() != _COUNTERS
        or any(type(n) is not int or not 0 <= n <= 1_000_000 for n in summary.values())
        or summary["collection_errors"]
        or not summary["collected"]
        or bool(summary["failed"]) != bool(run.returncode)
        or (
            not run.returncode
            and (
                not summary["passed"]
                or summary["passed"] + summary["skipped"] != summary["collected"]
            )
        )
    ):
        raise FormalIsolationError("VERIFICATION_SUMMARY_INVALID")
    metadata.update(summary)
    passed = run.returncode == 0
    detail = "all tests passed" if passed else "pytest exit=1"
    return CheckResult(name, passed, "light", detail, elapsed, metadata)
