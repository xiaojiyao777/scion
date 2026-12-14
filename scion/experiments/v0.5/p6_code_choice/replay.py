"""D5. Render frozen request inputs only. No provider, proposal, observation or solver calls."""

import json
import os
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from scion.core.code_research_limits import load_code_research_limits
from scion.core.research_lifecycle import validate_investigation
from scion.core.resource_envelope import ResourceEnvelope
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.observation.controller import PublicResearchController
from scion.observation.material_prompt import HEADER
from scion.observation.service import ObservationService
from scion.observation.session import PublicResearchSession
from scion.proposal import code_research_session as code
from scion.proposal import hypothesis_research_session as hypothesis
from scion.proposal.schemas import bind_hypothesis_tool_to_context
from tools.p6_material_reuse import encode, load, require

BASE = Path("/home/clawd/research/scion-experiments")
STUDY = BASE / "v05-p6-handoff-sol62-20261214"
OUTPUT = BASE / "v05-p6-code-choice-offline-20261214" / "replay.json"
MODES = {
    "default": (False, False),
    "guidance": (True, False),
    "abandon": (False, True),
    "both": (True, True),
}
EXPECTED = {"slot-01": (16, 6), "slot-02": (42, 8), "slot-03": (64, 9), "slot-04": (64, 10)}
# Independent allowlist. Even an extra explanation or a new public field must fail.
GUIDANCE = (
    "A successful ready submits this revision immediately. Development checks and "
    "a valid observation status alone do not show improvement. You can compare the "
    "current draft with a measured base or a checkable H handoff on the same input, "
    "seed and solver budget. read_research can retrieve checker results. An optional "
    "note can explain which baseline, revision and results informed your choice, "
    "what changed your view and what remains uncertain. "
)
ABANDON = (
    "You may abandon with a reason now. This ends only this attempt without a code submission. "
)
ACTION = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "reason"],
    "properties": {
        "action": {"type": "string", "enum": ["abandon"]},
        "reason": {"type": "string", "minLength": 1, "maxLength": 2000},
    },
}


def configurations(raw, question, limits):
    configs = {}
    for name, (guide, early) in MODES.items():
        values = (
            raw
            if name == "default"
            else {
                **raw,
                "code_evidence_guidance": guide,
                "early_code_abandon": early,
            }
        )
        cfg = normalize_public_research(values)
        require(
            (cfg.code_evidence_guidance, cfg.early_code_abandon) == (guide, early), "flag binding"
        )
        validate_investigation(
            run_intent="investigation",
            formal_stage_limit=1,
            public_research=cfg,
            research_input={"current_question": question, "observations": []},
            code_research_limits=limits,
            resource_envelope=ResourceEnvelope(144, 3600, 0, True),
        )
        configs[name] = cfg
    return configs


class FrozenUsage:
    """Only the arithmetic for reservations is live. The usage samples come from each trace."""

    reservation_bounds = ObservationService.reservation_bounds
    _reserved = ObservationService._reserved
    stopped = False

    def __init__(self, public, budget):
        self.spec = SimpleNamespace(
            input_description=public["input_description"],
            args_description=public["args_description"],
        )
        self.budget = budget
        self.session_actions = budget.max_actions_per_session - public["remaining_actions"]
        self.usage = dict(public["usage"])
        stored = self.usage.pop("stored_bytes")
        self.materials = SimpleNamespace(used_bytes=lambda: stored)


def session(ctx, cfg):
    public = ctx["public_observation"]
    svc = FrozenUsage(public, cfg.budget)
    controller = PublicResearchController(
        service=svc, problem_spec=None, split_manifest=None, source_roots=()
    )
    controller.continuity = object() if cfg.research_materials_enabled else None
    controller.observation_enabled = cfg.public_observation_enabled
    controller.link_research_notes = cfg.link_research_notes
    controller.group_source_rows = cfg.group_source_rows
    controller.code_evidence_guidance = cfg.code_evidence_guidance
    controller.early_code_abandon = cfg.early_code_abandon
    # Do not open an actual session or publish an index. Supply only what the trace exposed.
    s = PublicResearchSession(
        controller,
        phase=public["phase"],
        source_root=None,
        initial_source=True,
        approved_hypothesis=ctx.get("approved_hypothesis"),
        handoff=None,
    )
    s.entries = deepcopy(ctx["research_material_index"])
    index = {entry["ref"]: entry for entry in s.entries}
    s.handoff_entries = [index[ref] for ref in ctx.get("research_handoff", [])]
    s.results = deepcopy(public["tool_results"])
    s.research_context = lambda: deepcopy(public["research_run"])
    return s


