"""Opt-in formal runner. One read-only solver closure and one input per process."""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path

from scion.core.models import RunResult
from scion.observation.sandbox import ObservationSandbox, RunLimits, SandboxResult
from scion.observation.source import ObservationError, SourceCopier, namespace
from scion.runtime.formal import (
    FormalIsolationError,
    FormalSolverSpec,
    copy_formal_dependency,
    copy_formal_workspace,
    require_formal_file,
)
from scion.runtime.runner import ResourceLimits
from scion.runtime.subprocess_runner import (
    _SOLVER_WALL_CLOCK_GRACE_SEC,
    _inline_stream,
    _parse_solver_output,
)

_FRAMEWORK = Path(__file__).resolve().parents[1]
_MIB = 1024 * 1024


def _write(path: Path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, allow_nan=False)


def _stage(spec, workspace, case, registry, folder, record, surface, seed, seconds):
    subject, runtime, inputs = (folder / d for d in ("subject", "runtime", "inputs"))
    for directory in (subject, runtime, inputs, folder / "public"):
        directory.mkdir()
    copier = SourceCopier(forbidden_files=(), max_files=8192, max_bytes=128 * _MIB)
    # Copy the case independently, then remove even its original basename.
    if case.suffix.lower() not in spec.case_suffixes or not case.is_file():
        raise FormalIsolationError("FORMAL_INPUT_INVALID")
    copier.copy(case.parent, case.name, inputs)
    name = "case" + case.suffix.lower()
    (inputs / case.name).rename(inputs / name)
    shutil.copyfile(inputs / name, record / name)
    files = copy_formal_workspace(spec, copier, workspace, subject)
    args = ["/input/" + name, "--seed", str(seed), "--time-limit", str(seconds)]
    if registry:
        if Path(registry).absolute() != workspace / "registry.yaml":
            raise FormalIsolationError("FORMAL_REGISTRY_MISMATCH")
        if spec.uses_registry and "registry.yaml" not in files:
            raise FormalIsolationError("FORMAL_REGISTRY_UNAVAILABLE")
        args.extend(["--registry", "/subject/registry.yaml"])
    for path in spec.runtime_paths:
        copy_formal_dependency(copier, _FRAMEWORK, path, runtime / "scion")
    copier.copy(_FRAMEWORK / "observation", "bootstrap.py", runtime)
    copier.copy(_FRAMEWORK / "runtime", "formal_entry.py", runtime)
    namespace(runtime)
    _write(runtime / "arguments.json", {"args": args, "surface": surface})
    return files


def _decode(run: SandboxResult, elapsed_ms: int) -> RunResult:
    if run.reason_code == "USER_INTERRUPTED":
        raise KeyboardInterrupt
    if not run.started or run.reason_code in (
        "INTERNAL_ERROR",
        "ISOLATION_UNAVAILABLE",
    ):
        raise FormalIsolationError("FORMAL_ISOLATION_UNAVAILABLE")
    error, output = None, None
    stderr = _inline_stream(run.stderr.decode(errors="replace"))
    if run.reason_code in ("CPU_LIMIT", "WALL_LIMIT"):
        error = "timeout"
    elif run.reason_code != "COMPLETED" or run.returncode != 0:
        error = "oom" if "MemoryError" in stderr else "crash"
    else:
        try:
            output = _parse_solver_output(json.loads(run.result.decode("utf-8")))
        except (ValueError, TypeError, RecursionError):
            error = "crash"
            stderr += "\nInvalid solver output"
    return RunResult(
        success=error is None,
        exit_code=run.returncode if run.returncode is not None else -1,
        stdout=_inline_stream(run.stdout.decode(errors="replace")),
        stderr=stderr,
        elapsed_ms=elapsed_ms,
        output=output,
        error_category=error,
    )


