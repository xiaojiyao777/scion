"""Offline H previews and read-only visibility checks for the eight P6 allocations."""

import json
import sys
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

from scion.observation import research_set
from scion.observation.config import load_public_research
from scion.observation.material_prompt import HEADER, render_public_data
from scion.observation.session import ACTIONS, action_schemas
from scion.proposal.code_research_session import CODE_RESEARCH_FINALIZE_TOOL
from scion.proposal.context_snapshot import validate_public_research_projection
from tools.p6_material_reuse import encode, require
from tools.p6_order_question import order_research_input
from tools.p6_shared_proxy import guarded_options

STUDIES = Path(__file__).resolve().parents[1]
sys.path.extend(str(p) for p in (STUDIES, STUDIES / "p6_handoff", STUDIES / "p6_focus_live"))
from p6_code_choice.replay import ABANDON, ACTION, GUIDANCE
from p6_focus_live import exercise
from p6_inquiry.replay_index import expand

H, C, FINAL = "hypothesis_research_turn", "code_research_turn", "code_research_finalize"
CHECKER = (
    "On subject_run, optional read_checker=true reads the first page of this run's valid "
    "checker.result for one more public action (up to 4096 bytes and max_read_bytes). "
    "A complete page also shows the original text. "
)


def _config(row):
    opts = guarded_options(row["argv"])
    cfg = load_public_research(Path(opts["--public-research"]))
    arm, budget = row["arm"], row["budget"]
    require(
        arm in {"A", "B", "C", "D"}
        and row["imported"] is (arm in {"C", "D"})
        and cfg.public_observation_enabled
        and cfg.research_materials_enabled
        and cfg.group_source_rows
        and cfg.link_research_notes
        and cfg.code_evidence_guidance
        and cfg.early_code_abandon
        and cfg.bounded_subject_diagnostics
        and not cfg.script_readback
        and cfg.checker_readback is (arm != "A")
        and cfg.read_research_set is (arm == "D"),
        "wrong treatment",
    )
    b = cfg.budget
    require(
        opts["--run-intent"] == "investigation"
        and opts["--formal-stage-limit"] == str(budget["formal_evaluated_rounds"]) == "1"
        and opts["--provider-call-cap"] == str(budget["physical_calls"])
        and opts["--outer-hardwall-sec"] == str(budget["outer_wall_seconds"])
        and b.total_wall_seconds == budget["public_wall_seconds"]
        and b.total_cpu_seconds == budget["public_cpu_seconds"]
        and b.max_storage_bytes == budget["public_storage_bytes"]
        and b.max_subject_runs == budget["public_subject_runs"]
        and b.max_analysis_runs == budget["public_analysis_runs"]
        and b.max_checker_runs == budget["public_checker_runs"],
        "budget drift",
    )
    return cfg


def _code_index(entries, handoff):
    require(
        [e["ref"] for e in entries if e["phase"] == "hypothesis"] == handoff,
        "unexpected H material in C",
    )
    for entry in entries:
        ref = entry["ref"]
        require(
            "origin_scope" not in entry
            and not entry.get("reference_origins")
            and not ref.startswith("continuity/")
            and (ref.startswith("handoff-") == (ref in handoff))
            and (entry["phase"] != "public" or ref == exercise.focus.LOCAL)
            and (
                ref not in handoff
                or (
                    entry["kind"] != "source" and not entry["origin_ref"].startswith("continuity/")
                )
            ),
            "C history access",
        )


