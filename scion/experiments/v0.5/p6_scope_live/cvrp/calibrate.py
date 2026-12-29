"""Segmented offline, evaluator-only comparison. No generation or formal campaign."""

import argparse
import json
import os
import traceback
from base64 import b64decode
from dataclasses import asdict, replace
from pathlib import Path

from scion.core.models import PatchProposal
from scion.observation.sandbox import RunLimits
from scion.tests.test_observation_execution import CVRP, budget
from scion.tests.test_public_research_sessions import hypothesis
from scion.tests.test_research_continuity import make_controller
from tools.p6_loop_evidence import binary, read, require, same, tree

from . import cases

GRID = [(k, role) for k in "ASX" for role in ("base", "draft", "draft", "base")]
LIMITS = budget(
    per_action=RunLimits(15, 10, 512 * 2**20, 2**20, 16 * 2**20),
    checker=RunLimits(3, 2, 256 * 2**20, 65536, 2**20),
    max_subject_runs=12,
    max_checker_runs=12,
    max_actions_per_session=128,
    preparation_wall_seconds=2,
    total_wall_seconds=300,
    total_cpu_seconds=180,
    max_storage_bytes=256 * 2**20,
    max_read_bytes=65536,
    max_files_per_action=4000,
    max_source_bytes=64 * 2**20,
    max_input_bytes=2**18,
    max_search_scan_bytes=2**20,
)
TAIL = replace(
    LIMITS,
    max_subject_runs=10,
    max_checker_runs=10,
    max_actions_per_session=121,
    total_wall_seconds=270,
    total_cpu_seconds=160,
    max_storage_bytes=240 * 2**20,
)
TARGET = "policies/baseline_modules/construction.py"
HEAD = "def _clarke_wright_savings(instance, target_routes=None):\n"
REFERENCE = """    ids = list(instance.customer_ids)
    if (target_routes and 2 * target_routes == len(ids) <= 100
            and all(2 * instance.demand(i) == instance.capacity for i in ids)):
        from itertools import combinations
        left = set(ids)
        result = []
        for _, i, j in sorted((instance.distance(i, j), i, j)
                              for i, j in combinations(ids, 2)):
            if i in left and j in left:
                result.append(_Route(instance, [i, j]))
                left.difference_update((i, j))
        return _Solution(instance, result)
"""


def _source(role):
    files = {
        p.relative_to(CVRP).as_posix(): p.read_bytes()
        for p in (CVRP / "policies").rglob("*.py")
    }
    if role == "draft":
        text = files[TARGET].decode()
        require(text.count(HEAD) == 1, "unexpected base")
        files[TARGET] = text.replace(HEAD, HEAD + REFERENCE).encode()
    return files


def _save(folder, name, value):
    with (folder / name).open("x") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def _request(key, role):
    limits = asdict(LIMITS.per_action)
    limits.pop("scratch_bytes")
    return {
        "action": "observe",
        "mode": "subject_run",
        "source_role": role,
        "input_ref": f"materials/{2 + 'ASX'.index(key):06}.input",
        "public_args": cases.ARGS,
        "seed": cases.SEED,
        "limits": limits,
        "read_checker": True,
    }


def _inspect(root, number, common, offset=0):
    key, role = GRID[number - 1 + offset]
    case = cases.instances()[key]
    folder = root / "research" / f"observation-{number:06}"
    original = read(folder, "public.json")
    response = read(root, f"{number:02}.json")
    page = response.pop("readback")
    request = _request(key, role)
    ref = f"observation-{number:06}/checker.result"
    raw = binary(folder, "checker.result")
    require(
        same(response, dict(original, action="observe", ok=True))
        and original["reason_code"] == "COMPLETED"
        and original["data"] == "valid"
        and original["source_condition"]["role"] == role
        and original["usage"]["started_checkers"]
        == original["usage"]["started_subjects"]
        == 1
        and page["complete"]
        and page["ok"]
        and page["ref"] == ref
        and page["via"] == "read_checker"
        and page["offset"] == 0
        and page["next_offset"] == page["total_bytes"] == len(raw)
        and b64decode(page["data"], validate=True) == raw == page["text"].encode(),
        "incomplete comparison",
    )
    require(
        same(read(folder, "public_request.json"), request)
        and same(read(root / "research", request["input_ref"]), case)
        and same(read(folder, "input/instance.json"), case)
        and same(
            read(folder, "input/request.json"),
            {
                "schema_version": 1,
                "instance": case,
                "seed": cases.SEED,
                "public_args": cases.ARGS,
                "source_config": {},
            },
        ),
        "different request",
    )
    actual = read(folder, "record.json")
    source = {"role": role, "source_ref": f"session-000001/{role}"}
    session_source = dict(source, draft_revision=1) if role == "draft" else source
    require(
        same(actual["requested_limits"], asdict(LIMITS.per_action))
        and same(actual["source_condition"], source)
        and same(original["source_condition"], session_source)
        and tree(folder, "subject") == _source(role),
        "different solver or budget",
    )
    for name in ("runner", "checker"):
        src = tree(folder, name)
        require(src == common.setdefault(name, src), "runtime drift")
    for name in ("checker", "subject"):
        result = actual["usage"][name]
        limits = result["limits"]
        require(
            result["started"]
            and result["reason_code"] == "COMPLETED"
            and result["returncode"] == 0
            and same(limits, common.setdefault(name + "_limits", limits)),
            "different execution",
        )
    output = read(folder, "subject.result")
    solution = output["solution"]
    require(
        output["outcome"] == "returned"
        and same(
            read(folder, "checker_input/request.json"),
            {"instance": case, "solution": solution},
        ),
        "wrong checker input",
    )
    pairs, total = cases.check(case, solution, read(folder, "checker.result"))
    proof = common["evidence"][key]
    reference = role == "draft"
    require(
        pairs == proof["reference" if reference else "original"]
        and total == proof["costs"][int(reference)],
        "unexpected physical result",
    )
    return {
        "order": key,
        "role": role,
        "checker": f"{root.name}/research/{ref}",
        "distance": total,
    }


