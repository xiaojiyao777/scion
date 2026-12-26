"""M17. Read six specified historical deliveries and replay page selection in scratch."""

import json
import sys
from base64 import b64decode
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from scion.observation import research_set
from scion.observation.config import load_public_research
from scion.observation.continuity import ResearchContinuity, relative
from scion.observation.controller import PublicResearchController
from scion.observation.material_prompt import HEADER, render_public_data
from scion.observation.service import ObservationService
from scion.observation.session import PublicResearchSession
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from scion.proposal.context_snapshot import validate_public_research_projection

DELIVERIES = [(79, 94), (84, 48), (117, 52), (127, 33), (149, 66), (174, 33)]


def load(path):
    return json.loads(Path(path).read_bytes())


def size(value):
    return len(
        json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    )


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_public(root, ref):
    require(relative(ref), "invalid material location")
    path = root / ref
    require(
        path.resolve(strict=True) == path
        and path.stat().st_nlink == 1
        and path.is_file(),
        "regular, non-aliased public file required",
    )
    return path.read_bytes()


def projected(trace):
    require(
        trace["ok"] is True and trace["request_kind"] == "hypothesis_research_turn",
        "expected successful H turn",
    )
    _, header, body = trace["user_prompt"].rpartition(HEADER)
    data = json.loads(body)
    validate_public_research_projection(data, phase="hypothesis")
    require(
        set(data) == {"public_observation", "research_material_index"}
        and data["public_observation"]["materials_enabled"] is True
        and all(
            trace["structured_context"][key] == value for key, value in data.items()
        )
        and header + body == render_public_data(data, group_source_rows=False),
        "original H prompt and projection differ",
    )
    return data


def index_bytes_in_prompt(data, *, grouped):
    rendered = render_public_data(data, group_source_rows=grouped)
    shown = json.loads(rendered.rpartition(HEADER)[2])
    expanded = []
    for block in shown["research_material_index"]:
        if "shared" not in block:
            expanded.append(block)
            continue
        for values in block["rows"]:
            fields = {
                **block["shared"],
                **dict(zip(block["columns"], values, strict=True)),
            }
            expanded.append({key: fields[key] for key in block["field_order"]})
    shown["research_material_index"] = expanded
    require(json.dumps(shown) == json.dumps(data), "irreversible public data")
    return len(rendered.encode())


def selection_117(entries, output):
    # Locate the one observed result by membership, before interpreting its local names.
    (observed,) = [
        e
        for e in entries
        if e["kind"] == "observation" and output["ref"] in e["dependencies"]
    ]
    linked = [e for e in entries if e["ref"] in observed["dependencies"]]
    require(
        not observed["missing_dependencies"]
        and len(linked) == len(observed["dependencies"]),
        "unresolved observation dependency",
    )
    (request,) = [e for e in linked if e["kind"] == "request"]
    (original,) = [e for e in linked if e["kind"] == "input"]
    (checker,) = [
        e
        for e in linked
        if e["kind"] == "output" and e["origin_ref"].endswith("/checker.result")
    ]
    (current,) = [
        e for e in entries if e["phase"] == "public" and "origin_scope" not in e
    ]
    for item in [output, request, checker]:
        require(
            all(
                item[key] == observed[key]
                for key in ("origin_scope", "session", "phase", "source_condition")
            ),
            "cross-run selection",
        )
    return [output, observed, request, checker, original, current]


def verify_117(entries, bodies):
    output, observed, request, checker, old, current = entries
    public, req, check = map(json.loads, bodies[1:4])
    require(
        public["ref"] == observed["origin_ref"]
        and public["request_ref"] == request["origin_ref"]
        and public["source_condition"] == observed["source_condition"]
        and public["data"] == "valid"
        and req["source_role"] == public["source_condition"]["role"]
        and all(e["origin_ref"] in public["output_refs"] for e in (output, checker))
        and check["consistency"] == check["feasibility"] == "pass",
        "wrong observation",
    )
    require(
        req["input_ref"] == old["origin_ref"] == current["ref"] != old["ref"],
        "wrong input mapping",
    )
    return {
        "same_input_bytes": bodies[-1] == bodies[-2],
        "seed": req["seed"],
        "public_args": req["public_args"],
        "objective": check["recomputed_objective"],
    }


