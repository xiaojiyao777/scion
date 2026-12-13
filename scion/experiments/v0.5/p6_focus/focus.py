"""Offline checks of the public target, message rendering and delivered evidence."""

import base64
import json
import sys
from copy import deepcopy
from pathlib import Path

from scion.problem.public_input import decode_public_json
from tools.p6_material_reuse import encode, file_bytes, require

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent / name) for name in ("p6_pursuit", "p6_inquiry")])
from pursuit import ROOT as PRIOR
from pursuit import files, fixture, library, original, read
from replay_index import HEADER, verify_prompt

HOME = PRIOR.with_name("v05-p6-focus-offline-20261213")
LOCAL = "materials/000001.input"
VARIANT = "materials/000010.input"
REFERENCE = f"本题所说的订单是本次公开材料索引中 ref 为 {LOCAL} 的输入。"
CANONICAL = "## Direct V3 Canonical Hypothesis Evidence\n"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False)


def instance(raw):
    return decode_public_json(raw, max_bytes=262144, max_depth=30, max_collection_items=20000)


def question(key, named):
    current = read(fixture(key) / "question.json")["current_question"]
    return current + ("\n" + REFERENCE if named else "")


def targets(entries, public, expected):
    """A local address, an origin address and content equality are distinct facts."""
    require(len(entries) == len({e["ref"] for e in entries}), "duplicate address")
    inputs = [e for e in entries if e["kind"] == "input"]
    local = [e for e in inputs if e["phase"] == "public" and "origin_scope" not in e]
    require(len(local) == 1 and local[0]["ref"] == LOCAL, "wrong local reference")
    facts = []
    for e in inputs:
        require(e.get("availability", "available") == "available", "missing input")
        raw = file_bytes(public, e["ref"])
        require(len(raw) == e["bytes"], "changed input")
        equal = canonical(instance(raw)) == canonical(expected)
        facts.append(
            {
                "ref": e["ref"],
                "scope": e.get("origin_scope"),
                "origin": e.get("origin_ref"),
                "bytes": len(raw),
                "matches_current": equal,
            }
        )
        if e["ref"] == LOCAL:
            require(equal and e.get("origin_ref") is None, "misdirected question")
    return facts


def contrasts(facts, pair):
    """Check the allocated roles before resolving historical names in one library."""
    key, role = pair.split("-")
    expected = {LOCAL: role == "original"}
    if key == "cv":
        expected[VARIANT] = role == "variant"
    refs = {}
    for origin, same in expected.items():
        rows = [row for row in facts if row["scope"] and row["origin"] == origin]
        require(
            len(rows) == 1 and rows[0]["scope"] == "import-000001/session-000001",
            "ambiguous source",
        )
        require(rows[0]["matches_current"] is same, "wrong historical comparison")
        refs[origin] = rows[0]["ref"]
    return refs


def verify_question(ctx, prompt, system, text, grouped):
    entries = verify_prompt(prompt, ctx, group_source_rows=grouped)
    require(ctx["research_question"] == {"current_question": text}, "question in context")
    run = ctx["public_observation"]["research_run"]
    require(
        run["current_question"] == text
        and run["run_intent"] == "investigation"
        and not run["formal_stage_limit"]
        and not run["formal_submission_allowed"],
        "run context",
    )
    (block,) = [s["text"] for s in system if s["text"].startswith(CANONICAL)]
    require(
        json.loads(block[len(CANONICAL) :])["research_question"] == ctx["research_question"],
        "question in system",
    )
    return entries


def normalized(snapshot, text):
    """Compare both real renderings. Retain the entire index, tools and other fields."""
    snap = deepcopy(snapshot)
    ctx, prompt = snap["context"], snap["prompt"]
    verify_question(ctx, prompt, snap["system"], text, True)
    marker = json.dumps(text)
    require(
        sum(b["text"].count(marker) for b in snap["system"]) == 1,
        "unexpected occurrence",
    )
    for b in snap["system"]:
        b["text"] = b["text"].replace(marker, '""')
    prefix, _, data = prompt.rpartition(HEADER)
    shown = json.loads(data)
    ctx["research_question"].pop("current_question")
    for obj in (ctx, shown):
        pub = obj["public_observation"]
        require(not pub["tool_results"], "expected initial request")
        for key in ("cpu_seconds", "wall_seconds", "stored_bytes"):
            pub["usage"].pop(key)
        run = pub["research_run"]
        run.pop("outer_wall_remaining_sec")
        run.pop("current_question")
    snap["prompt"] = prefix + HEADER + encode(shown)
    return encode(snap)


