"""Shared candidate canary execution for runtime verification checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from scion.core.models import RunResult
from scion.runtime.formal import (
    FormalIsolationError,
    require_formal_file,
    resolve_formal_input,
)
from scion.runtime.runner import Runner, run_solver_with_surface

SHARED_CANARY_SEED = 77


@dataclass(frozen=True)
class CandidateCanaryExecution:
    """One solver execution shared by V5/V6/V7 and the first V8 sample."""

    case_path: str
    seed: int
    result: RunResult | None
    raw_output: Mapping[str, Any] | None
    error: str = ""


def run_canary_solver(
    runner: Runner, *, workdir: str, instance_path: str, **kwargs
) -> RunResult:
    """Recheck the same formal input when a solver result comes back."""
    if getattr(runner, "isolate_formal", False) is not True:
        return run_solver_with_surface(
            runner, workdir=workdir, instance_path=instance_path, **kwargs
        )

    data_roots = getattr(runner, "data_roots", ())
    path = resolve_formal_input(instance_path, workspace=workdir, data_roots=data_roots)
    try:
        result = run_solver_with_surface(
            runner, workdir=workdir, instance_path=str(path), **kwargs
        )
    except (OSError, ImportError):
        # Candidate failures are RunResult values, outside-process I/O is infrastructure.
        raise FormalIsolationError("VERIFICATION_RUNNER_UNAVAILABLE") from None
    require_formal_file(path, roots=(workdir, *data_roots))
    return result


def load_canary_instance(adapter, runner: Runner, case_path: str):
    """A failed input read is separate from a failed candidate deserialization."""
    if getattr(runner, "isolate_formal", False) is not True:
        return adapter.load_instance(case_path)
    root = getattr(getattr(adapter, "spec", None), "root_dir", None)
    roots = (root, *getattr(runner, "data_roots", ()))
    path = require_formal_file(case_path, roots=roots)
    try:
        instance = adapter.load_instance(str(path))
    except FormalIsolationError:
        raise
    except Exception:  # noqa: BLE001 - problem-specific loader exceptions are evaluator failures
        raise FormalIsolationError("VERIFICATION_CANARY_LOAD_FAILED") from None
    require_formal_file(path, roots=roots)
    return instance


def run_candidate_canary(
    runner: Runner,
    *,
    candidate_workspace: str,
    case_path: str,
    registry_path: str,
    selected_surface: str | None,
    runtime_time_limit_sec: int | float,
) -> CandidateCanaryExecution:
    """Execute and parse the candidate canary exactly once."""

    try:
        result = run_canary_solver(
            runner,
            workdir=candidate_workspace,
            instance_path=case_path,
            seed=SHARED_CANARY_SEED,
            time_limit_sec=runtime_time_limit_sec,
            registry_path=registry_path,
            selected_surface=selected_surface,
        )
    except FormalIsolationError:
        raise
    except Exception as exc:
        return CandidateCanaryExecution(
            case_path=case_path,
            seed=SHARED_CANARY_SEED,
            result=None,
            raw_output=None,
            error=str(exc),
        )

    if not result.success:
        detail = result.stderr.strip() if result.stderr else ""
        return CandidateCanaryExecution(
            case_path=case_path,
            seed=SHARED_CANARY_SEED,
            result=result,
            raw_output=None,
            error=detail or str(result.error_category or "solver failed"),
        )

    try:
        raw = _raw_output_from_result(result)
    except Exception as exc:
        return CandidateCanaryExecution(
            case_path=case_path,
            seed=SHARED_CANARY_SEED,
            result=result,
            raw_output=None,
            error=str(exc),
        )
    if raw is None:
        return CandidateCanaryExecution(
            case_path=case_path,
            seed=SHARED_CANARY_SEED,
            result=result,
            raw_output=None,
            error="solver produced no output",
        )
    return CandidateCanaryExecution(
        case_path=case_path,
        seed=SHARED_CANARY_SEED,
        result=result,
        raw_output=raw,
    )


def _raw_output_from_result(result: RunResult) -> Mapping[str, Any] | None:
    if result.output is None:
        return None
    return result.output.to_raw_mapping()