class IsolatedSolverRunner:
    """Explicitly isolated path for both Verification and Protocol."""

    isolate_formal = True

    def __init__(
        self,
        adapter,
        records: Path,
        *,
        limits=None,
        data_roots=(),
        timeout_guard_sec=_SOLVER_WALL_CLOCK_GRACE_SEC,
    ):
        declare = getattr(adapter, "formal_solver_spec", None)
        self.spec = declare() if callable(declare) else None
        if not isinstance(self.spec, FormalSolverSpec):
            raise FormalIsolationError("FORMAL_SPEC_UNAVAILABLE")
        self.records = Path(records).absolute()
        self.limits = limits or ResourceLimits()
        self.guard = min(_SOLVER_WALL_CLOCK_GRACE_SEC, timeout_guard_sec)
        self._roots = tuple(Path(p).expanduser().absolute() for p in data_roots if p)
        self._callback = None
        self._lock = threading.RLock()
        self._active = set()
        self._cancelled = set()
        self._count = 0

    @property
    def data_roots(self):
        return self._roots

    def set_progress_callback(self, callback):
        self._callback = callback

    def _progress(self, **fields):
        if self._callback is not None:
            try:
                self._callback(**fields)
            except Exception:  # noqa: BLE001 - callbacks never decide outcomes
                logging.getLogger(__name__).warning("Formal progress callback failed")

    def register_child(self, pid):
        with self._lock:
            self._active.add(pid)

    def unregister_child(self, pid):
        with self._lock:
            self._active.discard(pid)
            cancelled = pid in self._cancelled
            self._cancelled.discard(pid)
            return cancelled

    def terminate_active_processes(self, *, reason="shutdown"):
        with self._lock:
            for pid in self._active:
                self._cancelled.add(pid)
                ObservationSandbox._kill(pid)
            return len(self._active)

    def _allocate(self):
        with self._lock:
            self._count += 1
            self.records.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = self.records / f"execution-{self._count:06}"
            path.mkdir(mode=0o700)
            return path

    def run_solver(
        self,
        workdir,
        instance_path,
        seed,
        time_limit_sec,
        registry_path,
        selected_surface=None,
    ):
        start = time.monotonic()
        try:
            record = self._allocate()
        except OSError as exc:
            raise FormalIsolationError("FORMAL_STORAGE_UNAVAILABLE") from exc
        surface = str(selected_surface or "").strip() or None
        workspace = Path(workdir).absolute()
        case = Path(instance_path)
        if not case.is_absolute():
            case = workspace / case
        status = {"started": False, "status": "interrupted"}
        try:
            _write(
                record / "request.json",
                {
                    "workspace": str(workspace),
                    "instance": str(case),
                    "seed": seed,
                    "time_limit_sec": time_limit_sec,
                    "registry": str(registry_path),
                    "selected_surface": surface,
                },
            )
            require_formal_file(case, roots=(workspace, *self._roots))
            with tempfile.TemporaryDirectory(prefix="scion-formal-") as tmp:
                folder = Path(tmp)
                files = _stage(
                    self.spec,
                    workspace,
                    case,
                    registry_path,
                    folder,
                    record,
                    surface,
                    seed,
                    time_limit_sec,
                )
                _write(record / "files.json", files)
                result = self._execute(
                    folder, start, status, seed, time_limit_sec, surface, instance_path
                )
            status.update(
                status="completed" if result.success else "solver_failure",
                error_category=result.error_category,
            )
            return result
        except FormalIsolationError as exc:
            status.update(status="blocked_infra", reason=exc.code)
            raise
        except (ObservationError, OSError, ValueError) as exc:
            status.update(status="blocked_infra", reason="FORMAL_STAGING_OR_IO_FAILED")
            raise FormalIsolationError(status["reason"]) from exc
        finally:
            status["total_wall_seconds"] = time.monotonic() - start
            try:
                _write(record / "result.json", status)
            except OSError as exc:
                raise FormalIsolationError("FORMAL_STORAGE_UNAVAILABLE") from exc

    def _execute(self, folder, start, status, seed, seconds, surface, case):
        timeout = min(self.limits.timeout_sec, max(1, int(seconds)) + self.guard)
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise FormalIsolationError("FORMAL_PREPARATION_TIMEOUT")
        limits = RunLimits(
            remaining, timeout + 10, self.limits.memory_mb * _MIB, 16 * _MIB, 32 * _MIB
        )
        status["limits"] = asdict(limits)
        progress = {"case": case, "seed": seed, "selected_surface": surface}
        cancelled = False

        def started(pid):
            # Dispatch is known. Entry into the solver is unknown until the notice.
            status.update(dispatched=True, started=None)
            self.register_child(pid)
            self._progress(
                **progress,
                child_pid=pid,
                child_phase="solver_subprocess",
                child_exit_code=None,
                child_elapsed_ms=None,
            )

        def finished(pid):
            nonlocal cancelled
            cancelled = self.unregister_child(pid)

        sandbox = ObservationSandbox(
            on_start=started,
            on_finish=finished,
            file_descriptors=min(64, self.limits.max_file_descriptors),
        )
        run = sandbox.run(
            subject=folder / "subject",
            runtime=folder / "runtime",
            inputs=folder / "inputs",
            module="formal_entry",
            mode="subject",
            limits=limits,
            dependencies=self.spec.dependencies,
        )
        elapsed = int((time.monotonic() - start) * 1000)
        self._progress(
            **progress,
            child_pid=None,
            child_phase="solver_subprocess_complete",
            child_exit_code=run.returncode,
            child_elapsed_ms=elapsed,
        )
        status.update(
            started=run.started,
            reason_code=run.reason_code,
            returncode=run.returncode,
            cpu_seconds=run.cpu_seconds,
            wall_seconds=run.wall_seconds,
            peak_memory_bytes=run.peak_memory_bytes,
            captured_bytes=run.captured_bytes,
        )
        if cancelled:
            raise FormalIsolationError("FORMAL_EXECUTION_CANCELLED")
        return _decode(run, elapsed)