def scratch_read(root, entries, selected, pages, budget, problem):
    # No runner, provider dispatch or publication. Only selected public bytes are copied.
    providers = {
        "cvrp": CvrpPublicObservationProvider,
        "warehouse": WarehousePublicObservationProvider,
    }
    with TemporaryDirectory() as directory:
        scratch = Path(directory)
        service = ObservationService(
            provider=providers[problem](),
            problem_root=scratch,
            framework_root=scratch,
            output_root=scratch,
            forbidden_files=(),
            budget=budget,
        )
        controller = PublicResearchController(
            service=service, problem_spec=None, split_manifest=None, source_roots=()
        )
        controller.continuity = ResearchContinuity(controller)
        controller.read_research_set = True
        session = PublicResearchSession(
            controller,
            phase="hypothesis",
            source_root=scratch,
            initial_source=True,
            approved_hypothesis=None,
            handoff=None,
        )
        session.entries = deepcopy(entries)
        bodies = []
        for entry in selected:
            body = read_public(root, entry["ref"])
            require(len(body) == entry["bytes"], "material size differs")
            if "origin_ref" in entry:
                require(
                    body == read_public(root, entry["origin_ref"]),
                    "original byte mismatch",
                )
            dest = scratch / entry["ref"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(body)
            bodies.append(body)
        result = session.execute({"action": "read_research", "pages": pages})
        require(
            result["ok"] and service.session_actions == 1,
            "simulated selection rejected",
        )
        for got, body, entry in zip(result["pages"], bodies, selected, strict=True):
            require(
                got["ref"] == entry["ref"]
                and got["offset"] == 0
                and got["complete"] is True
                and got["next_offset"] == got["total_bytes"] == len(body)
                and b64decode(got["data"], validate=True) == body,
                "page differs from public bytes",
            )
        return result, bodies


def replay(row, item, process):
    seq, turn = item["sequence"], item["trace"]
    require(
        process["sequence"] == seq
        and process["arm"] == "C"
        and row["run_ref"].endswith("/C"),
        "wrong treatment or sequence",
    )
    root = Path(row["terminal_ref"]).parent / "public_research"
    budget = load_public_research(root / "configuration.json").budget
    before, trace = map(load, row["trace_refs"][turn - 2 : turn])
    old, data = projected(before), projected(trace)
    entries = data["research_material_index"]
    require(
        old["research_material_index"] == entries, "read changed available materials"
    )
    (target,) = [entry for entry in entries if entry["ref"] == item["ref"]]
    require(
        target["origin_ref"] == item["origin"]
        and target["kind"] == item["kind"]
        and item["start"] == 0
        and item["end"] == target["bytes"]
        and item["full"] is True,
        "unexpected delivered file",
    )
    action = dict(before["response"])
    require(
        action.pop("action") == "read_research" and action["ref"] == target["ref"],
        "preceding action differs",
    )
    result, _ = scratch_read(
        root, entries, [target], [action], budget, process["stratum"].split("/")[0]
    )
    actual = {"action": "read_research", "ok": True, **result["pages"][0]}
    require(
        data["public_observation"]["tool_results"]
        == old["public_observation"]["tool_results"] + [actual],
        "historical read coverage differs",
    )
    nav = research_set.navigation(entries)
    extended = dict(data, research_material_navigation=nav)
    original = len(trace["user_prompt"].encode())
    prefix = original - index_bytes_in_prompt(data, grouped=False)
    with_sets = prefix + len(research_set.GUIDE.encode())
    schema = trace["tool_schema"]
    enlarged = dict(schema, oneOf=[*schema["oneOf"], research_set.read_schema(budget)])
    record = {
        "sequence": seq,
        "trace": turn,
        "original_prompt_bytes": original,
        "original_read_bytes": target["bytes"],
        "original_feedback_bytes": size(actual),
        "simulated_navigation_bytes": size(nav),
        "full_index_only": nav.get("full_index_only", False),
        "simulated_user_delta": with_sets
        + index_bytes_in_prompt(extended, grouped=False)
        - original,
        "grouped_prompt_bytes": prefix + index_bytes_in_prompt(data, grouped=True),
        "grouped_with_sets_bytes": with_sets
        + index_bytes_in_prompt(extended, grouped=True),
        "simulated_schema_delta": size(enlarged) - size(schema),
        "simulated_feedback_bytes": size(result),
    }
    if seq == 117:
        selected = selection_117(entries, target)
        pages = [{"ref": e["ref"], "offset": 0, "length": e["bytes"]} for e in selected]
        group, bodies = scratch_read(
            root, entries, selected, pages, budget, "warehouse"
        )
        record["simulated_six_pages"] = dict(
            verify_117(selected, bodies),
            refs=[p["ref"] for p in pages],
            raw_bytes=sum(map(len, bodies)),
            feedback_bytes=size(group),
        )
    return record


def main(directory):
    rows = load(directory / "operator/execution/results.json")["dispositions"]
    ops = directory / "private/reviews/reviews-ops"
    process = load(ops / "process-rows.json")
    items = load(ops / "observations.json")["continuity_other_than_input_source"]
    require(
        [(r["sequence"], r["trace"]) for r in items] == DELIVERIES,
        "delivery list changed",
    )
    return [
        replay(rows[seq - 1], item, process[seq - 1])
        for item, (seq, _) in zip(items, DELIVERIES, strict=True)
    ]


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), indent=2))
