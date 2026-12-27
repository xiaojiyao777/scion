"""Fresh P4 imports and scripted, materials-only H sessions. No model or solver."""

import argparse
import json
from base64 import b64decode
from pathlib import Path

from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.material_prompt import HEADER
from scion.proposal.engine.facade import CreativeLayer, build_prompt_turn_snapshot
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_research_continuity import make_controller, opened
from scion.tests.test_research_investigation import context, htests
from tools.p6_loop_evidence import binary, read, require, same

from .evidence import PROBLEMS, evidence_rows, inspect, original, safe


def request(ref):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}


class Script:
    """The only information available to this fixed policy is the current prompt."""

    model = "scripted-offline"

    def call_with_tool(self, prompt, tool, model, *, request_kind, system_blocks):
        safe(json.dumps([prompt, tool, system_blocks]).encode())
        require(
            request_kind == "hypothesis_research_turn" and model == self.model,
            "unexpected call",
        )
        data = json.loads(prompt.rsplit(HEADER, 1)[1])
        public = data["public_observation"]
        require(public["research_run"]["formal_stage_limit"] == 0, "formal allowance")
        rows = evidence_rows(data["research_material_index"])
        results = public["tool_results"]
        if len(results) < len(rows):
            return request(rows[len(results)]["ref"])
        if len(results) > len(rows):
            require(
                results[-1]["ok"] and results[-1]["action"] == "write_research",
                "no explanation",
            )
            return {
                "action": "conclude_research",
                "reason": "单例两侧持平，暂缓可重复改善的主张。",
                "note_refs": [results[-1]["ref"]],
            }
        scores, why = [], None
        for e, page in zip(rows, results, strict=True):
            require(
                page["ref"] == e["ref"]
                and page["ok"]
                and page["complete"]
                and page["offset"] == 0,
                "incomplete page",
            )
            raw = b64decode(page["data"], validate=True)
            safe(raw)
            require(len(raw) == e["bytes"], "changed bytes")
            if e["kind"] == "note":
                why = json.loads(raw)["why"]
            if e["origin_ref"].endswith("/checker.result") and e["phase"] == "code":
                scores.append(json.loads(raw)["recomputed_objective"])
        require(len(scores) == 2 and same(*scores), "expected a tie in this fixture")
        source = (
            "独立核对原版和草稿。"
            if why is None
            else f"前次 C 指出 {why} 本次沿用该限制。"
        )
        return {
            "action": "write_research",
            "kind": "note",
            "evidence_refs": [e["ref"] for e in rows],
            "content": f"{source}两侧均为 {scores[0]}。仍仅有一个输入和一个种子，不能推断可重复改善。",
        }


def run(folder, problem, material, visible):
    rows, files, target = material
    entries = [e for e in rows if visible or e["ref"] != target]
    bundle = folder / "bundle"
    bundle.mkdir(parents=True)
    for e in entries:
        file = bundle / e["ref"]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(files[e["ref"]])
    (bundle / "index.json").write_text(
        json.dumps({"schema_version": 1, "entries": entries})
    )
    ctrl = make_controller(
        folder,
        warehouse=problem == "warehouse",
        observation=False,
        imports=[bundle],
        link_research_notes=True,
    )
    h = opened(ctrl)
    h.research_context = context
    creative = CreativeLayer(Script(), trace_dir=str(folder / "llm_traces"))
    runner = HypothesisResearchSession(
        creative, CodeResearchLimits(max_turns=16), observation_session=h
    )
    sources = {
        e["source_path"]: binary(h.source_root, e["source_path"]).decode()
        for e in h.entries
        if e.get("origin_scope") == "retained-000001"
    }
    require(sources, "no current source")
    ctx = htests._context(include_history=False)
    ctx.update(
        problem_summary=ctrl.service.spec.input_description,
        existing_target_files=list(sources),
        champion_operators_code="\n\n".join(
            htests._source_section(k, v) for k, v in sources.items()
        ),
    )
    result = runner.run(build_prompt_turn_snapshot("hypothesis", ctx))
    h.close()
    require(
        h.conclusion is not None and result == h.conclusion and not ctrl.failure_reason,
        "H did not close",
    )
    require(
        ctrl.service.usage["started_subjects"]
        == ctrl.service.usage["started_checkers"]
        == 0,
        "unexpected execution",
    )
    if not visible:
        # A separate session probes the would-be imported address, outside the paired script.
        probe = opened(ctrl)
        denied = probe.execute(
            request(f"continuity/files/set-000001/{len(entries):06d}.bin")
        )
        require(denied["reason_code"] == "REF_NOT_VISIBLE", "hidden note readable")
        probe.close()
        (folder / "denial.json").write_text(json.dumps(denied))
    (folder / "research").rename(folder / "public_research")


def check_pair(folder, problem, *, create=False):
    material = original(problem)
    arms = []
    common = None
    for visible in (True, False) if problem == "cvrp" else (False, True):
        root = folder / problem / ("visible" if visible else "hidden")
        if create:
            run(root, problem, material, visible)
        arms.append(inspect(root, material, visible))
        if not visible:
            require(
                read(root, "denial.json")["reason_code"] == "REF_NOT_VISIBLE",
                "hidden access",
            )
        script = Script()
        traces = sorted((root / "llm_traces").glob("*.json"))
        for file in traces:
            trace = read(file.parent, file.name)
            reply = script.call_with_tool(
                trace["user_prompt"],
                trace["tool_schema"],
                trace["model"],
                request_kind=trace["request_kind"],
                system_blocks=trace["system_blocks"],
            )
            require(
                trace["ok"] and same(reply, trace["response"]),
                "changed scripted response",
            )
        prompt = read(traces[0].parent, traces[0].name)
        ctx = prompt["structured_context"]
        index = ctx.pop("research_material_index")
        usage = ctx["public_observation"]["usage"]
        for field in ("wall_seconds", "cpu_seconds", "stored_bytes"):
            usage.pop(field)
        keep = [e for e in index if e["kind"] != "note"]
        comparison = (
            ctx,
            keep,
            prompt["tool_schema"],
            prompt["system_blocks"],
            prompt["user_prompt"].split(HEADER)[0],
        )
        if common is not None:
            require(same(common, comparison), "unpaired H start")
        common = comparison
    return arms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "check"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.mode == "run":
        args.folder.mkdir(parents=True)
    for problem in PROBLEMS:
        print(
            json.dumps(
                {problem: check_pair(args.folder, problem, create=args.mode == "run")}
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