def delivered(item, ref, content):
    """Validate the exact half-open range, not merely the 'complete' suffix flag."""
    require(
        item.get("ok") and item["action"] == "read_research" and item["ref"] == ref,
        "not this read",
    )
    lo, hi = item["offset"], item["next_offset"]
    require(
        0 <= lo < hi <= item["total_bytes"] == len(content)
        and item["complete"] is (hi == len(content))
        and item["encoding"] == "base64"
        and base64.b64decode(item["data"], validate=True) == content[lo:hi],
        "read mismatch",
    )
    return lo, hi


def measured(public, req, result, receipt, tree):
    """Verify one completed solve, its checker and the text actually read by H."""
    require(
        result.get("ok")
        and result["action"] == req["action"] == "observe"
        and result["mode"] == req["mode"] == "subject_run"
        and result["source_condition"]["role"] == req["source_role"] == "current"
        and (result["execution"], result["capture"], result["data"])
        == ("completed", "complete", "valid"),
        "invalid measurement",
    )
    view = json.loads(file_bytes(public, result["ref"]))
    require(
        view == {k: v for k, v in result.items() if k not in ("ok", "action")},
        "observation mismatch",
    )
    path = (public / result["ref"]).parent
    record = read(path / "record.json")
    for name in ("subject", "checker"):
        usage = record["usage"][name]
        require(
            usage["started"]
            and usage["returncode"] == 0
            and usage["reason_code"] == "COMPLETED"
            and result["usage"]["started_" + name + "s"] == 1,
            "incomplete execution",
        )
    require(
        result["request_ref"] == str((path / "public_request.json").relative_to(public))
        and canonical(read(path / "public_request.json")) == canonical(req)
        and all(
            record[k] == result[k]
            for k in ("source_condition", "mode", "execution", "capture", "data")
        )
        and all(record["requested_limits"][k] == v for k, v in req["limits"].items()),
        "different request",
    )
    actual = read(path / "input/request.json")
    chosen = instance(file_bytes(public, req["input_ref"]))
    require(
        canonical(chosen)
        == canonical(actual["instance"])
        == canonical(read(path / "input/instance.json"))
        and all(actual[k] == req[k] for k in ("seed", "public_args"))
        and actual["source_config"]
        == ({"operator_selection": "registry"} if "orders" in chosen else {}),
        "wrong execution",
    )
    projected = files(path / "subject")
    require(
        projected and all(tree.get(k) == v for k, v in projected.items()),
        "source changed",
    )
    solution = read(path / "subject.result")
    require(
        solution["outcome"] == "returned"
        and canonical(read(path / "checker_input/request.json"))
        == canonical({"instance": chosen, "solution": solution["solution"]}),
        "wrong check",
    )
    ref = str((path / "checker.result").relative_to(public))
    require(ref in result["output_refs"], "not the requested checker")
    body = file_bytes(public, ref)
    require(delivered(receipt, ref, body) == (0, len(body)), "missing checker bytes")
    check = json.loads(body)
    require(check["feasibility"] == check["consistency"] == "pass", "invalid solution")
    return check["recomputed_objective"]


def verify_workspaces(public, key, tree, measurements):
    """Check completeness as well as identity with the previous public execution."""
    slot = "slot-01" if key == "wh" else "slot-06"
    prior = PRIOR / "runs" / slot / "public_research/observation-000001"
    expected = {name: files(prior / name) for name in ("runner", "checker", "subject")}
    require(all(expected.values()), "missing comparison")
    require(all(tree[k] == v for k, v in expected["subject"].items()), "source projection")
    for n, m in enumerate(measurements, 1):
        folder = public / f"observation-{n:06}"
        require(m["check"] == f"{folder.name}/checker.result", "wrong measurement order")
        require(
            read(folder / "source_files.json") == read(prior / "source_files.json"),
            "changed source paths",
        )
        for name, entries in expected.items():
            require(files(folder / name) == entries, "incomplete " + name)
    usage = read(public / "session-000001-index.json")["usage"]
    require(
        usage["started_subjects"] == usage["started_checkers"] == len(measurements) <= 3
        and usage["started_analyses"] == 0
        and usage["cpu_seconds"] <= 120
        and usage["wall_seconds"] <= 180,
        "session accounting",
    )


def verify_library(key, entries, public):
    require(files(original(key)) == files(library(key)), "prior changed")
    imported = [e for e in entries if e.get("origin_scope", "").startswith("import-")]
    originals = read(library(key) / "index.json")["entries"]
    require(len(imported) == {"cv": 402, "wh": 227}[key], "missing imports")
    for e, old in zip(imported, originals, strict=True):
        require(
            e["availability"] == "available"
            and not e["missing_dependencies"]
            and e["reference_origins"][-1]["ref"] == old["ref"]
            and e["origin_ref"] == old["origin_ref"]
            and file_bytes(public, e["ref"]) == file_bytes(library(key), old["ref"]),
            "prior data",
        )
    return len(imported)