def unaugmented(trace, limits):
    ctx = {
        k: v
        for k, v in trace["structured_context"].items()
        if k not in {"public_observation", "research_material_index", "research_handoff"}
    }
    if trace["request_kind"] == "code_research_turn":
        # The ordinary Code prompt is a literal inside run(). Keep the recorded prefix
        # as input instead of entering a real Code loop or dispatching a turn.
        prefix, marker, _ = trace["user_prompt"].partition(
            "\nInvestigate the continuing algorithm question;"
        )
        require(marker, "missing ordinary C prompt")
        return code._research_snapshot(
            ctx, provider_tool=code.bind_code_research_turn_tool(limits), user_prompt=prefix
        )
    state = ctx["hypothesis_research"]
    require(
        not state["history_index"]
        and not state["visible_history"]
        and not state["failure_frontier"]["refs"]
        and limits.max_hypothesis_candidates == 1,
        "only first-attempt H context supported",
    )
    bound, loci = bind_hypothesis_tool_to_context(ctx)
    visible = {entry["ref"] for entry in state["visible_sources"]}
    tool = hypothesis.bind_hypothesis_research_turn_tool(
        bound,
        visible_refs=visible,
        visible_source_refs=visible,
        visible_history_refs=set(),
        source_refs=[r["ref"] for r in state["source_index"] if r["available"]],
        history_refs=(),
    )
    return hypothesis._research_snapshot(ctx, tool=tool, allowed_loci=loci, investigation=True)


def verify(snapshot, original, *, guide, early):
    """Compare exact prompts and schema encodings, including numeric types and key order."""
    prompt = original["user_prompt"]
    schema = original["tool_schema"]
    before, marker, after = prompt.rpartition(HEADER)
    require(marker, "missing public section")
    if early:
        schema = deepcopy(schema)
        schema["oneOf"].append(ACTION)
    text = (GUIDANCE if guide else "") + (ABANDON if early else "")
    require(
        snapshot.user_prompt == before + text + marker + after,
        "unexpected user text or public data",
    )
    require(encode(snapshot.system_blocks) == encode(original["system_blocks"]), "system drift")
    require(
        encode(snapshot.structured_context) == encode(original["structured_context"]),
        "context drift",
    )
    tool = snapshot.provider_tool
    require(
        tool["name"] == original["tool_name"] and encode(tool["input_schema"]) == encode(schema),
        "tool drift",
    )
    return {
        "extra_prompt_bytes": len(text.encode()),
        "extra_schema_bytes": len(encode(schema)) - len(encode(original["tool_schema"])),
    }


def final_control(ctx, configs):
    """A synthetic final-choice projection. None of these real sessions reached that turn."""
    plain = {k: ctx[k] for k in ("code_research", "editable_source_context", "approved_hypothesis")}
    base = code._research_snapshot(
        plain, provider_tool=code.CODE_RESEARCH_FINALIZE_TOOL, user_prompt="Final choice control."
    )
    old = session(ctx, configs["default"])._augment(base, actions=False)
    require(
        old.provider_tool == code.CODE_RESEARCH_FINALIZE_TOOL
        and GUIDANCE not in old.user_prompt
        and ABANDON not in old.user_prompt,
        "unexpected final options",
    )
    for cfg in configs.values():
        require(old == session(ctx, cfg)._augment(base, actions=False), "terminal changed")


