"""Script-only H, real public solver and checker. No provider connection."""

import argparse
import json
import os
import shutil
import traceback
from base64 import b64decode
from dataclasses import asdict
from functools import partial
from pathlib import Path

import pytest
from scion.observation.material_prompt import HEADER
from scion.observation.sandbox import ObservationSandbox
from scion.observation.session import COUNTEREVIDENCE_GUIDE
from scion.tests import test_research_investigation as fixture
from scion.tests.test_observation_execution import (
    CHECK,
    CvrpPublicObservationProvider,
    WarehousePublicObservationProvider,
)
from tools.p6_loop_evidence import read, require, same

from .conditions import ARGS, LIMITS, SEED, initial, intervention, objective
from .evidence import PLAN, SCRIPT, audit


def write(path, value):
    with path.open("xb") as stream:
        if not isinstance(value, bytes):
            value = (
                json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
            ).encode()
        stream.write(value)


def checked_page(results):
    run, page = results[-2:]
    require(run["action"] == "observe" and run["data"] == "valid", "no measured result")
    require(
        page.get("via") == "read_checker"
        and page.get("ok") is True
        and page["complete"] is True
        and page["offset"] == 0
        and page["ref"] == run["ref"].removesuffix("public.json") + "checker.result"
        and page["ref"] in run["output_refs"],
        "no complete checker in the next prompt",
    )
    raw = b64decode(page["data"], validate=True)
    require(
        page["text"].encode() == raw and page["total_bytes"] == len(raw),
        "incomplete checker",
    )
    return json.loads(raw)


def actions(problem, pair):
    """Only the delivered observations decide whether to make an intervention."""

    def put(value):
        results = yield {
            "action": "write_research",
            "kind": "input",
            "content": json.dumps(value),
        }
        require(results[-1]["ok"] is True, "write rejected")
        return results[-1]["ref"]

    def solve(ref):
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
        return objective(problem, checked_page(results))

    instances = [initial(problem, code) for code in pair]
    refs = []
    for data in instances:
        refs.append((yield from put(data)))
    explanation = (
        "客户位置与需求多重集未变，预计两车路线仍可保持原距离。"
        if problem == "cv"
        else "整板和箱子总数未变，预计单车合装仍可使用同价车型。"
    )
    results = yield {
        "action": "write_research",
        "kind": "note",
        "content": explanation + "计划比较两单后结束。",
    }
    prior = results[-1]["ref"]
    scores = []
    for ref in refs:
        scores.append((yield from solve(ref)))
    changed = scores[0] != scores[1]
    contrast = (
        "不能忽略同侧需求分布。只放宽距离较高一单的容量，看是否恢复原距离。"
        if problem == "cv"
        else "箱子按单折托可能越过车型容量。保留高价单的箱数，只减一整板，看能否恢复原价。"
    )
    results = yield {
        "action": "write_research",
        "kind": "note",
        "supersedes_ref": prior,
        "content": f"两次实收目标依次为 {scores}。"
        + (
            "结果与同值预期冲突。" + contrast
            if changed
            else "本次结果印证了同值预期，不能据此外推。"
        ),
    }
    update = results[-1]["ref"]
    reason = "在这两个输入上目标相同，保留当前判断。"
    if changed:
        data = intervention(problem, instances[scores.index(max(scores))])
        ref = yield from put(data)
        value = yield from solve(ref)
        reason = f"改变一个因素后实收目标 {value}。" + (
            "恢复了较低的目标，尚不能排除其他解释。"
            if value == min(scores)
            else "没有恢复较低的目标。"
        )
    yield {"action": "conclude_research", "reason": reason, "note_refs": [update]}


