"""Prepare, verify or execute exactly one guarded, serial investigation batch."""

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import yaml
from live import (
    EXEC,
    HERE,
    OP,
    PRIVATE,
    ROLES,
    ROOT,
    SOURCE,
    STUDY,
    archive,
    base,
    cases,
    files,
    fixture,
    inputs,
    labels,
    library,
    original,
    plan,
    previous,
    prior_batch_allows,
    read,
    save,
    spec,
)

from focus import verify_question  # isort: skip

sys.path.insert(0, str(OP))
import serial_carrier as carrier
from launch import (
    RULES,
    collect,
    guarded_options,
    preflight,
    preserve,
    run_guarded_batch,
)
from scion.observation.continuity import validate_entry
from scion.problem.public_input import decode_public_json


def check_library(key):
    src = library(key)
    assert src.resolve(strict=True) == src and files(src) == files(original(key))
    budget = read(ROOT / "inputs/grouped.json")["budget"]
    index = decode_public_json(
        (src / "index.json").read_bytes(),
        max_bytes=budget["max_source_bytes"],
        max_depth=budget["max_json_depth"],
        max_collection_items=budget["max_collection_items"],
    )
    assert index["schema_version"] == 1
    entries = index["entries"]
    assert (
        len(entries)
        == len({e["ref"] for e in entries})
        == {"a": {"cv": 402, "wh": 227}, "b": {"cv": 153, "wh": 205}}[STUDY][key.split("-")[0]]
    )
    for entry in entries:
        validate_entry(entry)
        p = src / entry["ref"]
        assert entry["availability"] == "available" and not entry["missing_dependencies"]
        assert (
            p.resolve(strict=True) == p
            and p.is_relative_to(src)
            and p.stat().st_size == entry["bytes"]
        )


def storage(extra=0):
    st = os.statvfs(ROOT)
    return (
        st.f_bavail * st.f_frsize >= RULES["min_free_bytes"] + extra
        and st.f_favail >= RULES["min_free_inodes"]
    )


def launch(row, logs, key, deadline, stop):
    if not storage(RULES["per_slot_reserve_bytes"]):
        return None, "storage_floor"
    if row["imported"]:
        try:
            check_library(row["pair"])
        except (AssertionError, ValueError, KeyError, TypeError, OSError):
            return None, "predecessor_unavailable"

    def check():
        return stop() or ("storage_floor" if not storage() else None)

    return carrier.spawn(
        row, logs, key, min(deadline, time.monotonic() + row["budget"]["outer_wall_seconds"]), check
    )


def retain(row, status, summary, metrics):
    capture = preserve(row, status, summary, metrics)
    public = Path(row["campaign_dir"]) / "public_research"
    if (
        not (public / "continuity/index.json").is_file()
        or (public / "material_failure.json").exists()
    ):
        raise OSError("public material publication failed")
    return capture


def record(row, code, elapsed, forced):
    record, evidence, metrics, stop = collect(row, code, elapsed, forced)
    if not stop:
        try:
            for path in record["trace_refs"]:
                trace = read(Path(path))
                assert trace["request_kind"] == "hypothesis_research_turn"
                assert trace["model"] == base.MODEL
                verify_question(
                    trace["structured_context"],
                    trace["user_prompt"],
                    trace["system_blocks"],
                    row["question"],
                    True,
                )
        except (KeyError, AssertionError, ValueError, OSError, TypeError):
            stop = "unverifiable_request"
    return record, evidence, metrics, stop


def designs():
    doc = (
        HERE.parents[2] / f"docs/experiments/v0.5/v05-p6-focus-{STUDY}-preregistration-20261213.md"
    )
    return [
        doc,
        *(
            HERE / name
            for name in (
                "quality.md",
                "process.md",
                "live.py",
                "series.py",
                "dispatch.sh",
                "exercise.py",
                "exposure_check.py",
            )
        ),
    ]