def replay_slot(row, disposition, raw, limits):
    ref = row["run_ref"]
    campaign = STUDY / "runs" / ref
    native = load(campaign / "campaign_summary.json")
    paths = sorted((campaign / "llm_traces").glob("*.json"))
    counts = EXPECTED[ref]
    require(
        row["campaign_dir"] == str(campaign)
        and disposition["run_ref"] == ref
        and native["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == disposition["costs"]["physical_calls"]
        == sum(counts)
        == len(paths)
        and [str(p) for p in paths] == disposition["trace_refs"],
        "incomplete coverage",
    )
    configs = configurations(raw, row["question"], limits)
    deltas = {name: Counter() for name in MODES}
    for i, path in enumerate(paths):
        require(path.resolve(strict=True) == path, "unexpected path")
        trace = load(path)
        is_code = i >= counts[0]
        phase = "code" if is_code else "hypothesis"
        ctx = trace["structured_context"]
        public = ctx["public_observation"]
        run = public["research_run"]
        tag = f"{ref} T{i + 1:03}"
        require(
            trace["request_kind"] == phase + "_research_turn"
            and public["phase"] == phase
            and trace["model"] == "gpt-6.2-sol"
            and trace["ok"]
            and run["current_question"] == row["question"]
            and run["run_intent"] == "investigation"
            and run["formal_stage_limit"] == 1
            and run["formal_submission_allowed"]
            and run["provider_calls"]["budget_admitted"] == i,
            tag,
        )
        base = unaugmented(trace, limits)
        for name, (guide, early) in MODES.items():
            snapshot = session(ctx, configs[name])._augment(base)
            try:
                delta = verify(snapshot, trace, guide=is_code and guide, early=is_code and early)
            except ValueError as exc:
                raise ValueError(f"{tag} {name}: {exc}") from exc
            deltas[name].update(delta)
            deltas[name]["changed_requests"] += int(any(delta.values()))
            deltas[name]["changed_h"] += int(not is_code and any(delta.values()))
        if i == len(paths) - 1:
            final_control(ctx, configs)
    return {"h": counts[0], "c": counts[1], "modes": deltas}


def report():
    directory = STUDY / "operator/execution"
    terminal = load(directory / "batch-terminal.json")
    require(
        terminal["stop_reason"] is None
        and terminal["started"] == 4
        and terminal["admitted_dispatch_accounting_upper_bound"] == 219
        and not (directory / "active-slot.json").exists(),
        "unexpected terminal",
    )
    rows = load(STUDY / "run-plan.json")["sequential_runs"]
    require([r["run_ref"] for r in rows] == list(EXPECTED), "wrong allocation")
    dispositions = load(directory / "results.json")["dispositions"]
    raw = load(STUDY / "inputs/grouped.json")
    limits = load_code_research_limits(STUDY / "inputs/limits.json")
    slots = {
        r["run_ref"]: replay_slot(r, d, raw, limits)
        for r, d in zip(rows, dispositions, strict=True)
    }
    modes = {
        name: {
            k: sum(row["modes"][name][k] for row in slots.values())
            for k in ("extra_prompt_bytes", "extra_schema_bytes", "changed_requests", "changed_h")
        }
        for name in MODES
    }
    return {
        "status": "passed",
        "source": str(STUDY),
        "h": 186,
        "c": 33,
        "synthetic_final_controls": 4,
        "dispatches": 0,
        "subject_runs": 0,
        "formal_stages": 0,
        "modes": modes,
        "slots": slots,
        "scope": "Recorded inputs, usage and pre-public C prefix. Re-rendered system, schema, "
        "structured context and public prompt. Schema cost uses compact ASCII JSON. "
        "Tool descriptions absent from original traces. No behavioral or token inference.",
    }


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] == ["check"], "usage: replay.py check")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = report()
    except (ValueError, KeyError, TypeError, OSError, AssertionError, PublicResearchStop) as err:
        for n in range(1, 1000):
            path = OUTPUT.with_name(f"replay-error-{n:03}.txt")
            if not path.exists():
                with path.open("x") as stream:
                    print(type(err).__name__, str(err)[:300], file=stream)
                break
        raise
    if OUTPUT.exists():
        require(load(OUTPUT) == data, "stored replay differs")
    else:
        with OUTPUT.open("x") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(data["modes"])
