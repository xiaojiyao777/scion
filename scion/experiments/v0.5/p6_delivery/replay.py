"""D4. Recheck B's declared orders and analysis admissions, without running old code."""

import argparse
import json
import sys
from collections import Counter
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from scion.observation.config import load_public_research
from scion.observation.service import ObservationService
from scion.observation.session import PublicResearchSession
from scion.observation.source import ObservationError, SourceBinding
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from tools.p6_material_reuse import file_bytes, load, require
from tools.p6_order_question import order_research_input

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from p6_inquiry.replay_index import verify_prompt

sys.path.pop(0)

BASE = Path("/home/clawd/research/scion-experiments")
B = BASE / "v05-p6-focus-b-sol62-20261213"
OUT = BASE / "v05-p6-delivery-offline-20261214"
FIXTURES = {"cv": "tiny_development.json", "wh": "instance_development.json"}
REF = "materials/000001.input"  # Explicit allocation in the B study only.
CANONICAL = "## Direct V3 Canonical Hypothesis Evidence\n"


def verify_assignment(row, first, public):
    context = first["structured_context"]
    entries = verify_prompt(first["user_prompt"], context, group_source_rows=True)
    tree = B / "fixtures" / row["pair"] / "current/tree"
    require(str(tree) == row["initial_tree_ref"], "assignment tree drift")
    actual = (tree / "data" / FIXTURES[row["pair"]]).read_bytes()
    original, _, _ = row["question"].rpartition("\n")
    prepared = order_research_input(
        original, ref=REF, expected=actual, public=public, context=context
    )
    require(prepared == load(B / "questions" / (row["run_ref"] + ".json")), "assignment drift")
    question = prepared["current_question"]
    (block,) = [s["text"] for s in first["system_blocks"] if s["text"].startswith(CANONICAL)]
    require(
        question
        == row["question"]
        == context["public_observation"]["research_run"]["current_question"]
        and context["research_question"] == {"current_question": question}
        and json.loads(block[len(CANONICAL) :])["research_question"]
        == context["research_question"],
        "first H question drift",
    )
    history = [e for e in entries if e["kind"] == "input" and "origin_scope" in e]
    require(
        len(history) == (1 if row["role"] == "with" else 0)
        and all(
            e["origin_ref"] == REF
            and e["origin_scope"].startswith("import-")
            and e.get("availability", "available") == "available"
            for e in history
        ),
        "unexpected access to a previous input",
    )
    return {
        "problem": row["pair"],
        "role": row["role"],
        "ref": REF,
        "entries": len(entries),
        "history_inputs": len(history),
    }


class AdmissionOnly(ObservationService):
    """Stop at decoder success, before any source staging or execution."""

    def _decode(self, raw, max_bytes=None):
        super()._decode(raw, max_bytes=max_bytes)
        raise ObservationError("OFFLINE_DECODED")


