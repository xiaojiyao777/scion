"""Explicit public-research opt-in; no scientific budget defaults."""
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from scion.core.execution_outcome import ExecutionOutcome, ExecutionOutcomeRecord
from scion.observation.sandbox import RunLimits
from scion.observation.service import ObservationBudget
from scion.problem.public_input import decode_public_json


class PublicResearchStop(Exception):
    def __init__(self, reason_code, *, phase="setup"):
        outcome = {
            "PROPOSAL_LOCAL_LIMIT": ExecutionOutcome.RESEARCH_REJECTED,
            "GLOBAL_RESEARCH_LIMIT": ExecutionOutcome.RESOURCE_EXHAUSTED,
            "INITIAL_CONTEXT_LIMIT": ExecutionOutcome.RESOURCE_EXHAUSTED,
            "ISOLATION_UNAVAILABLE": ExecutionOutcome.BLOCKED_INFRA,
            "PUBLIC_CLOSURE_INVALID": ExecutionOutcome.BLOCKED_INFRA,
            "PERSISTENCE_ERROR": ExecutionOutcome.BLOCKED_INFRA,
            "USER_INTERRUPTED": ExecutionOutcome.INTERRUPTED,
            "EXTERNAL_STOP_REQUESTED": ExecutionOutcome.INTERRUPTED,
            "OUTER_HARDWALL_EXCEEDED": ExecutionOutcome.INTERRUPTED,
            "PROVIDER_CALL_CAP_EXHAUSTED": ExecutionOutcome.RESOURCE_EXHAUSTED,
        }.get(reason_code, ExecutionOutcome.NOT_EVALUATED)
        self.record = ExecutionOutcomeRecord(outcome, reason_code,
            provenance={"stage": "public_research", "phase": phase})
        super().__init__(reason_code)


TERMINAL_REASONS = frozenset({
    "PROPOSAL_LOCAL_LIMIT", "GLOBAL_RESEARCH_LIMIT", "INITIAL_CONTEXT_LIMIT",
    "ISOLATION_UNAVAILABLE", "PUBLIC_CLOSURE_INVALID", "PERSISTENCE_ERROR",
    "INTERNAL_ERROR", "USER_INTERRUPTED",
})


INQUIRY_OPTIONS = ("matched_observations", "public_abandon_note", "counterevidence_guidance")
READ_OPTIONS = ("note_readback", "handoff_readback")


@dataclass(frozen=True)
class PublicResearchConfig:
    public_observation_enabled: bool = False
    research_materials_enabled: bool = False
    budget: ObservationBudget | None = None
    link_research_notes: bool = False
    group_source_rows: bool = False
    code_evidence_guidance: bool = False
    early_code_abandon: bool = False
    bounded_subject_diagnostics: bool = False
    checker_readback: bool = False
    script_readback: bool = False
    read_research_set: bool = False
    matched_observations: bool = False
    public_abandon_note: bool = False
    counterevidence_guidance: bool = False
    note_readback: bool = False
    handoff_readback: bool = False
    paired_observations: bool = False
    compare_inputs: bool = False
    followup_input: str | None = None

    def __post_init__(self):
        if (any(type(getattr(self, f.name)) is not bool for f in fields(self)
                if f.name not in {"budget", "followup_input"})
                or (self.followup_input is not None
                    and (type(self.followup_input) is not str or not self.followup_input))
                or ((self.compare_inputs or self.followup_input is not None) and not self.public_observation_enabled)
                or (self.paired_observations and not (self.matched_observations and self.checker_readback))
                or (self.handoff_readback and not self.matched_observations)
                or ((self.code_evidence_guidance or self.early_code_abandon or self.note_readback
                     or self.matched_observations or self.counterevidence_guidance
                     or self.bounded_subject_diagnostics or self.checker_readback or self.script_readback)
                    and not self.public_observation_enabled)
                or ((self.link_research_notes or self.group_source_rows or self.read_research_set
                     or self.public_abandon_note)
                    and not self.research_materials_enabled)
                or ((self.public_observation_enabled or self.research_materials_enabled) and type(self.budget) is not ObservationBudget)
                or (not (self.public_observation_enabled or self.research_materials_enabled) and self.budget is not None)):
            raise PublicResearchStop("OBS_CONFIG_INVALID")

    def recorded_options(self):
        # The configuration file itself consumes storage and affects the next prompt.
        options = asdict(self)
        for key in (*READ_OPTIONS, "paired_observations", "compare_inputs", "followup_input"):
            if not options[key]:
                del options[key]
        if not any(options[k] for k in INQUIRY_OPTIONS):
            for key in INQUIRY_OPTIONS:
                del options[key]
        return options


def normalize_public_research(value):
    if value is None:
        return PublicResearchConfig()
    if type(value) is PublicResearchConfig:
        return value
    try:
        if type(value) is not dict:
            raise ValueError()
        required = set(value) - {
            "link_research_notes", "group_source_rows", "code_evidence_guidance", "early_code_abandon",
            "bounded_subject_diagnostics", "checker_readback", "script_readback",
            "read_research_set", "paired_observations", "compare_inputs", "followup_input",
            *INQUIRY_OPTIONS, *READ_OPTIONS,
        }
        if required not in (
            {"public_observation_enabled", "research_materials_enabled"},
            {"public_observation_enabled", "research_materials_enabled", "budget"},
        ):
            raise ValueError()
        kwargs = dict(value)
        if "budget" in kwargs:
            data = dict(kwargs["budget"])
            data["per_action"] = RunLimits(**data["per_action"])
            data["checker"] = RunLimits(**data["checker"])
            kwargs["budget"] = ObservationBudget(**data)
        return PublicResearchConfig(**kwargs)
    except (TypeError, ValueError, KeyError):
        raise PublicResearchStop("OBS_CONFIG_INVALID") from None


def load_public_research(path: Path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(65537)
        return normalize_public_research(decode_public_json(raw, max_bytes=65536,
            max_depth=8, max_collection_items=128))
    except (OSError, ValueError):
        raise PublicResearchStop("OBS_CONFIG_INVALID") from None
