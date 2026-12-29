"""Use the existing serial P6 execution and retention path with isolated study limits."""

import json
import re
import signal
import sys

import launch
from custody import raw, read, require
from p6_choice_factorial import carrier as previous
from scope_plan import (
    CHECK,
    HERE,
    PYTHON,
    ROOT,
    plan,
    policy,
    prepare,
    private_module,
    save,
    settle,
    verify,
)
from supervisor import enable_batch_reaper
from tools.p6_loop_evidence import same

native = private_module(HERE.parent / "p6_inquiry_live/execution.py")
native.plan = plan
for name in ("check_argv", "check_plan", "storage_stop", "BUDGET", "CEILING", "SLOTS"):
    setattr(native, name, getattr(policy, name))
for name in ("check_slot", "no_run", "tally"):
    setattr(native, name, getattr(settle, name))
native._config = previous._config
native._account = previous._account


def visibility(p, row, config, report):
    previous._visibility(p, row, config, report)
    text = json.dumps(row["question"])
    for f in (p.output / "llm_traces").glob("*.json"):
        trace = read(f)
        require('"current_question":' + text in trace["user_prompt"])
        ctx = trace["structured_context"]
        # ContextManager also renders the current question as canonical H evidence.
        # A researcher can quote their question elsewhere, so check the fields.
        if trace["request_kind"].startswith("hypothesis"):
            (evidence,) = [
                json.loads(b["text"].partition("\n")[2])
                for b in trace["system_blocks"]
                if b["text"].startswith("## Direct V3 Canonical Hypothesis Evidence\n")
            ]
            require(
                same(ctx["research_question"], {"current_question": row["question"]})
                and same(evidence["research_question"], ctx["research_question"])
            )
        else:
            require("research_question" not in ctx)


native._visibility = visibility


class Originals(native.Originals):
    def __init__(self, root):
        super().__init__(root)
        for directory in (previous.HERE, HERE):
            self.program.update(
                {
                    p: raw(p)
                    for p in directory.rglob("*")
                    if p.suffix in {".py", ".sh", ".md"}
                    and not p.name.startswith("test_")
                    and (
                        root == ROOT
                        or directory == previous.HERE
                        or p.name
                        in {
                            "scope_plan.py",
                            "scope_batch.py",
                            "scope_rehearse.py",
                            "driver.sh",
                            "geometry.py",
                            "cases.py",
                        }
                    )
                }
            )


class Live(native.Batch):
    def supply(self, mode):
        if mode == "route":
            try:
                self.key = launch.credential()
            except Exception:  # noqa: BLE001 - fail closed for any credential loader failure
                # Auth errors must retain all six positions without logging the secret.
                self.halt("credential_unavailable")
                return
        return super().supply(mode)


class Exercise(native.Exercise):
    def command(self, row):
        require(self.root.parent == CHECK and self.key == "offline")
        _, env = native.Batch.command(self, row)
        env["SCION_BASE_URL"] = "http://127.0.0.1:1"
        return [
            PYTHON,
            "-B",
            str(HERE / "scope_rehearse.py"),
            self.root.name,
            row["run_ref"],
        ], env


def execute(args):
    require(sys.executable == PYTHON and __debug__)
    if args in (["--prepare"], ["--run"]):
        from scope_preflight import check, freeze

        root = ROOT
        if args == ["--prepare"]:
            freeze()
            return 0
        check()
        carrier = Live
    else:
        require(
            len(args) == 2
            and args[0] == "--rehearse"
            and re.fullmatch(r"carrier[0-9]+", args[1])
        )
        root = CHECK / args[1]
        prepare(root)
        save(
            root / "scripted.json",
            {"real_requests": 0, "synthetic_probe_and_replies": True},
        )
        carrier = Exercise
    enable_batch_reaper()
    verify(root)
    schedule = read(root / "run-plan.json")
    originals = Originals(root)
    policy.check_plan(schedule)
    require(same(schedule, plan(root)) and originals.check())
    key = None if carrier is Live else "offline"
    batch = carrier(root, schedule, key, originals, native.retain)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, batch.interrupt)
    end = batch.run()
    print(
        json.dumps(
            {
                k: end[k]
                for k in ("status", "started", "stop_reason", "generation_upper_bound")
            }
        )
    )
    return 0 if end["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(execute(sys.argv[1:]))
