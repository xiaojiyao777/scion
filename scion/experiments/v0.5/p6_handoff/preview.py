"""Offline, real H prompts and public projections. No real model or solution requests."""

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import handoff_plan as h
from p6_focus_live import exercise
from scion.observation.material_prompt import HEADER
from tools.p6_material_reuse import encode, require
from tools.p6_order_question import order_research_input

focus = exercise.focus
HOME = h.PRIVATE / "exercise"


def compare_view(snapshot, row, public):
    # Parse and reconstruct the real user data block before removing the treatment.
    view = deepcopy(snapshot)
    ctx, text = view["context"], row["question"]
    entries = focus.verify_prompt(view["prompt"], ctx, group_source_rows=True)
    capability = ctx["public_observation"]
    run = capability["research_run"]
    require(
        not capability["tool_results"]
        and capability["materials_enabled"]
        and capability["observation_enabled"]
        and run["run_intent"] == "investigation"
        and run["formal_stage_limit"] == 1
        and run["formal_stages_used"] == 0
        and run["formal_submission_allowed"]
        and run["current_question"] == text
        and ctx["hypothesis_research"]["turn_index"] == 0
        and ctx["research_question"] == {"current_question": text},
        "initial research state",
    )
    (block,) = [s["text"] for s in view["system"] if s["text"].startswith(focus.CANONICAL)]
    require(
        json.loads(block[len(focus.CANONICAL) :])["research_question"] == ctx["research_question"],
        "system question",
    )
    case = h.cases()[row["pair"]]
    declaration = order_research_input(
        case["unaddressed"],
        ref=h.LOCAL,
        expected=(h.OFFLINE / row["pair"] / "input.json").read_bytes(),
        public=public,
        context=ctx,
    )
    require(declaration == {"current_question": text, "observations": []}, "misaddressed task")
    targets = focus.targets(entries, public, case["instance"])
    require(
        len(targets) == 1 + int(row["imported"])
        and sum(t["matches_current"] for t in targets) == 1,
        "same order in history or ambiguous input",
    )
    prior = h.library(row["pair"]) if row["imported"] else None
    imported = exercise.verify_import(public, entries, prior)
    sources = exercise.verify_local(
        public, entries, h.files(h.fixture(row["pair"]) / "tree"), imported
    )
    for field in ("wall_seconds", "cpu_seconds", "stored_bytes"):
        capability["usage"].pop(field, None)
    run.pop("outer_wall_remaining_sec")
    local = []
    for e in entries:
        if e.get("origin_scope", "").startswith("import-"):
            continue
        if e["kind"] == "source":
            e["ref"] = e["ref"].replace(
                "continuity/files/set-000002/", "continuity/files/set-000001/"
            )
        local.append(e)
    ctx["research_material_index"] = local
    view["prompt"] = view["prompt"].rpartition(HEADER)[0]
    return encode(view), {"prior_entries": imported, "sources": sources, "inputs": targets}


def inspect(row, actual=None):
    path = HOME / row["run_ref"]
    mock = h.read(path / "first.json")
    campaign = path / "campaign"
    require(h.read(path / "argv.json") == exercise.argv_for(row, campaign), "arguments changed")
    state = h.read(campaign / "status.json")
    public = campaign / "public_research"
    require(
        state["run_result"]["stop_reason"] == "research_concluded"
        and state["run_result"]["evaluated_rounds"]
        == state["proposal_runtime"]["provider_calls"]["budget_admitted"]
        == 0
        and not list(public.glob("observation-*"))
        and not list((campaign / "llm_traces").glob("*.json"))
        and h.files(campaign / "champions/champion_v1") == h.files(h.fixture(row["pair"]) / "tree")
        and (public / "continuity/index.json").is_file()
        and not (public / "material_failure.json").exists(),
        "nonempty preview",
    )
    actions = {a["properties"]["action"]["enum"][0] for a in mock["tool"]["input_schema"]["oneOf"]}
    require(
        {"conclude_research", "read_source", "observe", "read_research", "write_research"}
        <= actions
        # Native H opens finalization and the handoff only after source access.
        and "finalize_hypothesis" not in actions
        and "handoff_refs" not in encode(mock["tool"])
        and "evidence_refs" in encode(mock["tool"]),
        "H capabilities",
    )
    if actual is not None:
        require(actual["tool_name"] == mock["tool"]["name"], "different tool")
        mock["tool"] = mock["tool"]["input_schema"]
        snap = {
            "context": actual["structured_context"],
            "prompt": actual["user_prompt"],
            "system": actual["system_blocks"],
            "tool": actual["tool_schema"],
        }
        require(
            compare_view(snap, row, Path(row["campaign_dir"]) / "public_research")
            == compare_view(mock, row, public),
            "first request differs",
        )
    return compare_view(mock, row, public)


def verify():
    baseline, results = {}, {}
    for row in h.plan()["sequential_runs"]:
        view, facts = inspect(row)
        require(baseline.setdefault(row["pair"], view) == view, "unassigned prompt differences")
        results[row["run_ref"]] = facts
    return results


def exposure(after=False):
    # Use the previous evaluator's sealed inventory reader only in this process.
    from p6_focus_live import exposure_check as audit

    with patch.multiple(
        audit,
        ROOT=h.ROOT,
        PRIVATE=h.PRIVATE,
        EXEC=h.EXEC,
        cases=h.cases,
        fixture=h.fixture,
        library=h.library,
        plan=h.plan,
    ):
        result = audit.inventory(after)
    result["limitations"] = (
        "Known public research intentionally imported. Static inspection cannot exclude dynamic variants. "
        "268 historical paths unresolved. Prior ledger and cold inventory checked only at preflight."
    )
    if not after:
        parser = audit.history.sealed_reader().evaluator()
        reader = parser.normalize_module()
        recent = set()
        for name in (
            "pursuit-sol62-20261213",
            "focus-a-sol62-20261213",
            "focus-b-sol62-20261213",
            "continuation-sol62-20261213",
        ):
            root = h.base.STUDIES / ("v05-p6-" + name)
            require(
                (root / "operator/execution/batch-terminal.json").exists(), "missing prior terminal"
            )
            recent.update(root.glob("runs/slot-*/public_research/materials/*.input"))
        require(recent, "missing public inputs")
        old = parser.keys_for_paths(recent, reader)
        for key, case in h.cases().items():
            path = h.fixture(key) / "tree" / h.base.FIXTURES[case["problem"]]
            keys = parser.keys_for_paths([path], reader)
            require(
                keys and not old.intersection(keys), "current orders overlap recent public inputs"
            )
        result["recent_inputs"] = len(recent)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    require(
        __debug__ and Path(sys.modules["scion.cli.main"].__file__).is_relative_to(h.SOURCE),
        "wrong source",
    )
    os.chdir(h.SOURCE)
    if sys.argv[1:] == ["first"]:
        for item in h.plan()["sequential_runs"]:
            exercise.run(item, HOME / item["run_ref"])
        h.save(HOME / "passed.json", verify())
    elif sys.argv[1:] in (["before"], ["after"]):
        after = sys.argv[1] == "after"
        data = exposure(after)
        h.save(h.PRIVATE / ("postrun-exposure.json" if after else "preflight-exposure.json"), data)
        print(
            data["groups"],
            {k: len(v) for k, v in data["matches"].items()},
            len(data["unrecognized"]),
        )
        require(
            not any(data["matches"].values()) and not data["unrecognized"], "unresolved exposure"
        )
    else:
        raise SystemExit("first | before | after")
