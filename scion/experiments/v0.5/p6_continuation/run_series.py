"""One serial six-row diagnostic. Reuse the guarded carrier, never resume a terminal."""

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
from continuation import (
    EXEC,
    OP,
    PREVIOUS,
    PRIVATE,
    ROOT,
    SOURCE,
    base,
    cases,
    files,
    fixture,
    plan,
    read,
    save,
)

# Explicitly use our own unchanged local copy before importing the prior carrier callbacks.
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


def check_predecessor(row):
    if row["role"] != "with":
        return
    directory = Path(row["previous_library"])
    assert directory.resolve(strict=True) == directory
    assert directory.parent.parent.parent == ROOT / "runs"
    assert (directory.parent.parent / "campaign_summary.json").is_file()
    verify_library(directory)


def verify_library(directory):
    from scion.observation.continuity import validate_entry
    from scion.problem.public_input import decode_public_json

    if (directory.parent / "material_failure.json").exists():
        raise ValueError("material publication failed")
    budget = read(ROOT / "inputs/public.json")["budget"]
    raw = decode_public_json(
        (directory / "index.json").read_bytes(),
        max_bytes=budget["max_source_bytes"],
        max_depth=budget["max_json_depth"],
        max_collection_items=budget["max_collection_items"],
    )
    assert set(raw) == {"schema_version", "entries"} and raw["schema_version"] == 1
    entries = raw["entries"]
    assert isinstance(entries, list) and len({e["ref"] for e in entries}) == len(entries)
    # A closed library is used even when the agent left no notes or hypotheses.
    for e in entries:
        validate_entry(e)
        if e.get("availability") == "unavailable":
            continue
        p = directory / e["ref"]
        assert p.resolve(strict=True) == p and p.is_relative_to(directory)
        assert p.is_file() and p.stat().st_size == e["bytes"]


def record_slot(row, code, elapsed, forced):
    from scion.problem.public_input import PublicInputError

    record, evidence, metrics, stop = collect(row, code, elapsed, forced)
    directory = Path(row["campaign_dir"]) / "public_research"
    if not stop and (directory / "material_failure.json").exists():
        stop = "material_publication_failed"
    if not stop and row["role"] == "prior":
        try:
            verify_library(directory / "continuity")
        except PublicInputError as exc:
            stop = "predecessor_import_" + exc.reason_code
        except (AssertionError, KeyError, ValueError, OSError, TypeError):
            stop = "missing_or_invalid_predecessor"
    return record, evidence, metrics, stop


def storage(extra=0):
    st = os.statvfs(ROOT)
    return (
        st.f_bavail * st.f_frsize >= RULES["min_free_bytes"] + extra
        and st.f_favail >= RULES["min_free_inodes"]
    )


def launch(row, logs, key, deadline, stop):
    if not storage(RULES["per_slot_reserve_bytes"]):
        return None, "storage_floor"
    try:
        check_predecessor(row)
    except (AssertionError, KeyError, ValueError, OSError, TypeError):
        return None, "missing_or_invalid_predecessor"

    def check():
        return stop() or ("storage_floor" if not storage() else None)

    return carrier.spawn(
        row, logs, key, min(deadline, time.monotonic() + row["budget"]["outer_wall_seconds"]), check
    )


def retain(row, status, summary, metrics):
    capture = preserve(row, status, summary, metrics)
    if not (Path(row["campaign_dir"]) / "public_research/continuity/index.json").is_file():
        raise OSError("no closed library")
    return capture