def options(row, kind, text, schema, context):
    """Check the rendered data and tool options of any actual H, C or final C turn."""
    cfg = _config(row)
    require(kind in {H, C, FINAL, "finalize_code_research"}, "unknown request")
    phase = "hypothesis" if kind == H else "code"
    regular, pages = kind in {H, C}, kind == H and cfg.read_research_set
    validate_public_research_projection(context, phase=phase)
    public, entries = context["public_observation"], context["research_material_index"]
    run = public["research_run"]
    require(
        public["materials_enabled"]
        and public["observation_enabled"]
        and public["limits"] == asdict(cfg.budget)
        and run["current_question"] == row["question"]
        and run["run_intent"] == "investigation"
        and run["formal_stage_limit"] == 1
        and run["formal_stages_used"] == 0
        and run["formal_submission_allowed"]
        and run["provider_calls"]["cap"] == row["budget"]["physical_calls"]
        and "research_material_navigation" not in context,
        "research scope",
    )
    data = {"public_observation": public, "research_material_index": entries}
    if phase == "code":
        _code_index(entries, context["research_handoff"])
        data["research_handoff"] = context["research_handoff"]
    else:
        require(
            any(e.get("origin_scope", "").startswith("import-") for e in entries)
            == row["imported"],
            "H import access",
        )
    if pages:
        data["research_material_navigation"] = research_set.navigation(entries)
    # Navigation is derived user data. Verify the rendered suffix, then independently
    # expand the grouped rows back into the exact, ungrouped public projection.
    rendering = render_public_data(data, group_source_rows=True)
    require(text.endswith(rendering), "public rendering")
    shown = json.loads(text.rpartition(HEADER)[2])
    require(encode(expand(shown["research_material_index"])) == encode(entries), "grouped index")
    prefix = text.removesuffix(rendering)
    require(
        HEADER not in prefix
        and prefix.count(CHECKER)
        == prefix.count("read_checker")
        == int(regular and cfg.checker_readback)
        and "read_script" not in prefix
        and prefix.count("diagnostics.transport") == int(regular)
        and prefix.count(research_set.GUIDE)
        == prefix.count("research_material_navigation")
        == int(pages)
        and prefix.count(GUIDANCE) == prefix.count(ABANDON) == int(kind == C),
        "tool guidance",
    )
    if not regular:
        require(schema == CODE_RESEARCH_FINALIZE_TOOL["input_schema"], "final C options")
        return prefix
    actions = schema["oneOf"]
    public_actions = [
        a for a in actions if a["properties"]["action"]["enum"][0] in ACTIONS | {"abandon"}
    ]
    expected = [research_set.read_schema(cfg.budget)] if pages else []
    expected.extend(
        action_schemas(
            phase,
            max_links=cfg.budget.max_collection_items if kind == H else None,
            checker_readback=cfg.checker_readback,
        )
    )
    if kind == C:
        expected.append(ACTION)
    require(encode(public_actions) == encode(expected), "public action schema")
    return prefix


def _assignment(h, row):
    key = row["pair"]
    case = h.cases()[key]
    opts = guarded_options(row["argv"])
    prior = h.library(key) if row["imported"] else None
    require(
        case["seed"] == 29
        and case["public_args"] == h.ARGS[key]
        and case["problem"] == row["problem"]
        and case["question"] == row["question"]
        and h.read(Path(opts["--research-input"]))
        == {"current_question": case["question"], "observations": []}
        and opts["--source-tree"] == str(h.fixture(key) / "tree")
        and opts.get("--research-materials")
        == row.get("previous_library")
        == (str(prior) if prior else None)
        and row["budget"] == h.BUDGET,
        "unassigned question, input or history",
    )
    if prior:
        require(h.files(prior) == h.files(h.original(key)), "predecessor drift")
    return case, prior


def _view(h, row, case, prior, public, snapshot):
    view = deepcopy(snapshot)
    ctx, tool = view["context"], view["tool"]
    require(h.read(public / "configuration.json") == asdict(_config(row)), "runtime flags")
    view["prompt"] = options(row, H, view["prompt"], tool, ctx)
    pub = ctx["public_observation"]
    run = pub["research_run"]
    state = ctx["hypothesis_research"]
    question = {"current_question": case["question"]}
    canonical = exercise.focus.CANONICAL
    (block,) = [s["text"] for s in view["system"] if s["text"].startswith(canonical)]
    actions = {a["properties"]["action"]["enum"][0] for a in tool["oneOf"]}
    require(
        state["turn_index"] == 0
        and not state["history_index"]
        and not state["visible_history"]
        and not pub["tool_results"]
        and not run["provider_calls"]["budget_admitted"]
        and pub["remaining_actions"] == pub["limits"]["max_actions_per_session"]
        and ctx["research_question"]
        == json.loads(block.removeprefix(canonical))["research_question"]
        == question
        and {"read_source", "observe", "read_research", "write_research", "conclude_research"}
        <= actions
        and "finalize_hypothesis" not in actions
        and "handoff_refs" not in encode(tool),
        "unexpected initial H request",
    )
    declaration = order_research_input(
        case["unaddressed"],
        ref=h.LOCAL,
        expected=(h.OFFLINE / row["pair"] / "input.json").read_bytes(),
        public=public,
        context=ctx,
    )
    entries = ctx["research_material_index"]
    inputs = exercise.focus.targets(entries, public, case["instance"])
    require(
        declaration == dict(question, observations=[])
        and len(inputs) == 1 + int(row["imported"])
        and sum(i["matches_current"] for i in inputs) == 1,
        "wrong or ambiguous order",
    )
    imported = exercise.verify_import(public, entries, prior)
    sources = exercise.verify_local(
        public, entries, h.files(h.fixture(row["pair"]) / "tree"), imported
    )
    # Only the clock and bytes already used by setup vary across native launches.
    for key in ("wall_seconds", "cpu_seconds", "stored_bytes"):
        pub["usage"].pop(key)
    run.pop("outer_wall_remaining_sec")
    return encode(view), {
        "pair": row["pair"],
        "arm": row["arm"],
        "prior_entries": imported,
        "sources": sources,
        "inputs": inputs,
        "prompt_bytes": len(snapshot["prompt"].encode()),
    }


