"""One six-pair Warehouse calibration, or a read-only audit. Never call a model."""

import argparse
import json
import os
import traceback
from base64 import b64decode
from dataclasses import asdict
from pathlib import Path

from scion.core.models import HypothesisProposal, PatchProposal
from scion.observation.sandbox import RunLimits
from scion.tests.test_observation_execution import WAREHOUSE, budget
from scion.tests.test_research_continuity import make_controller
from tools.p6_loop_evidence import binary, read, require, same, tree

from . import cases, reference

CAP = budget(
    per_action=RunLimits(15, 10, 512 * 2**20, 2**20, 16 * 2**20),
    checker=RunLimits(3, 2, 256 * 2**20, 65536, 2**20),
    max_subject_runs=12,
    max_checker_runs=12,
    max_analysis_runs=1,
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
REQUEST = {k: v for k, v in asdict(CAP.per_action).items() if k != "scratch_bytes"}
TARGET = reference.TARGET
HERE = Path(__file__).resolve().parent
FILES = ("cases.py", "design.md", "calibrate.py", "reference.py")


def _store(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)


def _plan():
    cases.validate()
    return {
        "inputs": cases.instances(),
        "questions": {k: cases.question(k) for k in "OSX"},
        "pairs": [[k, first] for k in "ASX" for first in ("base", "draft")],
        "budget": asdict(CAP),
        "seed": cases.SEED,
        "args": cases.ARGS,
    }


def _arguments(ref):
    return {
        "action": "observe",
        "seed": cases.SEED,
        "limits": REQUEST,
        "public_args": cases.ARGS,
        "input_ref": ref,
    }


def _open(root):
    ctrl = make_controller(
        root,
        warehouse=True,
        limits=CAP,
        checker_readback=True,
        matched_observations=True,
        paired_observations=True,
    )
    source = ctrl.source_roots[-1]
    hypothesis = HypothesisProposal(
        hypothesis_text="Try the most even pallet split across two pickup groups.",
        change_locus="vehicle_level",
        action="modify",
        target_file=TARGET,
        predicted_direction="exploratory",
        target_weakness="A direct merge can be infeasible.",
        expected_effect="A balanced regrouping may reduce subcategory splits.",
    )
    draft = PatchProposal(
        file_path=TARGET,
        action="modify",
        code_content=reference.edited((source / TARGET).read_text()),
    )
    session = ctrl.open_session(
        phase="code",
        source_root=source,
        initial_source=True,
        approved_hypothesis=hypothesis,
    )
    return session, draft


def run(root):
    root.mkdir(mode=0o700)
    plan = _plan()
    _store(root / "plan.json", plan)
    for name in FILES:
        (root / name).write_bytes(binary(HERE, name))
    statuses = ["not_run"] * len(plan["pairs"])
    try:
        session, draft = _open(root)
        try:
            refs = {}
            for key, value in plan["inputs"].items():
                packet = session.execute(
                    {
                        "action": "write_research",
                        "kind": "input",
                        "content": json.dumps(value, ensure_ascii=False),
                    }
                )
                _store(root / f"{key}.input.json", packet)
                require(packet["ok"], "write rejected")
                refs[key] = packet["ref"]
            for n, (key, first) in enumerate(plan["pairs"], 1):
                statuses[n - 1] = "failed"
                request = dict(
                    _arguments(refs[key]), mode="compare_sources", first_role=first
                )
                packet = session.execute(request, draft=draft, draft_revision=1)
                _store(root / f"pair-{n}.json", packet)
                require(
                    packet["ok"]
                    and packet["reason_code"] == "COMPLETED"
                    and len(packet["runs"]) == 2,
                    "partial or rejected pair",
                )
                for side in packet["runs"]:
                    folder = (session.service.materials.root / side["ref"]).parent
                    objective = cases.check(
                        key,
                        read(folder, "subject.result")["solution"],
                        read(folder, "checker.result"),
                    )
                    _expected(key, side["source_condition"]["role"], objective)
                statuses[n - 1] = "completed"
        finally:
            session.close()
    except BaseException:
        (root / "failure.log").write_text(traceback.format_exc())
        raise
    finally:
        _store(root / "terminal.json", statuses)


def _expected(key, role, obj):
    gain = role == "draft" and key != "X"
    value = {
        "subcategory_splits": 1 if gain else 2,
        "total_cost": 6600 if gain else 6900,
    }
    require(same(obj, value), "unexpected objective")


def _physical(public, n, instance, role, side, request, snapshots):
    name = f"observation-{n:06d}"
    folder = public / name
    run, record = read(folder, "public.json"), read(folder, "record.json")
    page = side["readback"]
    condition = {"role": role, "source_ref": f"session-000001/{role}"}
    require(same(record["source_condition"], condition), "source selection")
    if role == "draft":
        condition["draft_revision"] = 1
    require(
        same(side, dict(run, action="observe", ok=True, readback=page))
        and same(run["source_condition"], condition)
        and run["ref"] == name + "/public.json"
        and run["request_ref"] == name + "/public_request.json"
        and same(read(folder, "public_request.json"), request)
        and run.get("match_ref") == request.get("match_ref")
        and all(
            item["reason_code"] == "COMPLETED"
            and item["data"] == "valid"
            and item["execution"] == "completed"
            and item["capture"] == "complete"
            for item in (run, record)
        ),
        "wrong observation",
    )
    expected = {
        "schema_version": 1,
        "instance": instance,
        "seed": cases.SEED,
        "public_args": cases.ARGS,
        "source_config": {"operator_selection": "registry"},
    }
    require(
        same(read(folder, "input/request.json"), expected)
        and same(read(folder, "input/instance.json"), instance),
        "wrong solver input",
    )
    subject = read(folder, "subject.result")
    require(
        subject["outcome"] == "returned"
        and same(
            read(folder, "checker_input/request.json"),
            {"instance": instance, "solution": subject["solution"]},
        ),
        "wrong checker input",
    )
    require(
        page["ok"]
        and page["via"] == "read_checker"
        and page["complete"]
        and page["ref"] == name + "/checker.result"
        and page["ref"] in run["output_refs"]
        and page["text"].encode()
        == binary(folder, "checker.result")
        == b64decode(page["data"], validate=True),
        "incomplete checker",
    )
    require(same(record["requested_limits"], asdict(CAP.per_action)), "request budget")
    for task, bound in (
        ("subject", RunLimits(10, 8, 512 * 2**20, 983040, 16 * 2**20)),
        ("checker", CAP.checker),
    ):
        cost = record["usage"][task]
        require(
            cost["started"]
            and cost["returncode"] == 0
            and cost["reason_code"] == "COMPLETED"
            and same(cost["limits"], asdict(bound)),
            "wrong effective budget",
        )
    source = tree(folder, "subject")
    require(
        sorted(source) == sorted(read(folder, "source_files.json")), "source inventory"
    )
    if not snapshots:
        snapshots["base"] = {p: binary(WAREHOUSE, p) for p in source}
        snapshots["draft"] = snapshots["base"] | {
            TARGET: reference.edited(snapshots["base"][TARGET].decode()).encode()
        }
        for name in ("runner", "checker"):
            snapshots[name] = tree(folder, name)
    require(
        source == snapshots[role]
        and all(tree(folder, x) == snapshots[x] for x in ("runner", "checker")),
        "different execution source",
    )
    return subject["solution"], read(folder, "checker.result")


def audit(root):
    root = Path(root)
    plan = _plan()
    require(
        all(binary(root, name) == binary(HERE, name) for name in FILES)
        and same(read(root, "plan.json"), plan)
        and read(root, "terminal.json") == ["completed"] * 6,
        "incomplete or changed calibration",
    )
    public = root / "research"
    usage = read(public, "session-000001-index.json")["usage"]
    require(
        usage["started_subjects"] == usage["started_checkers"] == 12
        and usage["started_analyses"] == 0,
        "wrong physical counts",
    )
    snapshots, rows = {}, []
    for i, (key, first) in enumerate(plan["pairs"], 1):
        ref = read(root, f"{key}.input.json")["ref"]
        instance = plan["inputs"][key]
        require(same(read(public, ref), instance), "wrong order")
        packet = read(root, f"pair-{i}.json")
        sides = packet["runs"]
        require(
            same(
                packet,
                {
                    "action": "observe",
                    "mode": "compare_sources",
                    "ok": True,
                    "reason_code": "COMPLETED",
                    "runs": sides,
                },
            ),
            "incomplete pair",
        )
        row = {"order": key, "first": first}
        for offset, (side, role) in enumerate(
            zip(sides, (first, "base" if first == "draft" else "draft"), strict=True)
        ):
            request = dict(
                _arguments(ref), mode="subject_run", source_role=role, read_checker=True
            )
            if offset:
                request["match_ref"] = sides[0]["ref"]
            sol, check = _physical(
                public, 2 * i - 1 + offset, instance, role, side, request, snapshots
            )
            obj = cases.check(key, sol, check)
            _expected(key, role, obj)
            row[role] = obj
        rows.append(row)
    return {"pairs": rows, "usage": usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "audit"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode == "run":
        run(args.directory)
    print(json.dumps(audit(args.directory), indent=2))
