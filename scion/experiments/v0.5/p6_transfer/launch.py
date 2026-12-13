"""Audit and run the fixed paired study via the previously exercised serial CLI carrier."""

import json
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import yaml
from study import (
    FIXTURES,
    MODEL,
    P5,
    P6,
    ROOT,
    SOURCE,
    TREES,
    archive,
    cases,
    files,
    fixture,
    old,
    plan,
    read,
    save,
)

sys.path.insert(0, str(ROOT / "operator"))
import serial_carrier as carrier
from tools.p6_shared_proxy import guarded_options, run_guarded_batch

GIB = 2**30
OP = ROOT / "operator"
EXEC = OP / "execution"
PRIVATE = ROOT / "private"
RULES = {
    "min_free_bytes": 18 * GIB,
    "min_free_inodes": 100000,
    "per_slot_reserve_bytes": 2 * GIB,
    "prelaunch_free_bytes": 34 * GIB,
    "additional_health_dispatches": 1,
    "formal_candidates": 0,
    "independent_confirmations": 0,
}


def verify_inputs():
    with archive() as src:
        assert files(SOURCE) == {Path(m.name): src.extractfile(m).read() for m in src if m.isfile()}
    assert (OP / "serial_carrier.py").read_bytes() == (
        P5 / "operator/serial_carrier.py"
    ).read_bytes()
    for problem in TREES:
        original = files(P6 / "inputs" / problem)
        actual = files(ROOT / "inputs" / problem)
        for rel, body in actual.items():
            assert body == original[rel].replace(bytes(P6), bytes(ROOT))
        assert (
            sum("formal-data" in p.parts for p in actual) == {"warehouse": 47, "cvrp": 25}[problem]
        )
    public = read(ROOT / "inputs/public.json")
    expected = read(P6 / "inputs/research-config/open-C.json")
    expected["budget"].update(
        max_subject_runs=48,
        max_checker_runs=48,
        max_analysis_runs=48,
        total_wall_seconds=900,
        total_cpu_seconds=600,
        max_storage_bytes=GIB,
    )
    assert public == expected
    assert read(ROOT / "inputs/limits.json") == read(
        P5 / "inputs/research-config/open-code-research-limits.json"
    )
    for c in cases().values():
        problem = c["problem"]
        for stage in ["prior", "current"]:
            d = fixture(c, stage)
            source = files(SOURCE / TREES[problem])
            tree = files(d / "tree")
            fixture_ref = Path(FIXTURES[problem])
            assert json.loads(tree.pop(fixture_ref)) == c[stage]
            source.pop(fixture_ref)
            assert source == tree
            base = (P6 / "inputs" / problem / "problem-v1.yaml").read_bytes()
            assert (d / "problem-v1.yaml").read_bytes() == base.replace(
                bytes(P6 / "source" / TREES[problem]), bytes(d / "tree")
            )
        assert read(fixture(c, "current") / "question.json") == {
            "current_question": c["question"],
            "observations": [],
        }
        src = old(c)
        for entry in read(src / "index.json")["entries"]:
            body = (src / entry["ref"]).read_bytes()
            assert len(body) == entry["bytes"]
            base = src.parent if entry["session"] else fixture(c, "prior") / "tree"
            assert body == (base / entry["origin_ref"]).read_bytes()
        assert (src.parent / "materials/000003.note").read_text() == c["note"]
        assert (src.parent / "materials/000002.script").read_text() == c["script"]
        result = read(PRIVATE / "offline" / c["id"] / "passed.json")
        assert result["first_render_matched"] and len(result["runs"]) == 3
        assert len(result["runs"][2]["delivered"]) == 6
        assert all(
            r["provider_calls"] == r["formal_stages"] == 0 and r["initial_champion_unchanged"]
            for r in result["runs"]
        )
        analysis = read(src.parent / "observation-000002/analysis.result")
        assert all(
            result["reference"]["prior"][key] == value
            for key, value in analysis.items()
            if key != "name"
        )
    exposure = read(PRIVATE / "exposure/preflight.json")
    assert len(exposure["matches_by_public_input"]) == 8 and not any(
        exposure["matches_by_public_input"].values()
    )
    assert exposure["inventory"]["relocated_formal"]["paths"] == 72
    for reviewer in ("a", "b"):
        cal = PRIVATE / "calibration"
        actual = {
            r["id"]: [r["quality"], r["use"], r["action"]] for r in read(cal / f"{reviewer}.json")
        }
        assert actual == read(cal / "key.json")
    status = (PRIVATE / "offline-tests.log").read_text().splitlines()[-1]
    assert "passed" in status and "failed" not in status and "error" not in status


def audit(data):
    assert data == plan() and data["framework_git_revision"]
    assert (
        data["ceiling"]["physical_calls"] == 768 and data["ceiling"]["outer_wall_seconds"] == 28800
    )
    assert len(data["sequential_runs"]) == 8
    for row in data["sequential_runs"]:
        opts = guarded_options(row["argv"])
        assert opts["--formal-stage-limit"] == "0" and opts["--run-intent"] == "investigation"
        assert opts["--provider-call-cap"] == "96" and opts["--outer-hardwall-sec"] == "3600"
        assert row["environment"]["SCION_MODEL"] == MODEL
        assert row["environment"]["SCION_REASONING_EFFORT"] == "high"
        assert ("--research-materials" in opts) == row["imported"]
    verify_inputs()


