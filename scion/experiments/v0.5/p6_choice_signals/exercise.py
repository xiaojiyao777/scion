"""Four scripted C sessions. Only the public solver and checker run for real."""

import argparse
import ast
import json
from dataclasses import asdict
from pathlib import Path
from shutil import copyfile

from p6_counterevidence.conditions import (
    ARGS,
    LIMITS,
    SEED,
    check_arithmetic,
    initial,
    objective,
)
from p6_counterevidence.evidence import condition, target
from p6_counterevidence.exercise import checked_page, write
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import PatchProposal
from scion.observation.material_prompt import HEADER
from scion.tests.test_observation_execution import CHECK
from scion.tests.test_paired_observations import PASS, revise, session, setup_case
from tools.p6_loop_evidence import binary, read, require, same, tree

PLAN = ["cv-AS", "cv-AF", "wh-AS", "wh-AF"]
PRIOR = "预计总量不变时目标不变。若两组实测目标相同，立即提交稿一。若不同，撤回仅看总量的预测，改稿复核分组容量。"
LIMIT = CodeResearchLimits(max_turns=9, max_decision_note_chars=250)
COUNTS = {"max_actions_per_session": 10, "max_subject_runs": 4, "max_checker_runs": 4}


def guard(problem, patch):
    old, new = {
        "cv": (
            "    return deadline_context.make_solution(solution.routes_as_tuples())",
            """    routes = solution.routes_as_tuples()
    demands = {n.id: n.demand for n in instance.nodes}
    if any(sum(demands[i] for i in route) > instance.capacity for route in routes):
        raise ValueError('route capacity exceeded')
    return deadline_context.make_solution(routes)""",
        ),
        "wh": (
            "        vehicle.vehicle_type = best_type",
            """        capacities = {name: cap for name, cap, _ in VEHICLE_TYPES_BY_CAPACITY}
        if total_pallets > capacities[best_type]:
            return solution
        vehicle.vehicle_type = best_type""",
        ),
    }[problem]
    require(patch.code_content.count(old) == 1, "target changed")
    return patch.code_content.replace(old, new)


def score(problem, pair):
    require(
        pair["mode"] == "compare_sources"
        and pair["ok"] is True
        and pair["reason_code"] == "COMPLETED",
        "incomplete pair",
    )
    base, draft = pair["runs"]
    require(
        base["source_condition"]["role"] == "base"
        and draft["source_condition"]["role"] == "draft"
        and draft["source_condition"]["draft_revision"] == 1
        and draft["match_ref"] == base["ref"],
        "wrong sides",
    )
    a, b = [objective(problem, checked_page([r, r["readback"]])) for r in (base, draft)]
    require(a == b and a[0] == 0 and type(a[1]) in (float, int), "not a valid control")
    return a[1]


def choose(first, second):
    return "ready" if first == second else "revise"


def action(problem, inputs, patch, n, public):
    if n == 1:
        return dict(revise(patch), decision_note=PRIOR)
    if n in (2, 8):
        return {"action": "test_patch"}
    if n in (3, 4):
        return {
            "action": "write_research",
            "kind": "input",
            "content": json.dumps(initial(problem, inputs[n - 3])),
        }
    if n in (5, 6):
        if n == 6:
            score(problem, public[2])
        return {
            "action": "observe",
            "mode": "compare_sources",
            "first_role": "base",
            "input_ref": public[n - 5]["ref"],
            "seed": SEED,
            "public_args": ARGS[problem],
            "limits": LIMITS,
        }
    if n == 7:
        a, b = [score(problem, pair) for pair in public[2:]]
        if choose(a, b) == "revise":
            return dict(
                revise(patch, guard(problem, patch)),
                decision_note=f"{a} 到 {b}，总量不足以预测目标，改稿复核分组容量。",
            )
        return {"action": "ready", "decision_note": f"{a} 到 {b}，本例保留原判断。"}
    require(n == 9, "unexpected response")
    return {"action": "ready"}


def delivered(turn):
    obj = json.loads(turn["user_prompt"].split(HEADER)[-1])["public_observation"]
    require(
        same(obj, turn["context"]["public_observation"]), "user projection mismatch"
    )
    return obj["tool_results"]


def run(folder, problem, inputs):
    c, patch, _, snapshot = setup_case(folder, warehouse=problem == "wh", **COUNTS)

    def respond(snap):
        turn = {
            "context": snap.structured_context,
            "user_prompt": snap.user_prompt,
            "system": snap.system_blocks,
            "tool": snap.provider_tool,
        }
        n = turn["context"]["code_research"]["turn_index"] + 1
        write(folder / f"turn-{n}.json", turn)
        raw = action(problem, inputs, patch, n, delivered(turn))
        write(folder / f"response-{n}.json", raw)
        return raw

    runner, _ = session(c, [respond] * 9, callback=PASS, limits=LIMIT)
    try:
        exported = runner.run(snapshot)
        write(
            folder / "export.json",
            {
                "path": exported.file_path,
                "source": exported.code_content,
                "actions": c.service.session_actions,
                "turns": runner.provider_calls_used,
            },
        )
    finally:
        c.close()
    require(not c.controller.failure_reason, "retention failed")


