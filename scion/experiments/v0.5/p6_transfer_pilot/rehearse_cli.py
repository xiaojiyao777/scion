"""Rehearsal only. Script authorship is distinct from real solver and checker execution."""

import json
import os
import sys
import time
import traceback
from base64 import b64decode
from pathlib import Path
from unittest.mock import patch

import scion.cli.main as cli
from limits import check_slot
from pilot_plan import CHECK, plan, require, save, verify
from scion.proposal.context_snapshot import validate_public_research_projection
from scion.proposal.engine.provider_call import ProviderCaller
from scion.proposal.llm.client import LLMClient
from scion.tests import (
    test_cvrp_direct_outer_smoke as cv,
)
from scion.tests import (
    test_warehouse_direct_outer_smoke as wh,
)
from scion.tests.test_public_research_outer import ResearchScript, _basis
from typer.testing import CliRunner


def read(ref):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": 65536}


def note(text):
    return {"action": "write_research", "kind": "note", "content": text}


def result(context):
    return context["public_observation"]["tool_results"][-1]


def content(context):
    item = result(context)
    require(item.get("complete"), "incomplete page")
    return b64decode(item["data"])


def materials(context, kind):
    return [e for e in context["research_material_index"] if e["kind"] == kind]


def check_import(row, context):
    imported = [
        e
        for e in context["research_material_index"]
        if e.get("origin_scope", "").startswith("import-")
    ]
    if not row["imported"]:
        require(not imported, "unassigned history")
        return []
    source = Path(row["previous_library"])
    old = json.loads((source / "index.json").read_bytes())["entries"]
    mapping = {e["ref"]: new["ref"] for e, new in zip(old, imported, strict=True)}
    for entry, new in zip(old, imported, strict=True):
        before = (source / entry["ref"]).read_bytes()
        after = (
            Path(row["campaign_dir"]) / "public_research" / new["ref"]
        ).read_bytes()
        require(
            before == after
            and len(after) == new["bytes"] == entry["bytes"]
            and new["kind"] == entry["kind"]
            and new["origin_ref"] == entry["origin_ref"]
            and new["reference_origins"][-1]["ref"] == entry["ref"]
            and new["dependencies"] == [mapping[d] for d in entry["dependencies"]]
            and new.get("supersedes_ref") == mapping.get(entry.get("supersedes_ref")),
            "import drift",
        )
    return imported


