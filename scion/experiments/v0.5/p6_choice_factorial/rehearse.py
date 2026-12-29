"""Real CLI, scripted tool calls only. Never dispatch to a provider."""

import json
import os
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

# The frozen runtime stays first. Only the operator needs the following readers.
BASE = Path(__file__).resolve().parent.parent
sys.path.extend(
    map(
        str,
        (
            BASE / "p6_inquiry_live",
            BASE / "p6_transfer_pilot",
            BASE,
            BASE.parents[1],
            BASE.parents[2],
        ),
    )
)

import scion.cli.main as cli
from factor_plan import CHECK, plan, require, save
from rehearse_cli import Exercise, check_import, content, note, read, result
from scion.proposal.engine.provider_call import ProviderCaller
from scion.proposal.llm.client import LLMClient
from scion.tests.test_public_research_outer import _basis
from typer.testing import CliRunner

AUDIT = "audit-only-stop"


def steps(script):
    row = script.row
    ctx = yield
    require(not check_import(row, ctx), "unexpected import")
    ctx = yield from script.read_orders(ctx, True)
    require(script.checks == ["pass"], "scripted subject failed")
    original = ctx["public_observation"]["tool_results"][-2]["ref"]
    ctx = yield note("H " + row["run_ref"])
    handoff = result(ctx)["ref"]
    ref = next(
        e["ref"]
        for e in ctx["hypothesis_research"]["source_index"]
        if e["path"] == script.script.hypothesis["target_file"]
    )
    yield {"action": "read_source", "ref": ref}
    submit = {
        "action": "finalize_hypothesis",
        "hypothesis": script.script.hypothesis,
        "research_basis": _basis(ref),
        "handoff_refs": [handoff],
    }
    submit["handoff_observations"] = [original]
    ctx = yield submit
    refs = {
        e["origin_ref"]: e["ref"]
        for e in ctx["research_material_index"]
        if e["ref"] in ctx["research_handoff"]
    }
    ctx = yield read(refs[handoff])
    require(content(ctx).decode() == "H " + row["run_ref"], "missing handoff")
    for path in script.script.extra_paths:
        yield {"action": "read_source", "path": path}
    ctx = yield {"action": "revise", "patch": script.script.patch}
    require(ctx["code_research"]["tool_results"][-1]["ok"], "draft")
    ctx = yield {"action": "test_patch"}
    require(ctx["code_research"]["tool_results"][-1]["outcome"] == "passed", "test")
    action = script.script.observe(ctx, "base")
    args = (
        {"time_limit_sec": 2, "max_iterations": 150}
        if script.script.warehouse
        else {"time_limit_sec": 0.25}
    )
    action.update(seed=29, public_args=args)
    action["limits"].update(wall_seconds=15, cpu_seconds=10, output_bytes=1048576)
    n, pair = row["arm"]
    private = "Private rehearsal only."
    if n == "1":
        action["decision_note"] = private
    if pair == "1":
        action.update(mode="compare_sources", first_role=action.pop("source_role"))
        ctx = yield action
        runs = result(ctx)["runs"]
        require(
            len(runs) == 2
            and all(
                json.loads(r["readback"]["text"])["feasibility"] == "pass" for r in runs
            ),
            "missing pair",
        )
    else:
        ctx = yield dict(action, read_checker=True)
        require(json.loads(content(ctx))["feasibility"] == "pass", "base")
        first = ctx["public_observation"]["tool_results"][-2]["ref"]
        ctx = yield {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "draft",
            "match_ref": first,
            "read_checker": True,
        }
        require(json.loads(content(ctx))["feasibility"] == "pass", "draft")
    require(
        (private in str(ctx["code_research"].get("decision_notes", []))) == (n == "1"),
        "note",
    )
    if script.formal:
        script.done = True
        yield {"action": "ready"}
        return
    ctx = yield {"action": "abandon", "reason": AUDIT}
    require(private not in str(ctx), "private note left C")
    script.done = True
    yield {"action": "conclude_research", "reason": "Scripted rehearsal only."}


def run(root, ref, formal):
    require(
        root.parent == CHECK
        and root.resolve() == root
        and Path.cwd() == root / "source",
        "rehearsal only",
    )
    require(Path(cli.__file__).is_relative_to(root / "source"), "unfrozen CLI")
    require(
        os.environ["SCION_API_KEY"] == "offline"
        and os.environ["SCION_BASE_URL"] == "http://127.0.0.1:1",
        "offline only",
    )
    (row,) = [r for r in plan(root)["sequential_runs"] if r["run_ref"] == ref]
    require(formal == (row["sequence"] <= 2), "unplanned screen")
    folder = root / "script" / ref
    script = Exercise(row, folder, formal)
    actions = steps(script)
    next(actions)
    dispatch = ProviderCaller.call

    def captured(caller, **kwargs):
        def reply(*args, **unused):
            snap = kwargs["snapshot"]
            try:
                script.turns += 1
                require(
                    script.turns < 32 and AUDIT not in snap.user_prompt,
                    "unexpected prompt",
                )
                return actions.send(snap.structured_context)
            except Exception:
                save(folder / "error.log", traceback.format_exc().encode())
                raise

        with patch.object(LLMClient, "_tool_call_once", reply):
            return dispatch(caller, **kwargs)

    with (
        patch.object(ProviderCaller, "call", captured),
        patch.object(
            LLMClient, "_tool_call_once", side_effect=AssertionError("unscripted")
        ),
    ):
        out = CliRunner().invoke(cli.app, row["argv"][4:])
    save(folder / "cli.log", out.output.encode())
    if out.exception and out.exit_code:
        raise out.exception
    require(out.exit_code == 0 and script.done, "unfinished rehearsal")
    save(
        folder / "observations.json",
        {"turns": script.turns, "real_requests": 0, "formal": formal},
    )


if __name__ == "__main__":
    require(sys.argv[3:] in ([], ["--formal"]), "invalid rehearsal arguments")
    run(CHECK / sys.argv[1], sys.argv[2], bool(sys.argv[3:]))
