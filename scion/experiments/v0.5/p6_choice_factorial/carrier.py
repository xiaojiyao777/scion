"""Bind the tested supervised inquiry carrier to the eight independent cells."""

import json
import re
import signal
import sys

import launch
from custody import child, raw, read, require
from factor_plan import (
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
from scion.observation.config import load_public_research
from supervisor import enable_batch_reaper
from tools.p6_loop_evidence import _receive, same, timeline

native = private_module(HERE.parent / "p6_inquiry_live/execution.py")
native.plan = plan
for name in ("check_argv", "check_plan", "storage_stop", "BUDGET", "CEILING", "SLOTS"):
    setattr(native, name, getattr(policy, name))
for name in ("check_slot", "no_run", "tally"):
    setattr(native, name, getattr(settle, name))
original_visibility = native._visibility


def _config(p, row):
    config = load_public_research(child(p.root / "inputs", row["arm"] + ".json"))
    require(config.matched_observations and config.checker_readback)
    require(config.paired_observations == (row["arm"][1] == "1"))
    require(not config.counterevidence_guidance and not config.public_abandon_note)
    return config.recorded_options()


# Same reconciliation as inquiry, except the per-N code limits.
def _account(p, row, evidence, metrics):
    out = p.output
    r = p.disposition
    require(
        not evidence["issues"]
        and evidence["terminal_projection_matches"] is True
        and evidence["trace_budget_matches"] is True
    )
    require(
        r["run_ref"] == row["run_ref"]
        and evidence["original_status"] == str(out / "status.json")
        and r["terminal_ref"]
        == evidence["original_summary"]
        == str(out / "campaign_summary.json")
    )
    require(
        r["trace_refs"] == list(map(str, sorted((out / "llm_traces").glob("*.json"))))
    )
    require(
        same(
            [read(child(out / "metrics", name)) for name in evidence["metric_refs"]],
            metrics,
        )
    )
    require(
        evidence["verification_diagnostic_refs"]
        == list(map(str, sorted((out / "metrics").glob("v8_failure_*.json"))))
    )
    require(
        same(
            read(out / "research_input.json"),
            {"current_question": row["question"], "observations": []},
        )
    )
    require(
        same(
            read(out / "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
    )
    require(
        same(
            read(out / "code_research_limits.json"),
            read(p.root / "inputs" / ("limits-" + row["arm"][0] + ".json")),
        )
    )
    require(
        same(
            read(out / "public_research/configuration.json"),
            _config(p, row),
        )
    )


def _visibility(p, row, config, report):
    original_visibility(p, row, config, report)
    log = timeline(p.output)
    n, paired = row["arm"]
    pages = 0
    for t, f in zip(
        log.turns.values(),
        sorted((p.output / "llm_traces").glob("*.json")),
        strict=True,
    ):
        ordinary_c = (
            t.phase == "code" and read(f)["request_kind"] == "code_research_turn"
        )
        require(("decision_note" in t.options) == (ordinary_c and n == "1"))
        require(
            ("first_role" in t.options)
            == (ordinary_c and paired == "1" and "latest_draft_patch" in t.state)
        )
        if t.phase != "code" or n == "0":
            require("decision_notes" not in t.state)
        for item in t.public_delta:
            if "runs" not in item or item.get("mode") != "compare_sources":
                continue
            prev = log.turns[t.number - 1]
            require(
                "first_role" in prev.options
                and prev.response["mode"] == "compare_sources"
            )
            first = prev.response["first_role"]
            require(1 <= len(item["runs"]) <= 2)
            for i, run in enumerate(item["runs"]):
                page = run.get("readback", {})
                if not page.get("ok"):
                    continue
                role = run["source_condition"]["role"]
                require(
                    role
                    == (first if not i else {"base": "draft", "draft": "base"}[first])
                )
                if i:
                    require(run["match_ref"] == item["runs"][0]["ref"])
                ref = run["ref"].removesuffix("public.json") + "checker.result"
                require(ref in run["output_refs"])
                _receive(
                    log, {}, t, page, ref, 0, min(t.limits["max_read_bytes"], 4096)
                )
                pages += int(page["complete"] and t.ok)
    report["paired_complete_pages"] = pages


native._config = _config
native._account = _account
native._visibility = _visibility


class Originals(native.Originals):
    def __init__(self, root):
        super().__init__(root)
        self.program.update(
            {p: raw(p) for p in HERE.rglob("*") if p.suffix in {".py", ".md", ".sh"}}
        )


class Exercise(native.Exercise):
    def command(self, row):
        require(self.root.parent == CHECK and self.key == "offline")
        _, env = native.Batch.command(self, row)
        env["SCION_BASE_URL"] = "http://127.0.0.1:1"
        args = [PYTHON, "-B", str(HERE / "rehearse.py"), self.root.name, row["run_ref"]]
        if row["sequence"] <= 2:
            args.append("--formal")
        return args, env


def execute(args):
    require(sys.executable == PYTHON and __debug__)
    if args in (["--prepare"], ["--run"]):
        from preflight_choice import check, freeze

        root = ROOT
        if args == ["--prepare"]:
            freeze()
            return 0
        check()
        carrier = native.Batch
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
    key = launch.credential() if carrier is native.Batch else "offline"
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
