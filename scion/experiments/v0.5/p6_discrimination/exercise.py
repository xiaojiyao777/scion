"""Offline only. Real public subjects and checkers, scripted H, read-only audit."""

import argparse
import json
import os
import shutil
from base64 import b64decode
from dataclasses import asdict
from functools import partial
from pathlib import Path

import pytest
from p6_counterevidence.conditions import ARGS, LIMITS, SEED, SOURCE_CONFIG
from p6_counterevidence.exercise import checked_page, write
from scion.observation.config import normalize_public_research
from scion.observation.material_prompt import HEADER
from scion.tests import test_research_investigation as fixture
from scion.tests.test_observation_execution import CHECK, RUN
from tools.p6_loop_evidence import binary, measure, read, require, same, timeline, tree
from tools.p6_order_question import order_research_input
from tools.p6_research_loop import acted

from .cvrp import cases as delivery
from .warehouse import cases as loading

PROBLEMS = {"cv": delivery, "wh": loading}
ORDERS = ("AFSA", "ASFA")
SCRIPT = "offline-script-discrimination"
A = "materials/000001.input"
HERE = Path(__file__).resolve().parent
FILES = (
    "exercise.py",
    "cvrp/cases.py",
    "warehouse/cases.py",
    "warehouse/design.md",
    "cvrp/design.md",
)


def plan():
    cases = {}
    for name, module in PROBLEMS.items():
        inputs, predictions = module.instances(), module.predictions()
        module.validate(inputs)
        require(set(inputs) == set(predictions) == set("AFS"), "wrong cases")
        for code, (left, right) in predictions.items():
            require(
                left and right and (left != right) == (code == "F"),
                "non-discriminating design",
            )
        cases[name] = {
            "inputs": inputs,
            "predictions": predictions,
            "question": f"{module.QUESTION}\n本题所说的订单是本次公开材料索引中 ref 为 {A} 的输入。",
            "seed": SEED,
            "args": ARGS[name],
            "request": LIMITS,
            "checker": asdict(CHECK),
        }
    return {"problems": cases, "slots": [f"{p}-{s}" for s in ORDERS for p in PROBLEMS]}


def steps(problem, order, inputs):
    results = yield {"action": "read_research", "ref": A, "offset": 0, "length": 65536}
    page = results[-1]
    require(
        page["complete"]
        and same(json.loads(b64decode(page["data"], validate=True)), inputs["A"]),
        "wrong starting order",
    )
    for code in order:
        ref = A
        if code != "A":
            results = yield {
                "action": "write_research",
                "kind": "input",
                "content": json.dumps(inputs[code]),
            }
            require(results[-1]["ok"], "write failed")
            ref = results[-1]["ref"]
        results = yield {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": ref,
            "public_args": ARGS[problem],
            "seed": SEED,
            "limits": LIMITS,
            "read_checker": True,
        }
        checked_page(results)
    yield {
        "action": "conclude_research",
        "reason": "仅记录本会话的公开测量，未提出候选。",
        "note_refs": [],
    }


class Script:
    model = SCRIPT

    def __init__(self, problem, order, inputs):
        self.actions = steps(problem, order, inputs)
        self.calls = 0

    def call_with_tool(self, prompt, tool, model, *, request_kind, system_blocks):
        require(
            request_kind == tool["name"] == "hypothesis_research_turn"
            and model == SCRIPT,
            "unexpected dispatch",
        )
        public = json.loads(prompt.rsplit(HEADER, 1)[1])["public_observation"]
        require(public["research_run"]["formal_stage_limit"] == 0, "wrong formal limit")
        self.calls += 1
        return self.actions.send(None if self.calls == 1 else public["tool_results"])