class Exercise:
    def __init__(self, row, folder, formal):
        self.formal = formal
        self.row, self.folder = row, folder
        host = cv if row["problem"] == "cvrp" else wh
        self.script = ResearchScript(
            host._hypothesis_response(), host._patch_response(), host is wh
        )
        files = sorted((Path(row["initial_tree_ref"]) / "data/research").glob("*.json"))
        self.cases = {
            f"materials/{i:06}.input": json.loads(p.read_bytes())
            for i, p in enumerate(files, 1)
        }
        self.h, self.c = self.hypothesis(), self.code()
        next(self.h)
        next(self.c)
        self.turns = 0
        self.done = False
        self.n_import = 0
        self.checks = []

    def step(self, snapshot, phase):
        self.turns += 1
        require(self.turns <= 48, "unexpected extra turn")
        ctx = snapshot.structured_context
        save(
            self.folder / f"{self.turns:02}-{phase}.json",
            {
                "context": ctx,
                "prompt": snapshot.user_prompt,
                "tool": snapshot.provider_tool,
                "system": snapshot.system_blocks,
            },
        )
        validate_public_research_projection(ctx, phase=phase)
        run = ctx["public_observation"]["research_run"]
        require(
            run["current_question"] == self.row["question"]
            and run["formal_stage_limit"] == 1
            and run["provider_calls"]["cap"] == 144
            and run["run_intent"] == "investigation",
            "scope",
        )
        local = [
            e["ref"]
            for e in materials(ctx, "input")
            if e["phase"] == "public" and "origin_scope" not in e
        ]
        require(local == list(self.cases), "unexpected public order list")
        require(
            "audit-only-stop" not in snapshot.user_prompt
            and self.row["cwd"] not in snapshot.user_prompt,
            "private replay",
        )
        if phase == "code":
            require(
                all(
                    "origin_scope" not in e and not e["ref"].startswith("continuity/")
                    for e in ctx["research_material_index"]
                ),
                "C history",
            )
        response = (self.h if phase == "hypothesis" else self.c).send(ctx)
        save(self.folder / f"{self.turns:02}-action.json", response)
        return response

    def read_orders(self, context, execute):
        for ref, expected in self.cases.items():
            context = yield read(ref)
            require(json.loads(content(context)) == expected, "changed order")
            if execute:
                action = self.script.observe(context, "current")
                args = (
                    {"time_limit_sec": 2, "max_iterations": 150}
                    if self.script.warehouse
                    else {"time_limit_sec": 0.25}
                )
                action["limits"].update(
                    wall_seconds=15, cpu_seconds=10, output_bytes=1048576
                )
                context = yield dict(
                    action, seed=29, public_args=args, input_ref=ref, read_checker=True
                )
                page = result(context)
                if page.get("reason_code") == "SUBJECT_ERROR":
                    self.checks.append("subject_error")
                    continue
                require(
                    page.get("via") == "read_checker" and page.get("complete"),
                    f"no checker {page.get('reason_code')}",
                )
                feasible = json.loads(content(context))["feasibility"]
                require(feasible in {"pass", "fail"}, "unchecked")
                self.checks.append(feasible)
        return context

    def read_analysis(self, ctx, ref, imported):
        old = ctx["research_material_index"]
        rows = {
            e["ref"]: e
            for e in old
            if e.get("origin_scope", "").startswith("import-") == imported
        }
        (analysis,) = [
            e
            for e in rows.values()
            if e["kind"] == "observation" and e["phase"] == "code"
        ]
        dependencies = [rows[dep] for dep in analysis["dependencies"]]
        (original,) = [
            d
            for d in dependencies
            if d["kind"] == "note" and d["phase"] == "hypothesis"
        ]
        ctx = yield read(original["ref"])
        require(content(ctx).decode() == "H " + ref, "unresolved handoff")
        return ctx

    def hypothesis(self):
        ctx = yield
        require(not ctx["hypothesis_research"]["history_index"], "ordinary history")
        imported = check_import(self.row, ctx)
        self.n_import = len(imported)
        if self.row["imported"]:
            prior = Path(self.row["previous_library"]).parents[1].name
            old = [e for e in imported if e["kind"] == "note" and e["phase"] == "code"]
            require(len(old) == 1, "wrong number of C notes")
            ctx = yield read(old[0]["ref"])
            require(content(ctx).decode() == "C " + prior, "wrong predecessor")
            ctx = yield from self.read_analysis(ctx, prior, True)
        ctx = yield from self.read_orders(ctx, True)
        ctx = yield note("H " + self.row["run_ref"])
        handoff = result(ctx)["ref"]
        ref = next(
            e["ref"]
            for e in ctx["hypothesis_research"]["source_index"]
            if e["path"] == self.script.hypothesis["target_file"]
        )
        yield {"action": "read_source", "ref": ref}
        ctx = yield {
            "action": "finalize_hypothesis",
            "hypothesis": self.script.hypothesis,
            "research_basis": _basis(ref),
            "handoff_refs": [handoff],
        }
        local = [
            e
            for e in materials(ctx, "note")
            if e["phase"] == "code"
            and not e.get("origin_scope", "").startswith("import-")
        ]
        require(len(local) == 1, "lost current C note")
        ctx = yield read(local[0]["ref"])
        require(content(ctx).decode() == "C " + self.row["run_ref"], "C to H")
        yield from self.read_analysis(ctx, self.row["run_ref"], False)
        self.done = True
        yield {"action": "conclude_research", "reason": "Scripted rehearsal only."}

    def code(self):
        ctx = yield
        ctx = yield read(ctx["research_handoff"][0])
        require(content(ctx).decode() == "H " + self.row["run_ref"], "H to C")
        yield from self.read_orders(ctx, False)
        handoff = ctx["research_handoff"][0]
        ctx = yield {
            "action": "write_research",
            "kind": "script",
            "content": "from scion.observation.wire import emit, read_request\nemit({'inputs':len(read_request()['instance'])})\n",
        }
        ctx = yield {
            "action": "observe",
            "mode": "analysis",
            "script_ref": result(ctx)["ref"],
            "input_refs": [handoff],
            "limits": self.script.observe(ctx, "base")["limits"],
        }
        require(result(ctx).get("reason_code") == "COMPLETED", "C analysis failed")
        yield {**note("C " + self.row["run_ref"]), "supersedes_ref": handoff}
        if not self.formal:
            yield {"action": "abandon", "reason": "audit-only-stop"}
            return
        for path in self.script.extra_paths:
            yield {"action": "read_source", "path": path}
        ctx = yield {"action": "revise", "patch": self.script.patch}
        require(ctx["code_research"]["tool_results"][-1]["ok"], "draft")
        ctx = yield {"action": "test_patch"}
        require(ctx["code_research"]["tool_results"][-1]["outcome"] == "passed", "test")
        self.done = True
        yield {"action": "ready"}