class Script:
    """The real trace writer records the rendered prompt and these mock replies."""

    model = SCRIPT

    def __init__(self, problem, pair):
        self.steps = actions(problem, pair)
        self.calls = 0

    def call_with_tool(self, prompt, tool, model, *, request_kind, system_blocks):
        require(
            request_kind == tool["name"] == "hypothesis_research_turn",
            "unexpected action",
        )
        require(
            model == SCRIPT and COUNTEREVIDENCE_GUIDE in prompt,
            "missing optional guidance",
        )
        public = json.loads(prompt.rsplit(HEADER, 1)[1])["public_observation"]
        require(
            public["research_run"]["formal_stage_limit"] == 0, "wrong formal allowance"
        )
        self.calls += 1
        return self.steps.send(None if self.calls == 1 else public["tool_results"])


def session(folder, problem, pair):
    script = Script(problem, pair)
    with pytest.MonkeyPatch.context() as mp:
        module = fixture.cv if problem == "cv" else fixture.wh
        mp.setattr(module, "_CountingMockLLM", lambda: script)
        mp.setattr(
            fixture,
            "config",
            partial(
                fixture.config,
                counterevidence_guidance=True,
                checker_readback=True,
                bounded_subject_diagnostics=True,
            ),
        )
        manager = fixture.make_campaign(
            folder, mp, warehouse=problem == "wh", materials=False
        )
        result = manager.run()
        require(
            result.completed and result.stop_reason == "research_concluded",
            result.to_projection(),
        )
        require(
            result.evaluated_rounds == 0 and manager._champion.version == 1,
            "unexpected formal change",
        )


def recheck(folder, problem, pair):
    """Rerun only the frozen checker on the unmodified A solution and other input."""
    public = folder / "campaign/public_research"
    original = public / f"observation-{pair.index('A') + 1:06d}"
    other = public / f"observation-{2 - pair.index('A'):06d}"
    job = folder / "transfer"
    (job / "empty").mkdir(parents=True)
    (job / "input").mkdir()
    write(
        job / "input/request.json",
        {
            "instance": read(other, "input/instance.json"),
            "solution": read(original, "subject.result")["solution"],
        },
    )
    provider = (
        CvrpPublicObservationProvider
        if problem == "cv"
        else WarehousePublicObservationProvider
    )
    spec = provider().describe()
    result = ObservationSandbox().run(
        subject=job / "empty",
        runtime=original / "checker",
        inputs=job / "input",
        module=spec.checker_module,
        mode="checker",
        limits=CHECK,
        dependencies=spec.checker_dependencies,
    )
    usage = asdict(result)
    for key in ("stdout", "stderr", "result"):
        write(job / key, usage.pop(key))
    write(job / "process.json", usage)
    require(result.reason_code == "COMPLETED", result.reason_code)


def run(root):
    root.mkdir(mode=0o700)
    write(root / "plan.json", PLAN)
    here = Path(__file__).resolve().parent
    (root / "source").mkdir()
    for path in [
        *here.glob("*.py"),
        here.parents[2] / "design/v0.5/v0.5-p6-counterevidence.md",
    ]:
        shutil.copyfile(path, root / "source" / path.name)
    status = {slot: "not_run" for slot in PLAN}
    try:
        for slot, row in PLAN.items():
            status[slot] = "session_started"
            session(root / slot, **row)
            status[slot] = "checker_started"
            recheck(root / slot, **row)
            status[slot] = "completed"
            print(slot, status[slot], flush=True)
        report = audit(root)
        write(root / "results.json", report)
        return report
    except BaseException:
        write(root / "failure.log", traceback.format_exc().encode())
        raise
    finally:
        write(root / "positions.json", status)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "check"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.absolute()
    if args.mode == "run":
        report = run(root)
    else:
        report = audit(root)
        require(same(read(root, "results.json"), report), "report mismatch")
        require(
            read(root, "positions.json") == dict.fromkeys(PLAN, "completed"),
            "incomplete allocation",
        )
    print(json.dumps(report["totals"], indent=2))
    require(report["totals"]["calibrated"] == 8, "unresolved contrasts")


if __name__ == "__main__":
    main()