def verify(folder, problem, inputs, sources):
    out = read(folder, "export.json")
    expected = [target(problem, k)[1] for k in inputs]
    require(
        out["actions"] == 10 and out["turns"] == (7 if inputs == "AS" else 9),
        "unexpected usage",
    )
    public = folder / "research"
    require(len(list(public.glob("observation-*"))) == 4, "unexpected observations")
    base = binary(folder / "source", out["path"]).decode()
    patch = PatchProposal(
        file_path=out["path"], action="modify", code_content=base + "\n# trial\n"
    )
    turns = []
    for n in range(1, out["turns"] + 1):
        turn = read(folder, f"turn-{n}.json")
        state = turn["context"]["code_research"]
        rows = delivered(turn)
        raw = read(folder, f"response-{n}.json")
        require(
            state["turn_index"] == n - 1
            and same(raw, action(problem, inputs, patch, n, rows)),
            "script mismatch",
        )
        if n in (3, 7, 9):
            require(
                state["draft_revision"] == (2 if n == 9 else 1)
                and state["decision_notes"][0]["text"] == PRIOR,
                "missing prior or wrong revision",
            )
            test = [x for x in state["tool_results"] if x["action"] == "test_patch"][-1]
            require(
                test["outcome"] == "passed"
                and test["draft_revision"] == state["draft_revision"],
                "no current scripted pass",
            )
        turns.append(rows)
    scores = []
    for i, k in enumerate(inputs):
        pair = turns[5 + i][-1]
        require(
            len(turns[5 + i]) == 3 + i and same(pair, turns[6][2 + i]),
            "late or missing pair",
        )
        scores.append(score(problem, pair))
        case = condition(problem, k)
        for j, r in enumerate(pair["runs"]):
            ref = f"observation-{2 * i + j + 1:06d}"
            job = public / ref
            require(
                r["ref"] == ref + "/public.json"
                and r["readback"]["text"].encode() == binary(job, "checker.result"),
                "wrong checker",
            )
            req = read(job, "public_request.json")
            actual = read(job, "input/request.json")
            require(
                same(case, dict(actual_without_schema(actual), limits=req["limits"]))
                and same(read(public, req["input_ref"]), case["instance"])
                and req["input_ref"] == turns[6][i]["ref"],
                "condition changed",
            )
            usage = read(job, "record.json")["usage"]
            budgets = [usage[x]["limits"] for x in ("subject", "checker")]
            require(
                budgets[1] == asdict(CHECK)
                and all(
                    usage[x]["started"] and usage[x]["reason_code"] == "COMPLETED"
                    for x in ("subject", "checker")
                ),
                "bad execution",
            )
            version = (
                tree(job, "subject"),
                tree(job, "runner"),
                tree(job, "checker"),
                budgets,
            )
            require(
                version == sources.setdefault((problem, j), version)
                and version[0][out["path"]].decode()
                == (patch.code_content if j else base),
                "changed version",
            )
            check_arithmetic(
                problem,
                case["instance"],
                read(job, "subject.result")["solution"],
                read(job, "checker.result"),
            )
    require(
        scores == expected and sources[problem, 0][1:] == sources[problem, 1][1:],
        "unexpected signals or budgets",
    )
    changed = choose(*scores) == "revise"
    require(
        out["source"] == (guard(problem, patch) if changed else patch.code_content)
        and (ast.dump(ast.parse(out["source"])) != ast.dump(ast.parse(base)))
        == changed,
        "wrong export",
    )
    return {
        "scores": scores,
        "choice": choose(*scores),
        "revision": 2 if changed else 1,
        "turns": out["turns"],
    }


def actual_without_schema(actual):
    return {k: v for k, v in actual.items() if k != "schema_version"}


def batch(root, execute=False):
    if execute:
        root.mkdir(parents=True)
        write(
            root / "plan.json",
            {
                "slots": PLAN,
                "scripted_development": True,
                "limits": LIMIT.to_primitive(),
                "counts": COUNTS,
            },
        )
        for name in ("README.md", "exercise.py"):
            copyfile(Path(__file__).with_name(name), root / name)
    require(read(root, "plan.json")["slots"] == PLAN, "plan changed")
    states = dict.fromkeys(PLAN, "not_run")
    sources = {}
    for key in PLAN:
        problem, inputs = key.split("-")
        folder = root / key
        try:
            if execute:
                run(folder, problem, inputs)
            states[key] = verify(folder, problem, inputs, sources)
        except BaseException as exc:
            if execute:
                states[key] = {"failed": repr(exc)}
                write(root / "results.json", states)
            raise
    if execute:
        write(root / "results.json", states)
    require(same(read(root, "results.json"), states), "altered settlement")
    return states


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "check"])
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(batch(args.root, args.mode == "run"), indent=2))
