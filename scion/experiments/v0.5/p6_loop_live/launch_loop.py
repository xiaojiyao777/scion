"""Freeze, audit or start only the prospective eight-slot P6 investigation."""

import os
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from loop_checks import hc
from loop_study import HERE, OFFLINE, REV, ROOT, allocation, study
from tools.p6_shared_proxy import _shared_stop, guarded_options, run_guarded_batch

GIB = 2**30
RULES = {
    "min_free_bytes": 8 * GIB,
    "prelaunch_free_bytes": 20 * GIB,
    "per_slot_reserve_bytes": 3 * GIB // 2,
    "min_free_inodes": 100000,
    "additional_health_dispatches": 1,
    "independent_confirmations": 0,
}


def designs():
    repo = HERE.parents[3]
    yield repo / "scion/docs/experiments/v0.5/v05-p6-loop-preregistration-20261226.md"
    yield repo / "scion/design/v0.5/v0.5-p6-research-loop.md"
    for directory, names in [
        (
            "p6_loop_live",
            "loop_study.py loop_orders.py loop_orders.md rubric.md packet_loop.py preview_loop.py loop_checks.py launch_loop.py dispatch_loop.sh",
        ),
        ("p6_choice_live", "qualify.py choice_study.py orders.py"),
        ("p6_handoff", "dispatch.py handoff_plan.py hc_check.py measurements.py preview.py"),
        ("p6_transfer", "study.py launch.py exposure.py"),
        ("p6_focus_live", "exposure_check.py exercise.py"),
        ("p6_code_choice", "exercise.py replay.py"),
        ("p6_inquiry", "replay_index.py"),
        ("p6_focus", "focus.py"),
    ]:
        for name in names.split():
            yield HERE.parent / directory / name
    for name in (
        "p6_loop_evidence.py",
        "p6_research_loop.py",
        "p6_material_reuse.py",
        "p6_order_question.py",
        "p7_confirmation_audit.py",
    ):
        yield repo / "scion/tools" / name
    yield ROOT / "operator/serial_carrier.py"
    yield OFFLINE / "allocation.json"
    yield OFFLINE / "hc/passed.json"
    yield ROOT / "private/preflight-exposure.json"
    yield ROOT / "private/rehearsals.json"


def snapshot_name(file):
    # Different packages contain exercise.py. Retain its original package in each name.
    return file.parent.name + "--" + file.name