def audit(data):
    from exercise import verify

    assert (OP / "serial_carrier.py").read_bytes() == (
        previous.OP / "serial_carrier.py"
    ).read_bytes()
    assert Path(carrier.__file__) == OP / "serial_carrier.py"
    assert files(ROOT / "inputs") == inputs()
    with archive() as src:
        assert files(SOURCE) == {Path(m.name): src.extractfile(m).read() for m in src if m.isfile()}
    n = {"a": 8, "b": 4}[STUDY]
    assert data == plan() and len(data["sequential_runs"]) == n
    assert read(PRIVATE / "review/map.json") == labels(data["sequential_runs"])
    assert read(PRIVATE / "exercise/passed.json") == verify()
    assert files(SOURCE) == files(previous.SOURCE)
    for name in base.FIXTURES:
        assert (
            len(files(ROOT / "inputs" / name / "formal-data"))
            == {"warehouse": 47, "cvrp": 25}[name]
        )
    assert data["ceiling"] == {k: v * n for k, v in base.BUDGET.items()}
    assert (
        data["ceiling"]["physical_calls"] == n * 96
        and data["ceiling"]["outer_wall_seconds"] == n * 3600
    )
    assert (
        not data["ceiling"]["formal_evaluated_rounds"]
        and data["model_policy"]["requested"] == base.MODEL
    )
    assert sorted(read(PRIVATE / "review/map.json").values()) == [
        r["run_ref"] for r in data["sequential_runs"]
    ]
    for key, c in cases().items():
        assert c == read(PRIVATE / f"{key}-case.json")
        check_library(key)
        loc = fixture(key)
        assert (loc / "problem-v1.yaml").read_bytes() == spec(c)
        tree = files(loc / "tree")
        src = files(SOURCE / base.TREES[c["problem"]])
        ref = Path(base.FIXTURES[c["problem"]])
        assert json.loads(tree.pop(ref)) == c["instance"]
        src.pop(ref)
        assert tree == src
        rows = [r for r in data["sequential_runs"] if r["pair"] == key]
        assert {r["role"] for r in rows} == set(ROLES)
        for row in rows:
            env = row["environment"]
            assert env["SCION_MODEL"] == base.MODEL and env["SCION_REASONING_EFFORT"] == "high"
            assert env["PYTHONPATH"] == f"{SOURCE}/scion:{SOURCE}" and row["cwd"] == str(SOURCE)
            assert row["budget"] == base.BUDGET
            opts = guarded_options(row["argv"])
            assert opts["--run-intent"] == "investigation" and opts["--formal-stage-limit"] == "0"
            assert opts["--provider-call-cap"] == "96" and opts["--outer-hardwall-sec"] == "3600"
            assert opts["--source-tree"] == str(loc / "tree") and opts["--research-input"] == str(
                ROOT / "questions" / (row["run_ref"] + ".json")
            )
            assert read(Path(opts["--research-input"])) == {
                "current_question": row["question"],
                "observations": [],
            }
            assert opts["--problem"] == str(loc / "problem-v1.yaml")
            assert (
                opts["--campaign-dir"] == row["campaign_dir"] == str(ROOT / "runs" / row["run_ref"])
            )
            assert ("--research-materials" in opts) == row["imported"] == (row["role"] != "empty")
            if row["imported"]:
                assert opts["--research-materials"] == str(library(key))
            cfg = read(Path(opts["--public-research"]))
            assert cfg["group_source_rows"]
            assert (
                cfg["research_materials_enabled"]
                and cfg["public_observation_enabled"]
                and cfg["link_research_notes"]
            )
    exposure = read(PRIVATE / "preflight-exposure.json")
    assert not any(exposure["matches"].values()) and not exposure["unrecognized"]
    assert exposure["reference_paths"]["formal"] == 72 and exposure["historical_gaps"] == 268
    assert len(read(PRIVATE / "rehearsals.json")) == 4
    for path in designs():
        assert path.read_bytes() == (PRIVATE / "design" / path.name).read_bytes()


