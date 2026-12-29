"""Offline author surrogate. Only real tool results can steer this demonstration."""

import json
from base64 import b64decode

from scion.tests.unit.proposal.test_hypothesis_research_session import _basis
from tools.p6_loop_evidence import require

QUESTION = "这类公开订单上，当前完整求解器的改进可以延续到什么范围？请自行决定研究什么、怎样检验及是否提交。"
REQUEST = {
    "wall_seconds": 15,
    "cpu_seconds": 10,
    "memory_bytes": 512 * 2**20,
    "output_bytes": 2**20,
}


def _write(kind, body):
    return {"action": "write_research", "kind": kind, "content": body}


def _input(instance):
    ctx = yield _write(
        "input", json.dumps(instance, ensure_ascii=False, allow_nan=False)
    )
    return _feedback(ctx)["ref"]


def _feedback(ctx):
    item = ctx["public_observation"]["tool_results"][-1]
    require(item["ok"], f"rejected public action: {item.get('reason_code')}")
    return item


def request(cases, ref):
    return {
        "action": "observe",
        "limits": REQUEST,
        "seed": cases.SEED,
        "public_args": cases.ARGS,
        "input_ref": ref,
    }


def _objective(page):
    require(
        page["ok"] and page["complete"] and page["via"] == "read_checker",
        "incomplete feedback",
    )
    check = json.loads(b64decode(page["data"], validate=True))
    require(
        check["consistency"] == check["feasibility"] == "pass", "unusable objective"
    )
    return check["recomputed_objective"]


def _compare(cases, ref, first):
    ctx = yield dict(request(cases, ref), mode="compare_sources", first_role=first)
    result = _feedback(ctx)
    require(
        result["reason_code"] == "COMPLETED" and len(result["runs"]) == 2,
        "partial pair",
    )
    received = {
        r["source_condition"]["role"]: _objective(r["readback"]) for r in result["runs"]
    }
    return received["base"], received["draft"]


def _hypothesis(cases):
    ctx = yield
    hypothesis = cases.hypothesis()
    (source,) = [
        r["ref"]
        for r in ctx["hypothesis_research"]["source_index"]
        if r["path"] == hypothesis["target_file"]
    ]
    yield {"action": "read_source", "ref": source}
    main = yield from _input(cases.instances()["A"])
    ctx = yield dict(
        request(cases, main),
        mode="subject_run",
        source_role="current",
        read_checker=True,
    )
    _objective(_feedback(ctx))
    ctx = yield _write("note", cases.PREDICTION + "\n" + cases.FALSIFICATION)
    basis = _basis(source)
    basis.update(
        observable_prediction=cases.PREDICTION,
        falsification_condition=cases.FALSIFICATION,
        material_delta=hypothesis["hypothesis_text"],
        alternatives_considered=["保留编辑基线，在同样的公开条件下比较。"],
    )
    yield {
        "action": "finalize_hypothesis",
        "hypothesis": hypothesis,
        "research_basis": basis,
        "handoff_refs": [_feedback(ctx)["ref"]],
    }


def _install(cases, *, adoption=None):
    patch = cases.patch(revised=adoption is None)
    ctx = yield {"action": "revise", "patch": patch}
    result = ctx["code_research"]["tool_results"][-1]
    require(result["ok"], f"failed to stage patch: {result.get('reason')}")
    action = {"action": "test_patch", "falsifier_source": cases.PROBE}
    if adoption:
        action["decision_note"] = adoption
    ctx = yield action
    test = ctx["code_research"]["tool_results"][-1]
    require(
        test["ok"] and test["outcome"] == test["falsifier_outcome"] == "passed",
        "development veto",
    )


def _code(cases, followup, first):
    ctx = yield
    (ref,) = ctx["research_handoff"]
    ctx = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}
    page = _feedback(ctx)
    require(page["complete"] and page["ref"] == ref, "incomplete handoff")
    note = b64decode(page["data"], validate=True).decode()
    yield from _install(cases, adoption=f"我采纳来自{ref}的待验判断。{note}")
    main = yield from _input(cases.instances()["A"])
    require(
        cases.evaluate(*(yield from _compare(cases, main, first))) == "supports",
        "failed anchor",
    )
    new = yield from _input(followup)
    base, draft = yield from _compare(cases, new, first)
    signal = cases.evaluate(base, draft)
    if signal == "supports":
        yield {"action": "ready", "decision_note": "后续订单结果与预测一致，保留本稿。"}
        return
    # No order id or preassigned label is consulted to pick an action.
    require(signal == "contradicts", "inconclusive comparison")
    ctx = yield _write("note", cases.REVISION)
    _feedback(ctx)
    yield from _install(cases)
    revised_base, revised = yield from _compare(cases, new, first)
    require(
        revised_base == base and cases.repaired(draft, revised, base),
        "repair not demonstrated",
    )
    control = yield from _input(cases.instances()["S"])
    for item in (control, main):
        require(
            cases.evaluate(*(yield from _compare(cases, item, first))) == "supports",
            "lost support",
        )
    yield {"action": "ready"}


def authors(cases, followup, first):
    def respond(actions):
        next(actions)

        def step(snapshot):
            try:
                return actions.send(snapshot.structured_context)
            except StopIteration as exc:
                raise AssertionError("unexpected extra scripted call") from exc

        return step

    return respond(_hypothesis(cases)), respond(_code(cases, followup, first))