def verify(h, dispatch, plan):
    import preview_loop

    assert (
        h.ROOT == ROOT and h.REV == REV and Path(dispatch.carrier.__file__) == h.OP / "serial_carrier.py"
    )
    assert Path(sys.modules["scion.cli.main"].__file__).is_relative_to(h.SOURCE)
    assert path_of(dispatch.preflight) == HERE.parent / "p6_transfer/launch.py"
    assert (h.OP / "serial_carrier.py").read_bytes() == (
        h.PRIOR / "operator/serial_carrier.py"
    ).read_bytes()
    assert (
        plan == h.plan() == h.read(OFFLINE / "allocation.json") and plan["framework_git_revision"] == REV
    )
    assert h.files(ROOT / "inputs") == h.inputs()
    with h.archive() as src:
        assert h.files(h.SOURCE) == {Path(f.name): src.extractfile(f).read() for f in src if f.isfile()}
    for name in ("loop_study.py", "loop_orders.py"):
        assert (HERE / name).read_bytes() == (OFFLINE / name).read_bytes()
    assert h.read(h.PRIVATE / "review/map.json") == h.labels()
    assert h.read(h.PRIVATE / "exercise/passed.json") == preview_loop.audit_visibility(h, plan)
    policy = plan["model_policy"]
    assert policy["requested"] == h.base.MODEL == "gpt-6.2-sol" and policy["reasoning"] == "high"
    assert policy["sdk_retries"] == policy["scion_redispatch"] == 0
    assert policy["endpoint"] == "http://127.0.0.1:8080"
    assert len(plan["sequential_runs"]) == 8 and plan["ceiling"] == {
        k: v * 8 for k, v in h.BUDGET.items()
    }
    assert plan["ceiling"]["physical_calls"] == 1152 and plan["ceiling"]["formal_evaluated_rounds"] == 8
    assert plan["ceiling"]["outer_wall_seconds"] == 28800
    assert RULES["prelaunch_free_bytes"] == RULES["min_free_bytes"] + 8 * RULES["per_slot_reserve_bytes"]
    for key, case in h.cases().items():
        dispatch.library(key)
        fixture = h.fixture(key)
        assert h.read(h.PRIVATE / f"{key}-case.json") == case
        assert (fixture / "problem-v1.yaml").read_bytes() == h.spec(key)
        problem = case["problem"]
        expected = h.files(h.SOURCE / h.base.TREES[problem])
        expected[Path(h.base.FIXTURES[problem])] = (OFFLINE / key / "input.json").read_bytes()
        assert h.files(fixture / "tree") == expected
        assert len(h.files(ROOT / "inputs" / problem / "formal-data")) == {"cv": 25, "wh": 47}[key]
    for row, (key, arm) in zip(plan["sequential_runs"], allocation(), strict=True):
        assert row["pair"] == key and row["arm"] == arm and row["imported"] == (arm in ("C", "D"))
        argv = row["argv"]
        opts = guarded_options(argv)
        env = row["environment"]
        assert env["SCION_MODEL"] == policy["requested"] and env["SCION_REASONING_EFFORT"] == "high"
        assert env["SCION_BASE_URL"] == policy["endpoint"] and "SCION_API_KEY" not in env
        assert env["PYTHONPATH"] == f"{h.SOURCE}/scion:{h.SOURCE}" and row["cwd"] == str(h.SOURCE)
        assert Path(argv[0]).resolve() == Path(sys.executable).resolve()
        assert opts["--run-intent"] == "investigation" and opts["--formal-stage-limit"] == "1"
        assert opts["--time-limit-sec"] == "5" and opts["--outer-hardwall-sec"] == "3600"
        assert opts["--provider-call-cap"] == "144" and opts["--problem"] == str(
            h.fixture(key) / "problem-v1.yaml"
        )
        assert opts["--campaign-dir"] == row["campaign_dir"] == str(ROOT / "runs" / row["run_ref"])
        assert opts["--public-research"] == str(ROOT / "inputs" / f"arm-{arm}.json")
        assert opts["--code-research-limits"] == str(ROOT / "inputs/limits.json")
        assert h.read(Path(opts["--code-research-limits"]))["max_turns"] == 64
        for step in sorted((OFFLINE / "hc" / row["run_ref"] / "steps").glob("*.json")):
            snap = h.read(step)
            preview_loop.options(
                row, snap["tool"]["name"], snap["prompt"], snap["tool"]["input_schema"], snap["context"]
            )
    assert h.read(OFFLINE / "hc/passed.json") == hc(h)
    evidence = h.read(h.PRIVATE / "preflight-exposure.json")
    assert not any(evidence["matches"].values()) and not evidence["unrecognized"]
    assert evidence["reference_paths"]["formal"] == 72 and evidence["historical_gaps"] == 268
    assert evidence["groups"] == {"staged": 2, "libraries": 357, "cli": 8}
    assert len(evidence["additional_public_inputs"]) == 3
    for item, (scenario, expected) in zip(
        h.read(h.PRIVATE / "rehearsals.json"), FAULTS.items(), strict=True
    ):
        assert item["scenario"] == (scenario or "normal")
        summary = item["summary"]
        assert (summary["started"], summary["stop_reason"]) == expected
        assert summary["dispositions"].get("not_run", 0) == 8 - expected[0]
    assert h.files(h.PRIVATE / "design") == {Path(snapshot_name(f)): f.read_bytes() for f in designs()}


