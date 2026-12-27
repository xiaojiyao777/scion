"""Separate engineering check. Read only the leading solution after the checker."""

import argparse
import codecs
import json
import os
import shutil
from base64 import b64decode
from functools import partial
from pathlib import Path

import pytest
from p6_counterevidence.exercise import checked_page, write
from scion.tests import test_research_investigation as fixture
from tools.p6_loop_evidence import binary, measure, read, require, same, timeline, tree

from . import exercise
from .cvrp_second import cases as delivery
from .warehouse import cases as loading

TASKS = {"cv": ("second-01", delivery), "wh": ("contrast-04", loading)}
PAGE = 4096
HEADER = '{"schema_version": 1, "outcome": "returned", "solution": '


def solution(page, ref):
    """For the two known public encoders only. Never treat a partial diagnostic as delivered."""
    raw = b64decode(page["data"], validate=True)
    size = page["total_bytes"]
    require(
        page["ok"] is True
        and page["ref"] == ref
        and page["encoding"] == "base64"
        and page["offset"] == 0
        and len(raw) == page["next_offset"] == min(PAGE, size)
        and page["complete"] is (size <= PAGE),
        "wrong output page",
    )
    text = codecs.getincrementaldecoder("utf-8")().decode(raw, final=page["complete"])
    require(text.startswith(HEADER), "unexpected result schema")
    body, end = json.JSONDecoder().raw_decode(text, len(HEADER))
    require(
        isinstance(body, dict) and text.startswith(', "reported_objective": ', end),
        "incomplete solution",
    )
    return body


def actions(p, case):
    inputs = case["inputs"]
    results = yield {
        "action": "read_research",
        "ref": exercise.A,
        "offset": 0,
        "length": 65536,
    }
    first = results[-1]
    require(
        first["complete"]
        and same(json.loads(b64decode(first["data"], validate=True)), inputs["A"]),
        "wrong A",
    )
    results = yield {
        "action": "write_research",
        "kind": "input",
        "content": json.dumps(inputs["F"]),
    }
    results = yield {
        "action": "observe",
        "mode": "subject_run",
        "source_role": "current",
        "input_ref": results[-1]["ref"],
        "seed": case["seed"],
        "public_args": case["args"],
        "limits": case["request"],
        "read_checker": True,
    }
    check = checked_page(results)
    ref = results[-2]["ref"].removesuffix("public.json") + "subject.result"
    require(ref in results[-2]["output_refs"], "missing subject ref")
    results = yield {"action": "read_research", "offset": 0, "length": PAGE, "ref": ref}
    TASKS[p][1].check("F", inputs["F"], solution(results[-1], ref), check)
    yield {
        "action": "conclude_research",
        "reason": "已核对本次公开检查值和解，未提出候选。",
        "note_refs": [],
    }


class Reader(exercise.Script):
    def __init__(self, p, case):
        self.actions = actions(p, case)
        self.calls = 0


def session(folder, original, p, case):
    wh = p == "wh"
    module = fixture.wh if wh else fixture.cv
    key = "WAREHOUSE_WORKSPACE" if wh else "CVRP_DIR"
    root = folder / "tree"
    shutil.copytree(original / "tree", root)
    spec = module._problem_v1().model_dump()
    spec["root_dir"] = str(root)
    spec["adapter"]["import_path"] = (
        f"scion.problems.{spec['id']}.research_orders:OrderAdapter"
    )
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(module, key, root)
        mp.setattr(module, "_problem_v1", lambda: module.ProblemSpecV1(**spec))
        mp.setattr(module, "_CountingMockLLM", lambda: Reader(p, case))
        mp.setattr(fixture, "QUESTION", case["question"])
        mp.setattr(
            fixture,
            "config",
            partial(
                fixture.config, checker_readback=True, bounded_subject_diagnostics=True
            ),
        )
        result = fixture.make_campaign(
            folder, mp, warehouse=wh, materials=False, cap=16
        ).run()
        require(
            result.completed and result.stop_reason == "research_concluded",
            result.to_projection(),
        )