def session(folder, p, order, case):
    """Only the initial order enters the single-order adapter."""
    wh = p == "wh"
    module = fixture.wh if wh else fixture.cv
    key = "WAREHOUSE_WORKSPACE" if wh else "CVRP_DIR"
    source = getattr(module, key)
    root = folder / "tree"
    spec = module._problem_v1().model_dump()
    spec["root_dir"] = str(root)
    spec["adapter"]["import_path"] = (
        f"scion.problems.{spec['id']}.research_orders:OrderAdapter"
    )
    for item in source.rglob("*"):
        if not item.is_file() or not (
            item.suffix == ".py" or item.name == "registry.yaml"
        ):
            continue
        target = root / item.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, target)
    for rel in spec["development_regression_test_support_paths"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / rel, root / rel)
    (root / "data/research").mkdir(parents=True)
    write(root / "data/research/01.json", case["inputs"]["A"])
    script = Script(p, order, case["inputs"])
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(module, key, root)
        mp.setattr(module, "_problem_v1", lambda: module.ProblemSpecV1(**spec))
        mp.setattr(module, "_CountingMockLLM", lambda: script)
        mp.setattr(fixture, "QUESTION", case["question"])
        mp.setattr(
            fixture,
            "config",
            partial(
                fixture.config, checker_readback=True, bounded_subject_diagnostics=True
            ),
        )
        manager = fixture.make_campaign(
            folder, mp, warehouse=wh, materials=False, cap=16
        )
        result = manager.run()
        require(
            result.completed
            and result.stop_reason == "research_concluded"
            and result.evaluated_rounds == 0
            and manager._champion.version == 1
            and script.calls == 8,
            result.to_projection(),
        )


def inspect_session(folder, p, order, case, common):
    log = timeline(folder / "campaign")
    require(
        len(log.turns) == 8
        and all(
            t.phase == "hypothesis"
            and t.ok
            and t.session == 1
            and t.question == case["question"]
            for t in log.turns.values()
        ),
        "session mismatch",
    )
    config = asdict(normalize_public_research(read(log.public, "configuration.json")))
    require(
        config["public_observation_enabled"]
        and config["checker_readback"]
        and config["bounded_subject_diagnostics"]
        and not any(
            config[k]
            for k in (
                "research_materials_enabled",
                "counterevidence_guidance",
                "matched_observations",
                "public_abandon_note",
            )
        )
        and same(config["budget"]["per_action"], asdict(RUN))
        and same(config["budget"]["checker"], asdict(CHECK)),
        "configuration drift",
    )
    for n, f in enumerate(sorted((log.root / "llm_traces").glob("*.json")), 1):
        trace = read(f.parent, f.name)
        ctx = trace["structured_context"]
        run = ctx["public_observation"]["research_run"]
        require(
            trace["model"] == SCRIPT
            and run["formal_stage_limit"] == 0
            and run["provider_calls"]["cap"] == 16,
            "wrong mode",
        )
        if n == 1:
            task = order_research_input(
                PROBLEMS[p].QUESTION,
                ref=A,
                expected=binary(folder, "tree/data/research/01.json"),
                public=log.public,
                context=ctx,
            )
            require(
                task["current_question"] == case["question"]
                and len(log.at(1).index) == 1
                and log.receipt(log.at(1), A) == 2,
                "extra starting material or missing read",
            )
    result = read(log.root, "status.json")["run_result"]
    require(
        same(result, read(log.root, "campaign_summary.json")["run_result"])
        and result["evaluated_rounds"] == 0
        and result["stop_reason"] == "research_concluded"
        and acted(log, log.at(8)) == "conclude_research",
        "unexpected final disposition",
    )
    full = tree(log.root, "champions/champion_v1")
    require(len(list(log.public.glob("observation-*"))) == 4, "extra observations")
    rows = []
    for i, (code, n) in enumerate(zip(order, (2, 4, 6, 7), strict=True), 1):
        m = measure(log, n)
        ref = m.request["input_ref"]
        if code == "A":
            require(ref == A, "wrong anchor")
        else:
            t = log.at(n - 1)
            require(
                t.response["action"] == "write_research"
                and t.response["kind"] == "input"
                and log.after(t).public_delta[0]["ref"] == ref
                and binary(log.public, ref) == t.response["content"].encode(),
                "unbound variant",
            )
        expected = {
            "instance": case["inputs"][code],
            "seed": SEED,
            "public_args": ARGS[p],
            "source_config": SOURCE_CONFIG[p],
            "limits": LIMITS,
        }
        require(
            same(m.condition, expected)
            and m.source == "session-000001"
            and m.role == "current"
            and m.receipt == n + 1
            and m.checker_ref == f"observation-{i:06}/checker.result",
            "condition or readback mismatch",
        )
        snapshot = (full, m.subject, m.runner, m.checker, m.budgets)
        require(
            all(full.get(k) == b for k, b in m.subject.items())
            and snapshot == common.setdefault(p, snapshot),
            "different execution or budget",
        )
        raw = log.public / m.checker_ref.split("/")[0]
        stats = read(raw, "record.json")["usage"]
        observed = PROBLEMS[p].check(
            code,
            m.condition["instance"],
            read(raw, "subject.result")["solution"],
            read(raw, "checker.result"),
        )
        rows.append(
            dict(
                code=code,
                action=n,
                receipt=m.receipt,
                objective=m.objective,
                wall=stats["total_wall_seconds"],
                cpu=stats["subject"]["cpu_seconds"] + stats["checker"]["cpu_seconds"],
                **observed,
            )
        )
    return rows