def path_of(func):
    return Path(func.__code__.co_filename)


def collect(h, dispatch, row, code, elapsed, forced):
    import preview_loop

    # The older carrier uses "A" to mean no public work and would assign zero
    # CPU and wall cost. Here all arms use the public-work accounting branch.
    record, evidence, metrics, stop = dispatch.collect(dict(row, arm="public"), code, elapsed, forced)
    if not stop:
        result = h.read(Path(evidence["original_summary"]))["run_result"]
        reasons = (
            evidence["native_stop_reason"],
            record["terminal_reason"],
            (result.get("last_execution_outcome") or {}).get("reason_code"),
        )
        if "OUTER_HARDWALL_EXCEEDED" in reasons:
            stop = "native_hardwall"
        elif "USER_INTERRUPTED" in reasons or any(str(r).startswith("signal:") for r in reasons):
            stop = "operator_interrupt"
        elif not record["trace_refs"]:
            evidence["request_audit"] = {"turn": 1, "exception": "FirstTraceUnavailable"}
            # Preserve the typed shared-provider disposition when no request reached the model.
            if not _shared_stop(Path(row["campaign_dir"])):
                stop = "unverified_live_visibility"
            return record, evidence, metrics, stop
    if not stop:
        try:
            for n, path in enumerate(record["trace_refs"], 1):
                trace = h.read(Path(path))
                assert trace["model"] == h.base.MODEL
                if n == 1:
                    preview_loop.inspect(row, actual=trace, h=h)
                preview_loop.options(
                    row,
                    trace["request_kind"],
                    trace["user_prompt"],
                    trace["tool_schema"],
                    trace["structured_context"],
                )
        except (KeyError, AssertionError, TypeError, ValueError, OSError, IndexError) as exc:
            stop = "unverified_live_visibility"
            evidence["request_audit"] = {"exception": type(exc).__name__, "turn": n}
    return record, evidence, metrics, stop


FAULTS = {
    None: (8, None),
    "cap": (8, None),
    "proxy": (2, "provider_proxy_unavailable"),
    "balance": (2, "provider_quota_or_balance_exhausted"),
    "probe": (0, "generation_route_preflight_failed"),
    "library": (0, "predecessor_unavailable"),
    "disk": (0, "storage_floor"),
    "model": (2, "recorded_request_model_drift"),
    "stage": (2, "formal_count_unavailable_or_exceeded"),
    "wall": (2, "native_hardwall"),
    "signal": (2, "operator_interrupt"),
    "interrupt": (2, "operator_interrupt"),
    "empty": (2, "unverified_live_visibility"),
    "empty_proxy": (2, "provider_proxy_unavailable"),
    "visibility": (2, "unverified_live_visibility"),
}