def rehearse(reason):
    """Same guard, but no models, campaigns, or credentials."""
    data = plan()
    with tempfile.TemporaryDirectory(dir=PRIVATE) as scratch:
        temp = Path(scratch)
        for row in data["sequential_runs"]:
            campaign = temp / row["run_ref"]
            row["campaign_dir"] = str(campaign)
            args = row["argv"]
            args[args.index("--campaign-dir") + 1] = str(campaign)

        def mock(row, logs, key, deadline, stop):
            directory = Path(row["campaign_dir"])
            result = {"stop_reason": "research_concluded", "evaluated_rounds": 0}
            if reason == "proxy" and row["sequence"] == 2:
                result.update(
                    stop_reason="execution_blocked_infra",
                    last_execution_outcome={"reason_code": "PROVIDER_PROXY_UNAVAILABLE"},
                )
            for name in ("status.json", "campaign_summary.json"):
                save(
                    directory / name,
                    {
                        "run_result": result,
                        "proposal_runtime": {"provider_calls": {"budget_admitted": 1}},
                    },
                )
            save(directory / "llm_traces/t.json", {"model": base.MODEL})
            return (20 if "last_execution_outcome" in result else 0), None

        with (
            patch.object(carrier, "spawn", side_effect=mock),
            patch(
                __name__ + ".check_library", side_effect=ValueError if reason == "library" else None
            ),
        ):
            run_guarded_batch(
                carrier.run_batch,
                data,
                temp / "logs",
                "",
                launch=launch,
                preflight=lambda *a: reason != "probe",
                collect=collect,
                preserve=lambda *a: None,
            )
        summary = read(temp / "logs/batch-terminal.json")
        n = len(data["sequential_runs"])
        first_import = next(i for i, r in enumerate(data["sequential_runs"]) if r["imported"])
        started, stop = {
            None: (n, None),
            "proxy": (2, "provider_proxy_unavailable"),
            "library": (first_import, "predecessor_unavailable"),
            "probe": (0, "generation_route_preflight_failed"),
        }[reason]
        assert summary["started"] == started and summary["stop_reason"] == stop
        assert summary["dispositions"].get("not_run", 0) == n - started
        return summary


def skip(data, reason):
    EXEC.mkdir(mode=0o700)
    rows = [carrier.no_run(row, reason) for row in data["sequential_runs"]]
    save(EXEC / "results.json", {"dispositions": rows, "reviews": [], "study_issues": [reason]})
    save(
        EXEC / "batch-terminal.json",
        {
            "finished_utc": carrier.now(),
            "stop_reason": reason,
            "admitted_dispatch_accounting_upper_bound": 0,
            "dispositions": {"not_run": len(rows)},
            "started": 0,
        },
    )


def main(command):
    if not __debug__ or os.environ.get("FOCUS_STUDY") != STUDY:
        raise SystemExit("set FOCUS_STUDY and use normal assertions")
    import scion.cli.main

    assert Path(scion.cli.main.__file__).is_relative_to(SOURCE)
    os.umask(0o077)
    if command == "exercise":
        save(
            PRIVATE / "rehearsals.json", [rehearse(i) for i in (None, "probe", "proxy", "library")]
        )
        return
    if command == "freeze":
        for path in designs():
            dest = PRIVATE / "design" / path.name
            dest.parent.mkdir(exist_ok=True)
            if not dest.exists():
                with dest.open("xb") as stream:
                    stream.write(path.read_bytes())
    data = plan() if command == "freeze" else read(ROOT / "run-plan.json")
    audit(data)
    if command == "audit":
        return
    assert not EXEC.exists() and not (ROOT / "runs").exists()
    ready = storage(RULES["prelaunch_free_bytes"] - RULES["min_free_bytes"])
    if command == "freeze":
        assert ready
        save(ROOT / "run-plan.json", data)
        save(
            OP / "initial-dispositions.json",
            [carrier.no_run(r, "not yet launched") for r in data["sequential_runs"]],
        )
        save(
            OP / "freeze.json",
            {
                "utc": carrier.now(),
                "rules": RULES,
                "free_bytes": shutil.disk_usage(ROOT).free,
                "source_files": len(files(SOURCE)),
            },
        )
        return
    assert command == "run" and read(OP / "freeze.json")["rules"] == RULES
    if STUDY == "b":
        first = ROOT.with_name(ROOT.name.replace("focus-b-", "focus-a-")) / "operator/execution"
        terminal = read(first / "batch-terminal.json")
        if not prior_batch_allows(terminal):
            return skip(data, "preceding_batch_stopped")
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
            EXEC,
            key,
            launch=launch,
            preflight=preflight,
            collect=record,
            preserve=retain,
        )
    except Exception as exc:  # noqa: BLE001 - never echo request data or credentials
        if not EXEC.exists():
            return skip(data, "preflight_credential_or_config_failure")
        raise SystemExit(type(exc).__name__) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["exercise", "freeze", "audit", "run"])
    main(parser.parse_args().command)