def audit(data):
    assert Path(carrier.__file__).resolve() == OP / "serial_carrier.py"
    assert (OP / "serial_carrier.py").read_bytes() == (
        PREVIOUS / "operator/serial_carrier.py"
    ).read_bytes()
    assert files(ROOT / "inputs") == {
        k: v.replace(bytes(PREVIOUS), bytes(ROOT)) for k, v in files(PREVIOUS / "inputs").items()
    }
    with base.archive() as src:
        assert files(SOURCE) == {Path(m.name): src.extractfile(m).read() for m in src if m.isfile()}
    assert data == plan() and len(data["sequential_runs"]) == 6
    assert (
        data["ceiling"]["physical_calls"] == 576 and data["ceiling"]["outer_wall_seconds"] == 21600
    )
    assert not data["ceiling"]["formal_evaluated_rounds"]
    for k, c in cases().items():
        assert c == read(PRIVATE / f"{k}-case.json")
        for stage in ("prior", "current"):
            loc = fixture(c, stage)
            problem = c["problem"]
            tree = files(loc / "tree")
            src = files(SOURCE / base.TREES[problem])
            ref = Path(base.FIXTURES[problem])
            assert json.loads(tree.pop(ref)) == c[stage]
            src.pop(ref)
            assert src == tree
            assert read(loc / "question.json") == {
                "current_question": c["question"],
                "observations": [],
            }
            assert (loc / "problem-v1.yaml").read_bytes() == (
                base.P6 / "inputs" / problem / "problem-v1.yaml"
            ).read_bytes().replace(
                bytes(base.P6 / "source" / base.TREES[problem]), bytes(loc / "tree")
            )
        exercise = read(PRIVATE / "exercise" / k / "passed.json")
        assert (
            not exercise["provider_calls"]
            and not exercise["formal_stages"]
            and exercise["render_match"]
        )
        assert (
            len(exercise["rows"][2]["readbacks"]) == 5
            and exercise["rows"][1]["denial"] == "REF_NOT_VISIBLE"
        )
        rows = [r for r in data["sequential_runs"] if r["pair"] == k]
        assert rows[0]["role"] == "prior" and {r["role"] for r in rows[1:]} == {"with", "empty"}
        for row in rows:
            opts = guarded_options(row["argv"])
            assert opts["--run-intent"] == "investigation" and opts["--formal-stage-limit"] == "0"
            assert opts["--provider-call-cap"] == "96" and opts["--outer-hardwall-sec"] == "3600"
            env = row["environment"]
            assert env["SCION_MODEL"] == base.MODEL and env["SCION_REASONING_EFFORT"] == "high"
            assert env["PYTHONPATH"] == f"{SOURCE}/scion:{SOURCE}"
            assert ("--research-materials" in opts) == row["imported"] == (row["role"] == "with")
            if row["imported"]:
                assert (
                    Path(opts["--research-materials"])
                    == Path(rows[0]["campaign_dir"]) / "public_research/continuity"
                )
    exposure = read(PRIVATE / "preflight-exposure.json")
    assert not any(exposure["matches"].values()) and not exposure["unrecognized"]
    assert exposure["reference_paths"]["formal"] == 72
    assert read(PRIVATE / "display.json")["totals"]["requests"] == 239
    assert len(read(PRIVATE / "source/origins.json")["rows"]) == 4
    assert len(read(PRIVATE / "rehearsals.json")) == 4
    tests = (PRIVATE / "regressions.log").read_text().splitlines()[-1]
    assert "passed" in tests and "failed" not in tests and "error" not in tests


def rehearse(failure):
    data = plan()
    with tempfile.TemporaryDirectory(dir=PRIVATE) as scratch:
        temp = Path(scratch)
        for row in data["sequential_runs"]:
            directory = temp / row["run_ref"]
            row["campaign_dir"] = str(directory)
            args = row["argv"]
            args[args.index("--campaign-dir") + 1] = str(directory)

        def mock(row, logs, key, deadline, stop):
            directory = Path(row["campaign_dir"])
            if row["role"] == "prior" and failure != "missing":
                entries = [None] * 20001 if failure == "large" else []
                save(
                    directory / "public_research/continuity/index.json",
                    {"schema_version": 1, "entries": entries},
                )
            result = {"stop_reason": "research_concluded", "evaluated_rounds": 0}
            if failure == "proxy" and row["sequence"] == 2:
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

        with patch.object(carrier, "spawn", side_effect=AssertionError("unexpected dispatch")):
            run_guarded_batch(
                carrier.run_batch,
                data,
                temp / "logs",
                "",
                launch=mock,
                preflight=lambda *args: True,
                collect=record_slot,
                preserve=lambda *args: None,
            )
        summary = read(temp / "logs/batch-terminal.json")
        assert summary["started"] == (6 if not failure else 2 if failure == "proxy" else 1)
        assert (
            summary["stop_reason"]
            == {
                None: None,
                "missing": "missing_or_invalid_predecessor",
                "proxy": "provider_proxy_unavailable",
                "large": "predecessor_import_INPUT_ITEMS_LIMIT",
            }[failure]
        )
        assert summary["dispositions"].get("not_run", 0) == 6 - summary["started"]
        return summary


def main(command):
    assert __debug__ and str(SOURCE / "scion") in sys.path
    os.umask(0o077)
    if command == "exercise":
        save(
            PRIVATE / "rehearsals.json",
            [rehearse(reason) for reason in (None, "proxy", "missing", "large")],
        )
        return
    data = plan() if command == "freeze" else read(ROOT / "run-plan.json")
    audit(data)
    if command == "audit":
        return
    assert not EXEC.exists() and not (ROOT / "runs").exists()
    assert storage(RULES["prelaunch_free_bytes"] - RULES["min_free_bytes"])
    if command == "freeze":
        save(ROOT / "run-plan.json", data)
        save(
            OP / "initial-dispositions.json",
            [carrier.no_run(row, "not yet launched") for row in data["sequential_runs"]],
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
            collect=record_slot,
            preserve=retain,
        )
    except Exception as exc:  # noqa: BLE001 - do not print credentials or upstream response bodies
        raise SystemExit(type(exc).__name__) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["exercise", "freeze", "audit", "run"])
    main(parser.parse_args().command)