def run(root, row, formal):
    folder = root / "private/script" / row["run_ref"]
    script = Exercise(row, folder, formal)
    require(
        not Path(row["campaign_dir"]).exists() and not folder.exists(),
        "already attempted",
    )
    dispatch = ProviderCaller.call

    def captured(caller, **kwargs):
        def reply(*args, **unused):
            try:
                phase = {
                    "hypothesis_research_turn": "hypothesis",
                    "code_research_turn": "code",
                }[kwargs["request_kind"]]
                return script.step(kwargs["snapshot"], phase)
            except Exception:
                save(folder / "error.log", traceback.format_exc().encode())
                raise

        with patch.object(LLMClient, "_tool_call_once", reply):
            return dispatch(caller, **kwargs)

    env = dict(
        row["environment"], SCION_API_KEY="offline", SCION_BASE_URL="http://127.0.0.1:1"
    )
    start = time.monotonic()
    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(ProviderCaller, "call", captured),
        patch.object(
            LLMClient, "_tool_call_once", side_effect=AssertionError("unscripted")
        ),
    ):
        out = CliRunner().invoke(cli.app, row["argv"][4:])
    elapsed = time.monotonic() - start
    save(folder / "cli.log", out.output.encode())
    if out.exception and out.exit_code:
        print(out.output[-900:])
        raise out.exception
    require(out.exit_code == 0 and script.done, "unfinished rehearsal")
    campaign = Path(row["campaign_dir"])
    terminal = json.loads((campaign / "status.json").read_bytes())["run_result"]
    require(
        terminal
        == json.loads((campaign / "campaign_summary.json").read_bytes())["run_result"]
        and terminal["stop_reason"]
        == ("formal_stage_limit_reached" if formal else "research_concluded"),
        "bad terminal",
    )
    account, evidence, metrics, stop = check_slot(row, out.exit_code, elapsed)
    save(
        folder / "accounting.json",
        {"account": account, "evidence": evidence, "metrics": metrics, "stop": stop},
    )
    require(
        not stop and account["costs"]["physical_calls"] == script.turns,
        f"accounting: {stop}",
    )
    record = {
        "slot": row["run_ref"],
        "orders": len(script.cases),
        "checks": script.checks,
        "imported": script.n_import,
        "scripted_turns": script.turns,
        "stop": terminal["stop_reason"],
        "dispatches": 0,
    }
    save(folder / "observations.json", record)
    print(record, flush=True)
    return record


def main(root, formal):
    require(
        Path(cli.__file__).is_relative_to(root / "source")
        and Path.cwd() == root / "source",
        "unfrozen CLI",
    )
    verify(root, "rehearsal")
    results = [
        run(root, row, formal)
        for row in plan(root)["sequential_runs"]
        if not formal or row["sequence"] in {1, 4}
    ]
    verify(root, "rehearsal")
    save(root / "private/cli.json", results)


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[2:] in ([], ["--formal"]), "unknown mode")
    main(CHECK / sys.argv[1], bool(sys.argv[2:]))
