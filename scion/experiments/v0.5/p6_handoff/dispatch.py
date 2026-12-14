"""Exercise and execute one four-row, single-stage P6 investigation."""

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import handoff_plan as h
import yaml
from tools.p6_shared_proxy import guarded_options, run_guarded_batch

sys.path.insert(0, str(h.OP))
import serial_carrier as carrier
from launch import preflight

GIB = 2**30
RULES = {
    "min_free_bytes": 18 * GIB,
    "per_slot_reserve_bytes": 2 * GIB,
    "prelaunch_free_bytes": 26 * GIB,
    "min_free_inodes": 100000,
    "additional_health_dispatches": 1,
    "independent_confirmations": 0,
}
TURNS = {
    "hypothesis_research_turn": "hypothesis",
    "code_research_turn": "code",
    "code_research_finalize": "code",
}


def storage(extra=0):
    st = os.statvfs(h.ROOT)
    return (
        st.f_bavail * st.f_frsize >= RULES["min_free_bytes"] + extra
        and st.f_favail >= RULES["min_free_inodes"]
    )


def library(key):
    from scion.observation.continuity import validate_entry

    root = h.library(key)
    assert root.resolve() == root and h.files(root) == h.files(h.original(key))
    rows = h.read(root / "index.json")["entries"]
    assert len(rows) == len({r["ref"] for r in rows}) == {"cv": 267, "wh": 90}[key]
    for row in rows:
        validate_entry(row)
        path = root / row["ref"]
        assert row["availability"] == "available" and not row["missing_dependencies"]
        assert path.is_relative_to(root) and path.is_file() and path.stat().st_size == row["bytes"]


def launch(row, logs, key, deadline, stop):
    if not storage(RULES["per_slot_reserve_bytes"]):
        return None, "storage_floor"
    if row["imported"]:
        try:
            library(row["pair"])
        except (ValueError, OSError, AssertionError, TypeError, KeyError):
            return None, "predecessor_unavailable"

    def check():
        return stop() or ("storage_floor" if not storage() else None)

    end = time.monotonic() + row["budget"]["outer_wall_seconds"]
    return carrier.spawn(row, logs, key, min(deadline, end), check)


def retain(row, status, summary, metrics):
    ref = carrier.retain_sources(row, status, summary, metrics)
    public = Path(row["campaign_dir"]) / "public_research"
    try:
        capture = h.read(Path(ref))
        # Candidate scratch can have been legitimately removed. Keep the original gap and
        # check accepted trees with P4 independently. Never reconstruct a tree from edits.
        assert not any(v["role"].endswith("champion") for v in capture["missing"])
        assert (public / "continuity/index.json").is_file()
        assert (public / "retained_sources/retained-000001/tree").is_dir()
        assert not (public / "material_failure.json").exists()
    except (ValueError, KeyError, AssertionError, TypeError):
        raise OSError("public or champion evidence unavailable") from None
    return ref


def stop_reason(record, evidence):
    n = record["costs"]["formal_evaluated_rounds"]
    if type(n) is not int or n not in (0, 1):
        return "formal_count_unavailable_or_exceeded"
    if not evidence["terminal_projection_matches"] or not evidence["trace_budget_matches"]:
        return "terminal_or_trace_gap"
    if record["disposition"] == "persistence_failure":
        return "persistence_failure"
    if n and not evidence["metric_refs"]:
        return "missing_formal_metrics"
    return None


def collect(row, code, elapsed, forced):
    record, evidence, metrics, stop = carrier.slot_evidence(row, code, elapsed, forced)
    stop = stop or stop_reason(record, evidence)
    if not stop and record["costs"]["formal_evaluated_rounds"] == 1 and code == 0:
        record["disposition"] = "evaluated"
    return record, evidence, metrics, stop


def verify_requests(row, code, elapsed, forced):
    import preview

    record, evidence, metrics, stop = collect(row, code, elapsed, forced)
    if not stop:
        try:
            for i, path in enumerate(record["trace_refs"]):
                trace = h.read(Path(path))
                assert trace["model"] == h.base.MODEL
                phase = TURNS[trace["request_kind"]]
                ctx = trace["structured_context"]
                assert ctx["public_observation"]["phase"] == phase
                if not i:
                    preview.inspect(row, actual=trace)
                if phase == "code":
                    assert not any(
                        e.get("origin_scope", "").startswith("import-")
                        for e in ctx["research_material_index"]
                    )
        except (KeyError, AssertionError, ValueError, OSError, TypeError) as error:
            stop = "unverifiable_request_or_scope"
            evidence["request_audit"] = {"error_type": type(error).__name__, "turn": i + 1}
    return record, evidence, metrics, stop


