"""Check the recorded executions. No solver, patch, script or imported code is run."""

import base64
import difflib
import json
from pathlib import Path

import handoff_plan as h
from scion.runtime.pool_manager import read_registry
from tools.p6_material_reuse import file_bytes, require


def read_range(raw, item):
    start, end = item["offset"], item["next_offset"]
    require(
        item["encoding"] == "base64"
        and 0 <= start <= end <= len(raw) == item["total_bytes"]
        and item["complete"] == (end == len(raw))
        and base64.b64decode(item["data"], validate=True) == raw[start:end],
        "invalid delivered byte range",
    )
    return raw[start:end]


def primary_settings(request, case):
    def valid(number):
        return type(number) in (int, float)

    args = request["public_args"]
    return (
        type(request["seed"]) is int
        and request["seed"] == case["seed"]
        and all(map(valid, args.values()))
        and args == case["public_args"]
    )


def check_tree(folder, case, role):
    key = case["key"]
    witness = h.original(key).parent / "observation-000001"
    for part in ("runner", "checker"):
        require(h.files(folder / part) == h.files(witness / part) != {}, f"different {part}")
    expected = {
        Path(name): file_bytes(h.fixture(key) / "tree", name)
        for name in h.read(witness / "source_files.json")
    }
    actual = h.files(folder / "subject")
    listed = h.read(folder / "source_files.json")
    require(len(listed) == len(actual) and {Path(f) for f in listed} == set(actual), "source list")
    if role != "draft":
        require(expected == actual, "non-draft source changed")
    config_equal = True
    if key == "wh":
        a, b = [
            list(read_registry(str(base / "registry.yaml")).items())
            for base in (h.fixture(key) / "tree", folder / "subject")
        ]
        config_equal = bool(a) and a == b
        if config_equal:
            expected[Path("registry.yaml")] = actual[Path("registry.yaml")]
    changes = {}
    for path in sorted(set(expected) | set(actual)):
        if actual.get(path) != expected.get(path):
            left = expected.get(path, b"").decode().splitlines(keepends=True)
            right = actual.get(path, b"").decode().splitlines(keepends=True)
            changes[str(path)] = "".join(difflib.unified_diff(left, right, "base", role))
    return config_equal, changes


def completed(record, part):
    data = record["usage"][part]
    return data["started"] and data["returncode"] == 0 and data["reason_code"] == "COMPLETED"


def analysis(public, folder, request, record, event):
    refs = request["input_refs"]
    event["inputs"] = refs
    event["script"] = request["script_ref"]
    if record["usage"].get("analysis", {}).get("started"):
        payload = h.read(folder / "input/request.json")["instance"]
        require(
            set(payload) == set(refs)
            and file_bytes(public, request["script_ref"])
            == (folder / "input/analysis.py").read_bytes(),
            "analysis binding",
        )
        for ref, value in payload.items():
            require(
                value["encoding"] == "base64"
                and base64.b64decode(value["data"], validate=True) == file_bytes(public, ref),
                "analysis input",
            )
    return event


def measure(public, folder, case):
    """Cover even those observations for which no subsequent request was sent."""
    request, record, result = (
        h.read(folder / f) for f in ("public_request.json", "record.json", "public.json")
    )
    condition = result["source_condition"]
    require(
        all(record[k] == result[k] for k in ("mode", "execution", "capture", "data", "reason_code"))
        and request["mode"] == result["mode"]
        and all(record["requested_limits"][k] == v for k, v in request["limits"].items())
        and all(condition[k] == v for k, v in record["source_condition"].items()),
        "observation metadata",
    )
    event = {
        "id": folder.name,
        "mode": result["mode"],
        "condition": condition,
        "resources": record["usage"],
        "requested": record["requested_limits"],
        "execution": result["execution"],
        "capture": result["capture"],
        "data": result["data"],
        "reason": result["reason_code"],
        "eligible": False,
    }
    if result["mode"] == "analysis":
        return analysis(public, folder, request, record, event)
    role = request["source_role"]
    require(result["mode"] == "subject_run" and condition["role"] == role, "subject role")
    request_input = json.loads(file_bytes(public, request["input_ref"]))
    event.update(
        input_ref=request["input_ref"],
        current=request_input == case["instance"],
        seed=request["seed"],
        public_args=request["public_args"],
        main_settings=primary_settings(request, case),
    )
    if (result["execution"], result["capture"], result["data"]) != (
        "completed",
        "complete",
        "valid",
    ):
        return event
    require(all(completed(record, s) for s in ("subject", "checker")), "incomplete processes")
    arg = h.read(folder / "input/request.json")
    require(
        arg["instance"] == h.read(folder / "input/instance.json") == request_input
        and all(arg[k] == request[k] for k in ("seed", "public_args"))
        and arg["source_config"]
        == ({"operator_selection": "registry"} if case["key"] == "wh" else {}),
        "solver binding",
    )
    solution = h.read(folder / "subject.result")
    check = h.read(folder / "checker.result")
    require(
        solution["outcome"] == "returned"
        and h.read(folder / "checker_input/request.json")
        == {"instance": request_input, "solution": solution["solution"]}
        and check["feasibility"] == check["consistency"] == "pass",
        "checker mismatch",
    )
    same_config, changes = check_tree(folder, case, role)
    event.update(
        objective=check["recomputed_objective"],
        changed=list(changes),
        diff=changes,
        same_config=same_config,
        independent_check=True,
        eligible=event["current"]
        and event["main_settings"]
        and same_config
        and (
            role == "base"
            or (
                role == "draft"
                and bool(changes)
                and type(condition.get("draft_revision")) is int
                and condition["draft_revision"] > 0
            )
        ),
    )
    return event


def pairs(executions):
    """All matching pairs, ordered by completion, most recent counterpart first."""
    results = []
    for pos, later in enumerate(executions):
        if not later["eligible"]:
            continue
        for earlier in reversed(executions[:pos]):
            if not earlier["eligible"]:
                continue
            both = {e["condition"]["role"]: e for e in (earlier, later)}
            if set(both) != {"base", "draft"}:
                continue
            left, right = both["base"], both["draft"]
            if left["condition"]["source_ref"].removesuffix("/base") != right["condition"][
                "source_ref"
            ].removesuffix("/draft"):
                continue
            results.append(
                {
                    "base": left["id"],
                    "draft": right["id"],
                    "revision": right["condition"]["draft_revision"],
                    "same_outer_limits": all(
                        left["resources"][k]["limits"] == right["resources"][k]["limits"]
                        for k in ("subject", "checker")
                    ),
                }
            )
    return results