def compare(predictions, sessions):
    require(set(sessions) == set(ORDERS), "missing sequence")
    for order, results in sessions.items():
        require("".join(r["code"] for r in results) == order, "changed sequence")
    outcomes = {}
    for code, (left, right) in predictions.items():
        values = {
            r["observed"]
            for rows in sessions.values()
            for r in rows
            if r["code"] == code
        }
        if len(values) > 1:
            verdict = "unstable"
        elif values == {left, right}:
            verdict = "both"
        elif left in values:
            verdict = "left"
        elif right in values:
            verdict = "right"
        else:
            verdict = "neither"
        outcomes[code] = {"observations": sorted(values), "verdict": verdict}
    passed = outcomes["F"]["verdict"] in ("left", "right") and all(
        outcomes[c]["verdict"] == "both" for c in "AS"
    )
    return {"separates_predictions": passed, "outcomes": outcomes}


def evaluate(root, manifest):
    common, rows = {}, {}
    for name in manifest["slots"]:
        p, order = name.split("-")
        rows[name] = inspect_session(
            root / name, p, order, manifest["problems"][p], common
        )
    return {
        "sessions": rows,
        "contrasts": {
            p: compare(
                manifest["problems"][p]["predictions"],
                {order: rows[p + "-" + order] for order in ORDERS},
            )
            for p in PROBLEMS
        },
    }


def run(root):
    root.mkdir(mode=0o700)
    manifest = plan()
    write(root / "plan.json", manifest)
    for rel in FILES:
        (root / "source" / rel).parent.mkdir(parents=True, exist_ok=True)
        write(root / "source" / rel, binary(HERE, rel))
    status = dict.fromkeys(manifest["slots"], "not_run")
    common = {}
    for name in status:
        p, order = name.split("-")
        case = manifest["problems"][p]
        try:
            session(root / name, p, order, case)
            inspect_session(root / name, p, order, case, common)
        except Exception as exc:
            status[name] = f"{type(exc).__name__}: {exc}"
            write(root / "status.json", status)
            raise
        status[name] = "complete"
    write(root / "status.json", status)
    write(root / "result.json", evaluate(root, manifest))


def audit(root):
    manifest = read(root, "plan.json")
    require(
        same(manifest, plan())
        and same(
            read(root, "status.json"), dict.fromkeys(manifest["slots"], "complete")
        ),
        "incomplete or changed plan",
    )
    for rel in FILES:
        require(
            binary(HERE, rel) == binary(root / "source", rel),
            "changed calibration code",
        )
    result = evaluate(root, manifest)
    require(same(result, read(root, "result.json")), "changed outcome")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "audit"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = args.folder.absolute()
    if args.mode == "run":
        run(root)
    print(json.dumps(audit(root)["contrasts"], ensure_ascii=False, indent=2))