def designs():
    docs = h.REPO / "scion/docs"
    yield docs / "planning/v0.5/v05-p6-handoff-design-20261214.md"
    yield docs / "experiments/v0.5/v05-p6-handoff-preregistration-20261214.md"
    for file in (
        "cv.md",
        "wh.md",
        "hc.md",
        "rubric.md",
        "handoff_plan.py",
        "preview.py",
        "dispatch.py",
        "dispatch.sh",
        "hc_check.py",
        "cv_case.py",
        "wh_case.py",
    ):
        yield h.HERE / file
    for file in ("exercise.py", "exposure_check.py"):
        yield h.HERE.parent / "p6_focus_live" / file
    for file in ("launch.py", "study.py", "exposure.py"):
        yield h.HERE.parent / "p6_transfer" / file
    yield h.OFFLINE / "hc/passed.json"
    yield h.PRIVATE / "preflight-exposure.json"
    yield h.PRIVATE / "rehearsals.json"


def audit(data):
    import preview

    assert Path(carrier.__file__) == h.OP / "serial_carrier.py"
    assert Path(preview.sys.modules["scion.cli.main"].__file__).is_relative_to(h.SOURCE)
    assert Path(preflight.__code__.co_filename) == h.HERE.parent / "p6_transfer/launch.py"
    assert (h.OP / "serial_carrier.py").read_bytes() == (
        h.PRIOR / "operator/serial_carrier.py"
    ).read_bytes()
    assert h.files(h.ROOT / "inputs") == h.inputs()
    with h.archive() as arc:
        assert h.files(h.SOURCE) == {
            Path(m.name): arc.extractfile(m).read() for m in arc if m.isfile()
        }
    assert data == h.plan() and data["model_policy"]["requested"] == h.base.MODEL
    assert len(data["sequential_runs"]) == 4
    assert (
        data["ceiling"]["physical_calls"] == 576 and data["ceiling"]["outer_wall_seconds"] == 14400
    )
    assert data["ceiling"]["formal_evaluated_rounds"] == 4
    assert h.read(h.PRIVATE / "review/map.json") == h.labels()
    assert h.read(h.PRIVATE / "exercise/passed.json") == preview.verify()
    for key, case in h.cases().items():
        assert h.read(h.PRIVATE / f"{key}-case.json") == case
        problem = case["problem"]
        assert (
            len(h.files(h.ROOT / "inputs" / problem / "formal-data")) == {"cv": 25, "wh": 47}[key]
        )
        library(key)
        loc = h.fixture(key)
        assert (loc / "problem-v1.yaml").read_bytes() == h.spec(key)
        expected = h.files(h.SOURCE / h.base.TREES[problem])
        expected[Path(h.base.FIXTURES[problem])] = (h.OFFLINE / key / "input.json").read_bytes()
        assert h.files(loc / "tree") == expected
    for row in data["sequential_runs"]:
        opts = guarded_options(row["argv"])
        env = row["environment"]
        assert env["SCION_MODEL"] == h.base.MODEL and env["SCION_REASONING_EFFORT"] == "high"
        assert env["PYTHONPATH"] == f"{h.SOURCE}/scion:{h.SOURCE}" and row["cwd"] == str(h.SOURCE)
        assert row["budget"] == h.BUDGET
        assert opts["--run-intent"] == "investigation" and opts["--formal-stage-limit"] == "1"
        assert opts["--provider-call-cap"] == "144" and opts["--outer-hardwall-sec"] == "3600"
        assert opts["--time-limit-sec"] == "5"
        assert opts["--source-tree"] == str(h.fixture(row["pair"]) / "tree")
        assert opts["--problem"] == str(h.fixture(row["pair"]) / "problem-v1.yaml")
        assert (
            opts["--campaign-dir"] == row["campaign_dir"] == str(h.ROOT / "runs" / row["run_ref"])
        )
        assert h.read(Path(opts["--research-input"])) == {
            "current_question": row["question"],
            "observations": [],
        }
        assert ("--research-materials" in opts) == row["imported"] == (row["role"] == "with")
        if row["imported"]:
            assert opts["--research-materials"] == str(h.library(row["pair"]))
    exposure = h.read(h.PRIVATE / "preflight-exposure.json")
    assert not any(exposure["matches"].values()) and not exposure["unrecognized"]
    assert exposure["reference_paths"]["formal"] == 72 and exposure["historical_gaps"] == 268
    assert len(h.read(h.PRIVATE / "rehearsals.json")) == 6
    hc = h.read(h.OFFLINE / "hc/passed.json")
    assert hc["status"] == "passed" and hc["subjects"] == hc["checkers"] == 8
    assert hc["provider_calls"] == hc["formal_stages"] == 0 and len(hc["rows"]) == 4
    for path in designs():
        assert path.read_bytes() == (h.PRIVATE / "design" / path.name).read_bytes()


