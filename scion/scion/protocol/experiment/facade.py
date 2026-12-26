from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from scion.config.problem import ProtocolConfig
from scion.core.models import CanaryResult, ExperimentStage, ProtocolResult
from scion.runtime.runner import Runner

from .selection import (
    CasePathResolution,
    SeedLedger,
    SplitManager,
    resolve_case_path_details,
    select_cases,
    select_seeds,
    validate_case_path_resolution,
)

if TYPE_CHECKING:
    from .types import PairedExecutionSpec

logger = logging.getLogger(__name__)


class ExperimentProtocol:
    def __init__(
        self,
        protocol_config: ProtocolConfig,
        split_manager: SplitManager,
        seed_ledger: SeedLedger,
        runner: Runner,
        time_limit_sec: int = 300,
        metrics_dir: str = "/tmp/scion_metrics",
        *,
        adapter: Any,
    ) -> None:
        problem_spec, metric_specs, objective_policy = _adapter_problem_semantics(
            adapter
        )
        self.config = protocol_config.with_problem_measurement(problem_spec)
        self.split_manager = split_manager
        self.seed_ledger = seed_ledger
        self.runner = runner
        self.time_limit_sec = time_limit_sec
        self.metrics_dir = metrics_dir
        self._metric_specs = metric_specs
        self._objective_policy = objective_policy
        self._problem_spec = problem_spec
        self._problem_adapter = adapter
        self._strict_case_paths = True
        self._progress_callback: Callable[..., None] | None = None

    def set_problem_adapter(self, adapter: Any) -> None:
        """Bind Protocol to the campaign's adapter-owned problem definition."""

        problem_spec, metric_specs, objective_policy = _adapter_problem_semantics(
            adapter
        )
        config = self.config.with_problem_measurement(problem_spec)

        # Replace the complete problem-owned semantic bundle before validating
        # it.  A failed bind therefore cannot leave metrics or policy from the
        # previous problem paired with the new adapter.
        self._problem_adapter = adapter
        self._problem_spec = problem_spec
        self._metric_specs = metric_specs
        self._objective_policy = objective_policy
        self.config = config

    def set_progress_callback(self, callback: Callable[..., None] | None) -> None:
        """Register a lightweight progress hook for long validation/frozen runs."""
        self._progress_callback = callback
        runner_hook = getattr(self.runner, "set_progress_callback", None)
        if callable(runner_hook):
            try:
                runner_hook(self._emit_progress if callback is not None else None)
            except Exception:
                logger.debug(
                    "Runner progress callback registration failed", exc_info=True
                )

    def _emit_progress(self, **payload: object) -> None:
        if self._progress_callback is None:
            return
        try:
            self._progress_callback(**payload)
        except Exception:
            logger.debug("Experiment progress callback failed", exc_info=True)

    def _compare_objectives(
        self,
        candidate_objective: dict,
        champion_objective: dict,
    ) -> tuple:
        """Return (comparison_str, ObjectiveComparison)."""
        if getattr(self._objective_policy, "mode", None) == "weighted_sum":
            from scion.problem.objectives import compare_weighted_sum

            result = compare_weighted_sum(
                self._metric_specs,
                candidate_objective,
                champion_objective,
            )
        else:
            from scion.problem.objectives import compare_lexicographic

            result = compare_lexicographic(
                self._metric_specs,
                candidate_objective,
                champion_objective,
            )
        return result.outcome, result

    def _compute_delta(
        self,
        candidate_objective: dict,
        champion_objective: dict,
    ) -> float:
        if getattr(self._objective_policy, "mode", None) == "weighted_sum":
            from scion.problem.objectives import compare_weighted_sum

            result = compare_weighted_sum(
                self._metric_specs,
                candidate_objective,
                champion_objective,
            )
        else:
            from scion.problem.objectives import compare_lexicographic

            result = compare_lexicographic(
                self._metric_specs,
                candidate_objective,
                champion_objective,
            )
        return result.scalar_delta

    @property
    def objective_semantics(self) -> str:
        mode = getattr(self._objective_policy, "mode", None) or "lexicographic"
        return f"declared_objectives_{mode}"

    @property
    def problem_spec(self) -> Any | None:
        return self._problem_spec

    def run_canary(
        self,
        candidate_ws: str,
        champion_ws: str,
        *,
        selected_surface: str | None = None,
        require_complete_pairs: bool = False,
    ) -> CanaryResult:
        from .canary import run_canary

        return run_canary(
            self,
            candidate_ws,
            champion_ws,
            selected_surface=selected_surface,
            require_complete_pairs=require_complete_pairs,
        )

    def _select_cases(
        self,
        stage: ExperimentStage,
        hypothesis_action: str,
        expand_round: int,
    ) -> list[str]:
        return select_cases(
            config=self.config,
            split_manager=self.split_manager,
            stage=stage,
            hypothesis_action=hypothesis_action,
            expand_round=expand_round,
        )

    def _select_seeds(
        self,
        stage: ExperimentStage,
        *,
        expanded: bool = False,
    ) -> list[int]:
        return select_seeds(
            config=self.config,
            seed_ledger=self.seed_ledger,
            stage=stage,
            expanded=expanded,
        )

    def resolve_time_limit_sec(
        self,
        *,
        stage: ExperimentStage | str,
        case_path: str,
    ) -> int:
        stage_key = str(getattr(stage, "value", stage) or "").strip().lower()
        config = getattr(getattr(self.config, "runtime", None), "time_limits", None)
        if config is None:
            return max(1, int(self.time_limit_sec))
        return config.resolve(
            stage=stage_key,
            case_path=case_path,
            fallback_time_limit_sec=self.time_limit_sec,
        )

    def time_limit_policy_summary(
        self,
        *,
        stage: ExperimentStage | str,
        cases: Sequence[str],
    ) -> dict[str, Any]:
        stage_key = str(getattr(stage, "value", stage) or "").strip().lower()
        config = getattr(getattr(self.config, "runtime", None), "time_limits", None)
        if config is None:
            limit = max(1, int(self.time_limit_sec))
            return {
                "stage": stage_key,
                "fallback_time_limit_sec": limit,
                "resolved_min_sec": limit,
                "resolved_max_sec": limit,
                "resolved_unique_sec": [limit],
                "rules": [],
            }
        return config.summary(
            stage=stage_key,
            cases=tuple(cases),
            fallback_time_limit_sec=self.time_limit_sec,
        )

    def _resolve_case_path(self, instance_path: str, *, workspace: str) -> str:
        return self._resolve_case_path_status(
            instance_path,
            workspace=workspace,
        ).resolved

    def _resolve_case_path_status(
        self,
        instance_path: str,
        *,
        workspace: str,
    ) -> CasePathResolution:
        if getattr(self.runner, "isolate_formal", False) is True:
            from scion.runtime.formal import resolve_formal_input

            resolve_formal_input(
                instance_path, workspace=workspace,
                data_roots=self.split_manager.safe_data_roots(),
            )
        resolution = resolve_case_path_details(
            instance_path,
            workspace=workspace,
            safe_data_roots=self.split_manager.safe_data_roots(),
        )
        validate_case_path_resolution(
            resolution,
            strict=self._strict_case_paths,
        )
        if not resolution.safe:
            logger.warning(
                "ExperimentProtocol accepted unsafe case path in non-strict mode: "
                "path=%r status=%s reason=%s",
                resolution.original,
                resolution.status,
                resolution.reason,
            )
        return resolution

    def run_experiment(
        self,
        stage: ExperimentStage,
        candidate_ws: str,
        champion_ws: str,
        hypothesis_action: str,
        expand: bool = False,
        expand_round: int = 1,
        selected_surface: str | None = None,
        *,
        paired_execution: PairedExecutionSpec | None = None,
        proposal_subject: Mapping[str, Any] | None = None,
    ) -> ProtocolResult:
        from .stages import run_experiment

        return run_experiment(
            self,
            stage,
            candidate_ws,
            champion_ws,
            hypothesis_action,
            expand=expand,
            expand_round=expand_round,
            selected_surface=selected_surface,
            paired_execution=paired_execution,
            proposal_subject=proposal_subject,
        )


__all__ = ["ExperimentProtocol"]


def _has_metric_specs(metric_specs: Sequence[Any] | None) -> bool:
    return metric_specs is not None and len(metric_specs) > 0


def _adapter_problem_semantics(adapter: Any) -> tuple[Any, tuple[Any, ...], Any]:
    """Return the complete problem-owned Protocol bundle from one adapter."""

    if adapter is None:
        raise TypeError("problem adapter is required")
    problem_spec = getattr(adapter, "spec", None)
    if problem_spec is None:
        raise TypeError("problem adapter must expose its problem spec")
    metric_specs = getattr(problem_spec, "objectives", None)
    if not _has_metric_specs(metric_specs):
        raise ValueError("metric_specs are required for ExperimentProtocol")
    objective_policy = getattr(problem_spec, "objective_policy", None)
    if objective_policy is None:
        raise ValueError("objective_policy is required for ExperimentProtocol")
    return problem_spec, tuple(metric_specs), objective_policy