def verify(folder, original, case, p):
    old = timeline(original / "campaign")
    log = timeline(folder / "campaign")
    before, m = measure(old, 4), measure(log, 3)
    end = len(log.turns)
    outputs = log.at(4).public_delta[0]["output_refs"]
    ref = "observation-000001/subject.result"
    size = len(binary(log.public, ref))
    streams = [r for r in outputs if r.endswith((".stdout", ".stderr"))]
    require(
        len(streams) == 4 and all(not binary(log.public, r) for r in streams),
        "unexpected streams",
    )
    require(
        same(
            read(old.public, "configuration.json"),
            read(log.public, "configuration.json"),
        )
        and tree(old.root, "champions/champion_v1")
        == tree(log.root, "champions/champion_v1")
        and all(
            same(getattr(m, k), getattr(before, k)) for k in ("condition", "budgets")
        )
        and (before.runner, before.checker, before.subject)
        == (m.runner, m.checker, m.subject)
        and same(m.condition["instance"], case["inputs"]["F"])
        and m.request["input_ref"] == log.at(3).public_delta[0]["ref"]
        and log.at(2).response["action"] == "write_research"
        and log.receipt(log.at(1), exercise.A) == 2
        and len(log.at(1).index) == 1
        and all(
            t.phase == "hypothesis"
            and t.ok
            and t.session == 1
            and t.question == case["question"]
            for t in log.turns.values()
        )
        and m.checker_ref == "observation-000001/checker.result"
        and m.receipt == 4
        and ref in outputs
        and end == 5
        and log.receipt(m.turn, ref) == (end if size <= PAGE else None)
        and log.at(4).response
        == dict(action="read_research", ref=ref, offset=0, length=PAGE)
        and same(
            solution(log.at(5).public_delta[0], ref), read(log.public, ref)["solution"]
        )
        and len(list(log.public.glob("observation-*"))) == 1,
        "changed conditions or incomplete delivery",
    )
    status = read(log.root, "status.json")["run_result"]
    require(
        status["evaluated_rounds"] == 0
        and status["stop_reason"] == "research_concluded"
        and log.at(end).response["action"] == "conclude_research",
        "wrong conclusion",
    )
    stats = read(log.public, "observation-000001/record.json")["usage"]
    observed = TASKS[p][1].check(
        "F",
        m.condition["instance"],
        read(log.public, ref)["solution"],
        read(log.public, m.checker_ref),
    )
    return dict(
        checker=m.receipt,
        solution=end,
        file_receipt=log.receipt(m.turn, ref),
        delivered=min(size, PAGE),
        size=size,
        pages=end - 4,
        wall=stats["total_wall_seconds"],
        cpu=stats["subject"]["cpu_seconds"] + stats["checker"]["cpu_seconds"],
        **observed,
    )


def check(root, run=False):
    if run:
        root.mkdir(mode=0o700)
        for name in ("pages.md", "pages.py"):
            write(root / name, binary(exercise.HERE, name))
    for name in ("pages.md", "pages.py"):
        require(
            binary(root, name) == binary(exercise.HERE, name), "readback check changed"
        )
    results = {}
    status = dict.fromkeys(TASKS, "not_run")
    for p, (source, task) in TASKS.items():
        try:
            base = root.parent / source
            original = base / (p + "-AFSA")
            case = read(base, "plan.json")["problems"][p]
            require(same(case["inputs"], task.instances()), "changed problem")
            if run:
                session(root / p, original, p, case)
            results[p] = verify(root / p, original, case, p)
        except Exception as exc:
            if run:
                status[p] = f"{type(exc).__name__}: {exc}"
                write(root / "status.json", status)
            raise
        status[p] = "complete"
    if run:
        write(root / "status.json", status)
        write(root / "result.json", results)
    require(
        same(status, read(root, "status.json"))
        and same(results, read(root, "result.json")),
        "different record",
    )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            check(args.folder.absolute(), args.mode == "run"),
            ensure_ascii=False,
            indent=2,
        )
    )
