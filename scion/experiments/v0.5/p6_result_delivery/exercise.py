"""Recheck only the four named public slots. No model or formal execution."""

import argparse
import base64
import json
import zlib
from dataclasses import replace
from pathlib import Path

from scion.config.split_manifest import SplitManifest
from scion.core.code_research_limits import load_code_research_limits
from scion.core.models import HypothesisProposal, PatchProposal
from scion.observation.config import load_public_research
from scion.observation.controller import compose_public_research
from scion.observation.material_prompt import HEADER
from scion.problem.loader import load_problem_adapter, load_problem_spec_v1_from_yaml
from scion.proposal.code_research_session import CodeResearchSession
from scion.proposal.engine import build_prompt_turn_snapshot
from scion.runtime.workspace import WorkspaceMaterializer
from scion.tests.test_development_test_materials import Scripted
from scion.tests.unit.proposal.test_code_research_session import (
    _passing_development_test,
)
from tools.p6_material_reuse import require

STUDIES = Path("/home/clawd/research/scion-experiments")
ORIGINAL = STUDIES / "v05-p6-formal-renewal-sol62-20261214"
CASES = {28: (3, 0.5, 6), 61: (17, 0.2, 7), 157: (0, 0.25, 6)}


def read(path):
    return json.loads(Path(path).read_bytes())