def freeze():
    data = plan()
    audit(data)
    assert shutil.disk_usage(ROOT).free >= RULES["prelaunch_free_bytes"]
    assert not EXEC.exists() and not (ROOT / "runs").exists()
    save(ROOT / "run-plan.json", data)
    save(
        OP / "initial-dispositions.json",
        [carrier.no_run(r, "not yet launched") for r in data["sequential_runs"]],
    )
    save(PRIVATE / "references.json", cases())
    save(
        OP / "freeze.json",
        {
            "utc": carrier.now(),
            "rules": RULES,
            "preflight": "passed",
            "source_files": len(files(SOURCE)),
            "free_bytes": shutil.disk_usage(ROOT).free,
        },
    )


def preflight(logs, key):
    # Zero-generation catalog/route checks, then one independent generic tool request.
    try:
        request = Request(
            "http://127.0.0.1:8080/v1/models", headers={"Authorization": "Bearer " + key}
        )
        with build_opener(ProxyHandler({})).open(request, timeout=12) as response:
            registered = any(item["id"] == MODEL for item in json.load(response)["data"])
        save(logs / "catalog.json", {"registered": registered, "requested": MODEL})
        if not registered or not carrier.probe_route(logs, key):
            return False
        from scion.proposal.llm.client import LLMClient

        os.environ["SCION_REASONING_EFFORT"] = "high"
        client = LLMClient(
            model=MODEL, api_key=key, base_url="http://127.0.0.1:8080", timeout_sec=60
        )
        probe = {
            "model": MODEL,
            "dispatches_upper_bound": 1,
            "success": False,
            "started_utc": carrier.now(),
        }
        try:
            response = client.call_with_tool(
                "Return the word ready in the status field.",
                {
                    "name": "check_route",
                    "description": "Confirm the client route.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"status": {"type": "string", "enum": ["ready"]}},
                        "required": ["status"],
                        "additionalProperties": False,
                    },
                },
            )
            probe["success"] = response.get("status") == "ready"
            probe["usage"] = client.get_last_usage_metadata()
        except Exception as exc:  # noqa: BLE001 - expose only exception type across the credential boundary
            probe["error_type"] = type(exc).__name__
        finally:
            client.close()
            save(logs / "health.json", dict(probe, finished_utc=carrier.now()))
        return probe["success"]
    except Exception as exc:  # noqa: BLE001 - expose only exception type across the credential boundary
        save(logs / "route-error.json", {"error_type": type(exc).__name__})
        return False


def storage(extra=0):
    st = os.statvfs(ROOT)
    return (
        st.f_bavail * st.f_frsize >= RULES["min_free_bytes"] + extra
        and st.f_favail >= RULES["min_free_inodes"]
    )


def launch(row, logs, key, deadline, stop):
    if not storage(RULES["per_slot_reserve_bytes"]):
        return None, "storage_floor"

    # Preserve the original carrier's termination and evidence handling.
    def check():
        return stop() or ("storage_floor" if not storage() else None)

    return carrier.spawn(row, logs, key, min(deadline, time.monotonic() + 3600), check)


def collect(row, code, elapsed, forced):
    record, evidence, metrics, stop = carrier.slot_evidence(row, code, elapsed, forced)
    if not stop and (record["costs"]["formal_evaluated_rounds"] != 0 or metrics):
        stop = "unexpected_formal_or_missing_terminal"
    if not stop and (
        evidence["terminal_projection_matches"] is not True or not evidence["trace_budget_matches"]
    ):
        stop = "terminal_or_trace_gap"
    if not stop and record["disposition"] == "persistence_failure":
        stop = "persistence_failure"
    return record, evidence, metrics, stop


def preserve(row, status, summary, metrics):
    capture = carrier.retain_sources(row, status, summary, metrics)
    if read(Path(capture))["missing"]:
        raise OSError("missing initial or terminal tree")
    return capture


def run():
    data = read(ROOT / "run-plan.json")
    assert (
        read(OP / "freeze.json")["rules"] == RULES and read(PRIVATE / "references.json") == cases()
    )
    audit(data)
    assert not EXEC.exists() and not (ROOT / "runs").exists()
    assert storage(RULES["prelaunch_free_bytes"] - RULES["min_free_bytes"])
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
        collect=collect,
        preserve=preserve,
    )


if __name__ == "__main__":
    if not __debug__ or str(SOURCE / "scion") not in sys.path:
        raise SystemExit("use the frozen source and normal assertions")
    os.umask(0o077)
    if sys.argv[1:] == ["--run"]:
        try:
            run()
        except Exception as error:  # noqa: BLE001 - no exception messages with credentials
            raise SystemExit(type(error).__name__) from None
    elif sys.argv[1:] == ["--freeze"]:
        freeze()
    elif sys.argv[1:] == ["--audit"]:
        audit(plan())
        print("Paired offline evidence, exact model configuration and budgets verified.")
    else:
        raise SystemExit("--audit | --freeze | --run")