def inspect(row, actual=None, *, h=None):
    """Check one preview and optionally the corresponding real first request, read only."""
    if h is None:
        import handoff_plan as h

    case, prior = _assignment(h, row)
    folder = h.PRIVATE / "exercise" / row["run_ref"]
    campaign = folder / "campaign"
    public = campaign / "public_research"
    status = h.read(campaign / "status.json")
    require(
        h.read(folder / "argv.json") == exercise.argv_for(row, campaign)
        and h.read(campaign / "research_input.json")
        == {"current_question": row["question"], "observations": []}
        and status["run_result"]["stop_reason"] == "research_concluded"
        and status["run_result"]["evaluated_rounds"]
        == status["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and not list(public.glob("observation-*"))
        and not list((campaign / "llm_traces").glob("*.json"))
        and not list((campaign / "metrics").glob("*.json"))
        and h.files(campaign / "champions/champion_v1") == h.files(h.fixture(row["pair"]) / "tree")
        and (public / "continuity/index.json").is_file()
        and not (public / "material_failure.json").exists(),
        "invalid preview",
    )
    first = h.read(folder / "first.json")
    require(first["tool"]["name"] == H, "wrong first tool")
    first["tool"] = first["tool"]["input_schema"]
    result = _view(h, row, case, prior, public, first)
    if actual is not None:
        require(actual["request_kind"] == actual["tool_name"] == H, "wrong actual first tool")
        trace = {
            "context": actual["structured_context"],
            "prompt": actual["user_prompt"],
            "system": actual["system_blocks"],
            "tool": actual["tool_schema"],
        }
        seen, _ = _view(h, row, case, prior, Path(row["campaign_dir"]) / "public_research", trace)
        require(seen == result[0], "actual first request differs")
    return result


def _pairwise(views):
    """Remove exactly one assigned change at a time. C and D retain the entire index."""
    b = json.loads(views["B"])
    b["prompt"] = b["prompt"].replace(CHECKER, "")
    for option in b["tool"]["oneOf"]:
        option["properties"].pop("read_checker", None)
    require(encode(b) == views["A"], "unassigned A/B difference")
    c = json.loads(views["C"])
    local = []
    for e in c["context"]["research_material_index"]:
        if e.get("origin_scope", "").startswith("import-"):
            continue
        if e["kind"] == "source":
            e["ref"] = e["ref"].replace(
                "continuity/files/set-000002/", "continuity/files/set-000001/"
            )
        local.append(e)
    c["context"]["research_material_index"] = local
    require(encode(c) == views["B"], "unassigned B/C difference")
    d = json.loads(views["D"])
    d["prompt"] = d["prompt"].replace(research_set.GUIDE, "")
    d["tool"]["oneOf"] = [s for s in d["tool"]["oneOf"] if "pages" not in s["properties"]]
    require(encode(d) == views["C"], "unassigned C/D difference")


def audit_visibility(h, plan):
    pairs = {key: {} for key in h.cases()}
    rows = {}
    require(set(pairs) == {"cv", "wh"}, "wrong pair allocation")
    for row in plan["sequential_runs"]:
        pair, arm, ref = row["pair"], row["arm"], row["run_ref"]
        require(
            ref not in rows and pair in pairs and arm not in pairs[pair], "duplicate allocation"
        )
        pairs[pair][arm], rows[ref] = inspect(row, h=h)
    for views in pairs.values():
        require(set(views) == set("ABCD"), "incomplete allocation")
        _pairwise(views)
    return {
        "rows": rows,
        "render_match": True,
        "provider_calls": 0,
        "formal_stages": 0,
        "observations": 0,
    }


def preview(h, plan):
    """Exercise real CLI rendering with a single scripted conclusion and no provider."""
    require(
        __debug__ and Path(sys.modules["scion.cli.main"].__file__).is_relative_to(h.SOURCE),
        "wrong source",
    )
    home = h.PRIVATE / "exercise"
    home.mkdir()
    for row in plan["sequential_runs"]:
        _config(row)
        _assignment(h, row)
        exercise.run(row, home / row["run_ref"])
    report = audit_visibility(h, plan)
    h.save(home / "passed.json", report)
    return report