def files(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def source(row):
    return Path(row["campaign_dir"]) / "public_research"


def setup(row, root, *, diagnostics=False, readback=False):
    def option(name):
        return Path(row["argv"][row["argv"].index(name) + 1])

    limits = load_code_research_limits(option("--code-research-limits"))
    cfg = load_public_research(option("--public-research"))
    require(cfg == load_public_research(source(row) / "configuration.json"), "changed public budget")
    spec = load_problem_spec_v1_from_yaml(option("--problem"))
    adapter = load_problem_adapter(spec)
    tree = source(row) / "observation-000001/subject"
    ctrl = compose_public_research(
        configuration=replace(cfg, bounded_subject_diagnostics=diagnostics, checker_readback=readback),
        adapter=adapter,
        problem_spec=adapter.spec,
        split_manifest=SplitManifest.from_yaml(option("--split")),
        configuration_files=tuple(option(x) for x in ("--split", "--protocol", "--seeds")),
        source_root=tree,
        initial_source_root=tree,
        output_root=root / "public",
        code_research_limits=limits,
        materializer=WorkspaceMaterializer(str(root / "workspace")),
    )
    return ctrl, tree, limits


def execution(original, new):
    require(files(original / "subject") == files(new / "subject") != {}, "executed source changed")
    request = read(new / "input/request.json")
    size = request.pop("subject_output_bytes", None)
    require(request == read(original / "input/request.json"), "input, configuration or args changed")
    usage = read(new / "record.json")["usage"]
    require(
        usage["subject"]["limits"] == read(original / "record.json")["usage"]["subject"]["limits"],
        "subject limits changed",
    )
    if size is not None:
        require(size == 65536, "incorrect reservation")
    result = {"status": read(new / "public.json")["reason_code"]}
    for stage in ("subject", "checker"):
        if stage in usage:
            captured = sum(
                (new / f"{stage}.{stream}").stat().st_size for stream in ("result", "stdout", "stderr")
            )
            require(usage[stage]["started"] and captured <= 65536, "stage execution or byte cap")
            result[stage] = {
                "bytes": captured,
                "cpu": usage[stage]["cpu_seconds"],
                "wall": usage[stage]["wall_seconds"],
            }
    return result


def cvrp(row, root, enabled):
    old = source(row) / "observation-000001"
    seed, seconds, wall = CASES[row["sequence"]]
    request = read(old / "public_request.json")
    require(
        request
        == {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": "materials/000001.input",
            "seed": seed,
            "public_args": {"time_limit_sec": seconds},
            "limits": {
                "wall_seconds": wall,
                "cpu_seconds": 3,
                "memory_bytes": 2**28,
                "output_bytes": 131072,
            },
        },
        "original request drift",
    )
    prefix = (old / "subject.result").read_bytes()
    require(
        len(prefix) == 65536
        and b'"solver_algorithm_alns_iteration_trace"' in prefix
        and read(old / "public.json")["reason_code"] == "OUTPUT_LIMIT"
        and "checker" not in read(old / "record.json")["usage"],
        "original failure drift",
    )
    ctrl, tree, _ = setup(row, root, diagnostics=enabled)
    h = ctrl.open_session(phase="hypothesis", source_root=tree, initial_source=True)
    require(
        (source(row) / request["input_ref"]).read_bytes()
        == (root / "public" / request["input_ref"]).read_bytes(),
        "fixture mismatch",
    )
    result = h.execute(request)
    new = (root / "public" / result["ref"]).parent
    record = execution(old, new)
    if not enabled and result["reason_code"] == "OUTPUT_LIMIT":
        require("checker" not in record and record["subject"]["bytes"] == 65536, "incomplete capture")
        return record
    require(result["data"] == "valid" and result["capture"] == "complete", "incomplete execution")
    subject = read(new / "subject.result")
    require(
        read(new / "checker_input/request.json")
        == {"solution": subject["solution"], "instance": read(new / "input/instance.json")},
        "checker input drift",
    )
    check = read(new / "checker.result")
    require(check["feasibility"] == check["consistency"] == "pass", "invalid solution")
    record["objective"] = check["recomputed_objective"]
    transport = subject["diagnostics"].get("transport")
    if transport:
        require(transport["complete"] and transport["encoding"] == "zlib+base64", "missing diagnostics")
        # This exercise expects the small original fixtures. Bound even the offline decode.
        stream = zlib.decompressobj()
        body = stream.decompress(base64.b64decode(transport["data"], validate=True), 4 * 1024**2)
        require(
            stream.eof
            and not stream.unused_data
            and len(body) == transport["included_bytes"] == transport["total_bytes"],
            "incomplete diagnostic bytes",
        )
        audit = json.loads(body)
        record["diagnostic_bytes"] = len(body)
        record["iterations"] = len(audit["solver_algorithm_alns_iteration_trace"])
    return record


def warehouse(row, disposition, root, enabled):
    ctrl, tree, limits = setup(row, root, readback=enabled)
    traces = [read(p) for p in disposition["trace_refs"][31:38]]
    require(all(t["ok"] and t["request_kind"] == "code_research_turn" for t in traces), "C turn drift")
    actions = [t["response"] for t in traces]
    require(
        [a["action"] for a in actions]
        == ["read_source", "revise", "test_patch", "observe", "read_research", "observe", "ready"],
        "original C sequence",
    )
    ctx = traces[0]["structured_context"]
    approved = HypothesisProposal(**ctx["approved_hypothesis"])
    owner = ctrl.open_session(
        phase="code", source_root=tree, initial_source=True, approved_hypothesis=approved
    )
    for i, role in ((3, "base"), (5, "draft")):
        request = actions[i]
        old = source(row) / ("observation-000001" if role == "base" else "observation-000002")
        require(
            request == read(old / "public_request.json")
            and request["source_role"] == role
            and request["seed"] == 17
            and request["public_args"] == {"time_limit_sec": 2, "max_iterations": 30}
            and request["limits"]
            == {"wall_seconds": 8, "cpu_seconds": 4, "memory_bytes": 2**28, "output_bytes": 131072},
            "original Warehouse condition",
        )
        require(
            (source(row) / request["input_ref"]).read_bytes()
            == (root / "public" / request["input_ref"]).read_bytes(),
            "fixture mismatch",
        )
        if enabled:
            actions[i] = request | {"read_checker": True}
    require(
        not any(
            r["action"] == "read_research" and r.get("ref", "").endswith("/checker.result")
            for r in traces[-1]["structured_context"]["public_observation"]["tool_results"]
        ),
        "original C already received measurement",
    )
    initial = build_prompt_turn_snapshot(
        "code",
        {
            "problem_summary": "Warehouse Delivery Assignment",
            "branch_id": "public-exercise",
            "operator_interface_spec": "",
            "editable_patterns": "operators/*.py",
            "frozen_patterns": "",
            "approved_hypothesis": ctx["approved_hypothesis"],
            "editable_source_context": ctx["editable_source_context"],
        },
    )
    script = Scripted(actions)
    # Only the development callback is scripted. Both public subject/checker pairs are real.
    runner = CodeResearchSession(
        script, limits, observation_session=owner, test_patch=_passing_development_test
    )
    patch = runner.run(initial)
    require(
        isinstance(patch, PatchProposal) and len(script.snapshots) == 7, "ready or call count changed"
    )
    (root / "scripted-turns.json").write_text(
        json.dumps(
            [
                {
                    "turn": index,
                    "user_prompt": snap.user_prompt,
                    "tool": snap.provider_tool,
                    "action": action,
                    "draft_revision": snap.structured_context["code_research"]["draft_revision"],
                }
                for index, (snap, action) in enumerate(zip(script.snapshots, actions, strict=True), 32)
            ],
            indent=2,
        )
    )
    records = []
    for turn, name, role in ((36, "observation-000001", "base"), (38, "observation-000002", "draft")):
        snapshot = script.snapshots[turn - 32]
        public = json.loads(snapshot.user_prompt.split(HEADER)[-1])["public_observation"]
        require(public == snapshot.structured_context["public_observation"], "prompt mismatch")
        old, new = source(row) / name, root / "public" / name
        item = execution(old, new)
        check = read(new / "checker.result")
        require(
            check == read(old / "checker.result")
            and check["consistency"] == check["feasibility"] == "pass"
            and check["recomputed_objective"] == {"subcategory_splits": 0, "total_cost": 800},
            "result drift",
        )
        item["objective"] = check["recomputed_objective"]
        condition = read(new / "public.json")["source_condition"]
        require(
            condition["role"] == role
            and condition.get("draft_revision") == (1 if role == "draft" else None),
            "draft revision drift",
        )
        raw = (new / "checker.result").read_bytes()
        got = [r for r in public["tool_results"] if r.get("via") == "read_checker"]
        require(len(got) == (len(records) + 1 if enabled else 0), "unexpected page count")
        if enabled:
            page = got[-1]
            require(
                page["ref"] == f"{name}/checker.result"
                and page["complete"]
                and page["text"].encode() == base64.b64decode(page["data"], validate=True) == raw
                and page["data"] not in str(snapshot.system_blocks),
                "delivery mismatch",
            )
            item["delivered_at"] = turn
        records.append(item)
    return {
        "records": records,
        "turns": runner.provider_calls_used,
        "actions": ctrl.service.session_actions,
        "user_prompt_bytes": sum(len(s.user_prompt.encode()) for s in script.snapshots),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    root = parser.parse_args().output.resolve()
    require(not root.is_relative_to(ORIGINAL), "select a fresh destination")
    root.mkdir(mode=0o700)
    plan = read(ORIGINAL / "run-plan.json")["sequential_runs"]
    statuses = read(ORIGINAL / "operator/execution/results.json")["dispositions"]
    require(
        read(ORIGINAL / "operator/execution/batch-terminal.json")["stop_reason"]
        == "operator_interrupt",
        "unexpected terminal",
    )
    report = {}
    for n in (*CASES, 64):
        row, status = plan[n - 1], statuses[n - 1]
        require(
            row["sequence"] == n and row["arm"] == "B" and row["run_ref"] == status["run_ref"],
            "allocation drift",
        )
        for enabled in (False, True):
            key = f"{n}-{'on' if enabled else 'off'}"
            report[key] = (
                cvrp(row, root / key, enabled)
                if n != 64
                else warehouse(row, status, root / key, enabled)
            )
            print(key, report[key], flush=True)
    (root / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