def rehearse(fault):
    data = h.plan()
    with tempfile.TemporaryDirectory(dir=h.PRIVATE) as scratch:
        tmp = Path(scratch)
        for row in data["sequential_runs"]:
            row["campaign_dir"] = str(tmp / row["run_ref"])
            argv = row["argv"]
            argv[argv.index("--campaign-dir") + 1] = row["campaign_dir"]

        def fake(row, logs, key, deadline, stop):
            directory = Path(row["campaign_dir"])
            result = {"stop_reason": "research_concluded", "evaluated_rounds": 0}
            exit_code = 0
            if row["sequence"] == 2:
                if fault in {"proxy", "balance", "cap"}:
                    reason = {
                        "proxy": "PROVIDER_PROXY_UNAVAILABLE",
                        "balance": "PROVIDER_BALANCE_EXHAUSTED",
                        "cap": "PROVIDER_CALL_CAP_EXHAUSTED",
                    }[fault]
                    result.update(
                        stop_reason="execution_resource_exhausted",
                        last_execution_outcome={"reason_code": reason},
                    )
                    exit_code = 21
                elif not fault:
                    result.update(stop_reason="formal_stage_limit_reached", evaluated_rounds=1)
                    h.save(directory / "metrics/step.json", {})
            for filename in ("status.json", "campaign_summary.json"):
                h.save(
                    directory / filename,
                    {
                        "run_result": result,
                        "proposal_runtime": {"provider_calls": {"budget_admitted": 1}},
                    },
                )
            h.save(directory / "llm_traces/first.json", {"model": h.base.MODEL})
            return exit_code, None

        with (
            patch.object(carrier, "spawn", side_effect=fake),
            patch(__name__ + ".library", side_effect=ValueError if fault == "library" else None),
        ):
            run_guarded_batch(
                carrier.run_batch,
                data,
                tmp / "logs",
                "",
                launch=launch,
                preflight=lambda *a: fault != "probe",
                collect=collect,
                preserve=lambda *a: None,
            )
        summary = h.read(tmp / "logs/batch-terminal.json")
        n, reason = {
            None: (4, None),
            "cap": (4, None),
            "proxy": (2, "provider_proxy_unavailable"),
            "balance": (2, "provider_quota_or_balance_exhausted"),
            "probe": (0, "generation_route_preflight_failed"),
            "library": (
                next(i for i, r in enumerate(data["sequential_runs"]) if r["imported"]),
                "predecessor_unavailable",
            ),
        }[fault]
        assert summary["started"] == n and summary["stop_reason"] == reason
        assert summary["dispositions"].get("not_run", 0) == 4 - n
        if not fault:
            assert summary["dispositions"]["evaluated"] == 1
        if fault == "cap":
            assert summary["dispositions"]["resource_stop"] == 1
        return summary


def skip(data, reason):
    h.EXEC.mkdir(mode=0o700)
    rows = [carrier.no_run(row, reason) for row in data["sequential_runs"]]
    h.save(h.EXEC / "results.json", {"dispositions": rows, "reviews": [], "study_issues": [reason]})
    h.save(
        h.EXEC / "batch-terminal.json",
        {
            "finished_utc": carrier.now(),
            "stop_reason": reason,
            "admitted_dispatch_accounting_upper_bound": 0,
            "dispositions": {"not_run": len(rows)},
            "started": 0,
        },
    )


def main(command):
    if not __debug__:
        raise SystemExit("enable normal assertions")
    os.umask(0o077)
    if command == "exercise":
        h.save(
            h.PRIVATE / "rehearsals.json",
            [rehearse(f) for f in (None, "cap", "proxy", "balance", "probe", "library")],
        )
        return
    if command == "freeze":
        for path in designs():
            dest = h.PRIVATE / "design" / path.name
            dest.parent.mkdir(exist_ok=True)
            if not dest.exists():
                with dest.open("xb") as stream:
                    stream.write(path.read_bytes())
    data = h.plan() if command == "freeze" else h.read(h.ROOT / "run-plan.json")
    audit(data)
    if command == "audit":
        return
    assert not h.EXEC.exists() and not (h.ROOT / "runs").exists()
    ready = storage(RULES["prelaunch_free_bytes"] - RULES["min_free_bytes"])
    if command == "freeze":
        assert ready
        h.save(h.ROOT / "run-plan.json", data)
        h.save(
            h.OP / "initial-dispositions.json",
            [carrier.no_run(r, "not yet launched") for r in data["sequential_runs"]],
        )
        h.save(
            h.OP / "freeze.json",
            {
                "utc": carrier.now(),
                "rules": RULES,
                "free_bytes": shutil.disk_usage(h.ROOT).free,
                "source_files": len(h.files(h.SOURCE)),
            },
        )
        return
    assert command == "run" and h.read(h.OP / "freeze.json")["rules"] == RULES
    if not ready:
        return skip(data, "prelaunch_storage_floor")
    try:
        os.environ["SCION_API_KEY"] = yaml.safe_load(carrier.PROXY_CONFIG.read_bytes())["server"][
            "proxy_api_key"
        ]
        key = carrier.verified_key()
        run_guarded_batch(
            carrier.run_batch,
            data,
            h.EXEC,
            key,
            launch=launch,
            preflight=preflight,
            collect=verify_requests,
            preserve=retain,
        )
    except Exception as exc:  # noqa: BLE001 - keep credentials and request data private
        if not h.EXEC.exists():
            return skip(data, "preflight_credential_or_config_failure")
        raise SystemExit(type(exc).__name__) from None


if __name__ == "__main__":
    main(sys.argv[1])