def exercise(h, dispatch, fault):
    carrier = dispatch.carrier
    plan = h.plan()
    with tempfile.TemporaryDirectory(dir=h.PRIVATE) as scratch:
        logs = Path(scratch) / "logs"
        for row in plan["sequential_runs"]:
            row["campaign_dir"] = str(Path(scratch) / row["run_ref"])
            argv = row["argv"]
            argv[argv.index("--campaign-dir") + 1] = row["campaign_dir"]

        def fake(row, *args):
            campaign = Path(row["campaign_dir"])
            terminal = {"stop_reason": "research_concluded", "evaluated_rounds": 0}
            code = 0
            model = h.base.MODEL
            calls = 1
            first = h.PRIVATE / "exercise" / row["run_ref"]
            snap = h.read(first / "first.json")
            if row["sequence"] == 2:
                if fault in ("empty", "empty_proxy"):
                    calls = 0
                if fault in ("cap", "proxy", "empty_proxy", "balance", "interrupt"):
                    reason = {
                        "proxy": "PROVIDER_PROXY_UNAVAILABLE",
                        "empty_proxy": "PROVIDER_PROXY_UNAVAILABLE",
                        "interrupt": "USER_INTERRUPTED",
                        "cap": "PROVIDER_CALL_CAP_EXHAUSTED",
                        "balance": "PROVIDER_BALANCE_EXHAUSTED",
                    }[fault]
                    terminal.update(
                        stop_reason="execution_resource_exhausted",
                        last_execution_outcome={"reason_code": reason},
                    )
                    code = 21
                elif fault in ("wall", "signal"):
                    terminal["stop_reason"] = (
                        "OUTER_HARDWALL_EXCEEDED" if fault == "wall" else "signal:SIGINT"
                    )
                    code = 21
                elif fault == "visibility":
                    snap["prompt"] = "unexpected"
                elif fault == "model":
                    model = "unexpected"
                elif fault in (None, "stage"):
                    terminal.update(
                        stop_reason="formal_stage_limit_reached", evaluated_rounds=2 if fault else 1
                    )
                    h.save(campaign / "metrics/step.json", {})
            for name in ("status.json", "campaign_summary.json"):
                h.save(
                    campaign / name,
                    {
                        "run_result": terminal,
                        "proposal_runtime": {"provider_calls": {"budget_admitted": calls}},
                    },
                )
            if calls:
                shutil.copytree(first / "campaign/public_research", campaign / "public_research")
                h.save(campaign / "llm_traces/first.json", {
                    "model": model,
                    "request_kind": snap["tool"]["name"],
                    "tool_name": snap["tool"]["name"],
                    "tool_schema": snap["tool"]["input_schema"],
                    "structured_context": snap["context"],
                    "system_blocks": snap["system"],
                    "user_prompt": snap["prompt"],
                })
            return code, None

        with (
            patch.object(carrier, "spawn", side_effect=fake),
            patch.object(dispatch, "library", side_effect=ValueError if fault == "library" else None),
            patch.object(dispatch, "storage", return_value=fault != "disk"),
        ):
            runs = run_guarded_batch(
                carrier.run_batch,
                plan,
                logs,
                "",
                launch=dispatch.launch,
                preflight=lambda *_: fault != "probe",
                collect=lambda *args: collect(h, dispatch, *args),
                preserve=lambda *_: None,
            )
        n, reason = FAULTS[fault]
        summary = h.read(logs / "batch-terminal.json")
        assert (summary["started"], summary["stop_reason"]) == (n, reason)
        assert [r["run_ref"] for r in runs] == [r["run_ref"] for r in plan["sequential_runs"]]
        assert Counter(r["disposition"] for r in runs)["not_run"] == 8 - n
        if not fault:
            assert summary["dispositions"]["evaluated"] == 1
        if fault == "cap":
            assert summary["dispositions"]["resource_stop"] == 1
        return {"scenario": fault or "normal", "summary": summary}


def main(command):
    with study() as h:
        import dispatch

        assert dispatch.h is h and dispatch.carrier.ROOT == ROOT
        if command == "exercise":
            h.save(h.PRIVATE / "rehearsals.json", [exercise(h, dispatch, f) for f in FAULTS])
            return
        if command == "freeze":
            assert not (ROOT / "run-plan.json").exists()
            for file in designs():
                dest = h.PRIVATE / "design" / snapshot_name(file)
                dest.parent.mkdir(exist_ok=True)
                if not dest.exists():
                    with dest.open("xb") as stream:
                        stream.write(file.read_bytes())
        with patch.multiple(
            dispatch,
            designs=lambda: (),
            RULES=RULES,
            audit=lambda plan: verify(h, dispatch, plan),
            verify_requests=lambda *args: collect(h, dispatch, *args),
        ):
            dispatch.main(command)


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["exercise"], ["audit"], ["freeze"], ["run"]):
        raise SystemExit("exercise | freeze | audit | run with assertions")
    os.umask(0o077)
    main(sys.argv[1])