def check_request(row, trace, previous, public, config):
    budget = config.budget
    ctx, request = trace["structured_context"], trace["response"]
    entries = verify_prompt(trace["user_prompt"], ctx, group_source_rows=True)
    before = ctx["public_observation"]
    require(before["limits"] == asdict(budget), "limits changed")
    require(
        before["observation_enabled"] == config.public_observation_enabled
        and before["materials_enabled"] == config.research_materials_enabled
        and before["usage"]["stored_bytes"] < budget.max_storage_bytes,
        "capabilities or storage admission changed",
    )
    with TemporaryDirectory() as directory:
        root = Path(directory)
        svc = AdmissionOnly(
            provider=(
                CvrpPublicObservationProvider()
                if row["pair"] == "cv"
                else WarehousePublicObservationProvider()
            ),
            problem_root=root,
            framework_root=root,
            output_root=root,
            forbidden_files=(),
            budget=budget,
            sandbox=object(),
        )
        svc.usage.update({k: before["usage"][k] for k in svc.usage})
        svc.session_actions = budget.max_actions_per_session - before["remaining_actions"]
        starts = {k: svc.usage[k] for k in svc.usage if k.startswith("started_")}
        ctrl = SimpleNamespace(
            service=svc,
            session_count=1,
            fixtures=entries,
            observation_enabled=before["observation_enabled"],
            link_research_notes=config.link_research_notes,
            continuity=True if before["materials_enabled"] else None,
            selected_source=lambda *a, **kw: nullcontext(
                SourceBinding(root, "current", "session-000001/current", {})
            ),
        )
        session = PublicResearchSession(
            ctrl,
            phase="hypothesis",
            source_root=root,
            initial_source=True,
            approved_hypothesis=None,
            handoff=None,
        )
        if request["action"] == "observe":
            require(request["mode"] == "analysis", "unexpected mode")
            refs = request["input_refs"]
            for ref in [request["script_ref"], *refs]:
                entry = session._entry(ref)
                require((public / ref).stat().st_nlink == 1, "aliased material")
                raw = file_bytes(public, ref)
                require(entry["bytes"] == len(raw), "body drift")
                dest = root / ref
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
            require(
                sum((root / ref).stat().st_size for ref in refs) == previous["decoded_bytes"],
                "raw size",
            )
        else:
            require(
                request["action"] == "write_research" and previous["reason"] == "REF_NOT_VISIBLE",
                "unexpected note",
            )
        actions = svc.session_actions
        result = session.execute(request)
        require(
            svc.session_actions == actions + 1
            and all(svc.usage[k] == v for k, v in starts.items()),
            "incorrect charges",
        )
        require(not result["ok"], "unexpected execution")
        if previous["ok"]:
            require(result["reason_code"] == "OFFLINE_DECODED", "admission changed")
            return "decoded"
        if previous["reason"] == "REF_NOT_VISIBLE":
            require(
                result
                == {"action": "write_research", "ok": False, "reason_code": "REF_NOT_VISIBLE"},
                "visibility changed",
            )
        else:
            require(
                previous["reason"] == "INPUT_INVALID"
                and previous["decode_error"] == "INPUT_SIZE_LIMIT",
                "wrong historical rejection",
            )
            require(
                result
                == {
                    "action": "observe",
                    "ok": False,
                    "reason_code": "INPUT_INVALID",
                    "execution": "not_started",
                    "mode": "analysis",
                    "limit_violations": {
                        "encoded_input_bytes": {
                            "requested": previous["encoded_bytes"],
                            "maximum": previous["limit"],
                        }
                    },
                },
                "incorrect size feedback",
            )
        return result


def replay():
    plan = load(B / "run-plan.json")["sequential_runs"]
    execution = B / "operator/execution"
    require(
        load(execution / "batch-terminal.json")["dispositions"] == {"no_candidate": 4},
        "B not closed",
    )
    previous = load(B / "private/feedback-audit.json")
    config = load_public_research(B / "inputs/grouped.json")
    require(config.group_source_rows and config.link_research_notes, "unexpected configuration")
    output = {}
    counts = Counter()
    for row, disposition in zip(
        plan, load(execution / "results.json")["dispositions"], strict=True
    ):
        name = row["run_ref"]
        folder = B / "runs" / name
        public = folder / "public_research"
        paths = sorted((folder / "llm_traces").glob("*.json"))
        require(
            name == disposition["run_ref"] and [str(p) for p in paths] == disposition["trace_refs"],
            "trace allocation drift",
        )
        output[name] = verify_assignment(row, load(paths[0]), public)
        results = {}
        for item in previous[name]:
            if item["ok"] and "encoded_bytes" not in item:
                continue  # Successful notes are outside the refusal audit.
            turn = item["request"]
            trace = load(paths[int(turn[1:]) - 1])
            result = check_request(row, trace, item, public, config)
            results[turn] = result
            counts[result if isinstance(result, str) else result["reason_code"]] += 1
        output[name]["admissions"] = results
    require(
        len(output) == 4 and counts == {"decoded": 22, "INPUT_INVALID": 8, "REF_NOT_VISIBLE": 1},
        "incomplete replay",
    )
    return {"counts": dict(counts), "slots": output}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="save first replay in a fresh file")
    args = parser.parse_args()
    result = replay()
    path = OUT / "replay.json"
    if args.save:
        OUT.mkdir(parents=True, exist_ok=True)
        with path.open("x") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    else:
        require(load(path) == result, "offline result changed")
    print(result["counts"])