def _plan():
    return {
        "grid": GRID,
        "budget": asdict(LIMITS),
        "seed": cases.SEED,
        "args": cases.ARGS,
        "inputs": cases.instances(),
        "reference": REFERENCE,
    }


def _usage(root, count):
    usage = read(root / "research", "session-000001-index.json")["usage"]
    require(
        usage["started_subjects"] == usage["started_checkers"] == count
        and usage["started_analyses"] == 0
        and len(list((root / "research").glob("observation-*"))) == count,
        "accounting",
    )
    return usage


def _prefix(root, common):
    require(root.name == "cvrp02", "second segment required")
    first = root.with_name("cvrp01")
    usage = _usage(first, 2)
    require(
        same(read(first, "plan.json"), _plan())
        and read(first, "terminal.json") == ["completed", "failed"] + ["not_run"] * 10
        and binary(first, "failure.log").endswith(
            b"ValueError: different solver or budget\n"
        )
        and usage["wall_seconds"] <= 30
        and usage["cpu_seconds"] <= 20
        and sum(f.stat().st_size for f in first.rglob("*") if f.is_file())
        <= 16 * 2**20,
        "wrong interrupted calibration",
    )
    return [_inspect(first, n, common) for n in (1, 2)]


def _tail_plan():
    return dict(
        _plan(), previous="cvrp01", offset=2, grid=GRID[2:], budget=asdict(TAIL)
    )


def audit(root):
    root = Path(root)
    common = {"evidence": cases.validate()}
    rows = _prefix(root, common)
    require(
        same(read(root, "plan.json"), _tail_plan())
        and read(root, "terminal.json") == ["completed"] * 10,
        "incomplete calibration",
    )
    usage = _usage(root, 10)
    require(
        usage["wall_seconds"] <= TAIL.total_wall_seconds
        and usage["cpu_seconds"] <= TAIL.total_cpu_seconds
        and sum(f.stat().st_size for f in (root / "research").rglob("*") if f.is_file())
        <= TAIL.max_storage_bytes,
        "tail over budget",
    )
    return rows + [_inspect(root, n, common, offset=2) for n in range(1, 11)]


def run(root):
    common = {"evidence": cases.validate()}
    _prefix(root, common)
    root.mkdir(mode=0o700)
    _save(root, "plan.json", _tail_plan())
    terminal = ["not_run"] * 10
    try:
        code = _source("draft")[TARGET].decode()
        compile(code, TARGET, "exec")
        patch = PatchProposal(file_path=TARGET, action="modify", code_content=code)
        ctrl = make_controller(root, limits=TAIL, checker_readback=True)
        session = ctrl.open_session(
            phase="code",
            source_root=ctrl.source_roots[-1],
            initial_source=True,
            approved_hypothesis=hypothesis(TARGET),
        )
        try:
            for key, case in cases.instances().items():
                result = session.execute(
                    {
                        "action": "write_research",
                        "kind": "input",
                        "content": json.dumps(case, ensure_ascii=False),
                    }
                )
                _save(root, key + ".json", result)
                require(
                    result["ok"]
                    and result["ref"] == _request(key, "base")["input_ref"],
                    "wrong material",
                )
            for n, (key, role) in enumerate(GRID[2:], 1):
                terminal[n - 1] = "failed"
                kwargs = (
                    {"draft": patch, "draft_revision": 1} if role == "draft" else {}
                )
                result = session.execute(_request(key, role), **kwargs)
                _save(root, f"{n:02}.json", result)
                print(_inspect(root, n, common, offset=2), flush=True)
                terminal[n - 1] = "completed"
        finally:
            session.close()
    except BaseException:
        (root / "failure.log").write_text(traceback.format_exc())
        raise
    finally:
        _save(root, "terminal.json", terminal)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("remaining", "audit"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "remaining":
        run(args.root)
    print(json.dumps(audit(args.root), indent=2))
