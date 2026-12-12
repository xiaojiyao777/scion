"""Offline shared-route faults through the native CLI and P6 carrier boundary."""
from dataclasses import asdict, replace
import json
import sys

import pytest
import yaml
from typer.testing import CliRunner

from scion.cli.main import app
from scion.core.code_research_limits import CodeResearchLimits
from scion.proposal.llm.client import LLMClient
from scion.tests.test_p6_research_arms import QUESTION, config, cv, formal_fixtures, wh
from tools.p6_shared_proxy import STOP_FLAG, guarded_options, run_guarded_batch


def _arguments(directory, problem, output):
    spec = problem._problem_v1()
    (directory / "problem.yaml").write_text(yaml.safe_dump(spec.model_dump(mode="json", exclude_none=True)))
    formal_fixtures(directory, problem)
    public = config(research_materials_enabled=True, budget=replace(
        config().budget, max_source_bytes=64 * 1024**2, max_files_per_action=4000,
        max_storage_bytes=512 * 1024**2))
    for name, data in (
        ("question", {"current_question": QUESTION, "observations": []}),
        ("limits", asdict(CodeResearchLimits())),
        ("public", asdict(public)),
    ):
        (directory / f"{name}.json").write_text(json.dumps(data))
    return [
        sys.executable, "-B", "-m", "scion.cli.main", "run",
        "--problem", str(directory / "problem.yaml"), "--campaign-dir", str(output),
        "--run-intent", "formal_target", "--rounds", "4", "--time-limit-sec", "1",
        "--protocol", str(directory / "protocol.yaml"), "--split", str(directory / "split_manifest.yaml"),
        "--seeds", str(directory / "seed_ledger.yaml"), "--research-input", str(directory / "question.json"),
        "--code-research-limits", str(directory / "limits.json"), "--public-research", str(directory / "public.json"),
        "--provider-call-cap", "192", "--provider-transient-retries", "0", STOP_FLAG,
    ]


def _inject_unavailable(monkeypatch, problem):
    if problem is cv:
        monkeypatch.setenv("SCION_PROBLEM_DATA_ROOT", str(cv.CVRP_DIR))
    monkeypatch.setenv("SCION_API_KEY", "offline")
    monkeypatch.setenv("SCION_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("SCION_MODEL", "gpt-6.2-sol")
    calls = []

    def unavailable(self, prompt, *args, **kwargs):
        calls.append(len(prompt))
        exc = Exception("Error code: 401")
        exc.status_code = 401
        exc.body = {"error": {"message": "Not authenticated. Please login first at /",
                              "type": "invalid_request_error", "code": "invalid_api_key"}}
        raise exc

    monkeypatch.setattr(LLMClient, "_tool_call_once", unavailable)
    return calls


@pytest.mark.parametrize("problem", [cv, wh], ids=["cvrp", "warehouse"])
@pytest.mark.parametrize("guarded", [True, pytest.param(False, marks=pytest.mark.slow)])
def test_native_proxy_stop_and_unprotected_material_growth(tmp_path, monkeypatch, problem, guarded):
    output = tmp_path / "campaign"
    argv = _arguments(tmp_path, problem, output)
    calls = _inject_unavailable(monkeypatch, problem)
    if not guarded:
        argv.pop()
    result = CliRunner().invoke(app, argv[4:])
    assert result.exit_code == (20 if guarded else 21), (result.output, result.exception)
    status = json.loads((output / "status.json").read_bytes())
    terminal = status["run_result"]
    assert terminal == json.loads((output / "campaign_summary.json").read_bytes())["run_result"]
    assert terminal["evaluated_rounds"] == 0
    history = output / "research_history.jsonl"
    assert not history.exists() or not history.read_bytes()
    assert terminal["last_execution_outcome"]["reason_code"] == (
        "PROVIDER_PROXY_UNAVAILABLE" if guarded else "PROVIDER_CALL_CAP_EXHAUSTED")
    traces = sorted((output / "llm_traces").glob("*.json"))
    assert status["proposal_runtime"]["provider_calls"]["budget_admitted"] == len(calls) == len(traces)
    assert len(calls) == (1 if guarded else 192)
    envelope = json.loads((output / "resource_envelope.json").read_bytes())
    assert envelope.get("stop_on_proxy_unavailable", False) is guarded
    if guarded:
        assert _collect(output)[-1] == "provider_proxy_unavailable"
        return
    indexes = sorted((output / "public_research").glob("session-*-index.json"))
    assert len(indexes) == 193  # The cap rejects one more H before dispatch.
    expected = json.loads(indexes[1].read_bytes())["entries"]
    assert all(json.loads(p.read_bytes())["entries"] == expected for p in indexes[2:])
    projected = [json.loads(p.read_bytes())["structured_context"]["research_material_index"] for p in traces]
    assert projected.count(expected) == 191
    assert _collect(output)[-1] is None


def _collect(campaign, *, stop=None, extra_row=None):
    row = {"campaign_dir": str(campaign), "argv": [
        sys.executable, "-B", "-m", "scion.cli.main", "run",
        "--provider-transient-retries", "0", STOP_FLAG,
    ]}
    plan = {"model_policy": {"sdk_retries": 0, "scion_redispatch": 0},
            "sequential_runs": [row] + ([extra_row] if extra_row else [])}

    def serial(plan, log_dir, key, *, collect, **kwargs):
        return collect(row, 20, 1.0, stop)

    def collect(row, code, elapsed, forced):
        return {"disposition": "local_failure"}, {"trace_count": 0}, [], forced

    return run_guarded_batch(serial, plan, campaign, None, launch=None, preflight=None,
                             collect=collect, preserve=None)


@pytest.mark.parametrize("reason,expected", [
    ("PROVIDER_PROXY_UNAVAILABLE", "provider_proxy_unavailable"),
    ("PROVIDER_CALL_BLOCKED_INFRA", "provider_call_blocked_infra"),
    ("PROVIDER_BALANCE_EXHAUSTED", "provider_quota_or_balance_exhausted"),
    ("PROVIDER_TRANSIENT_RETRIES_EXHAUSTED", None),
    ("PROPOSAL_UNEXPECTED_FAILURE", None),
])
def test_carrier_uses_typed_outcome_without_trace(tmp_path, reason, expected):
    outcome = {"reason_code": reason, "stage": "proposal_code", "detail": "PROVIDER_PROXY_UNAVAILABLE"}
    terminal = {"run_result": {"stop_reason": "stopped", "last_execution_outcome": outcome}}
    (tmp_path / "status.json").write_text(json.dumps(terminal))
    record, _, _, stop = _collect(tmp_path)
    assert stop == expected
    if expected == "provider_proxy_unavailable":
        assert record["disposition"] == "infra_failure"
    assert _collect(tmp_path, stop="operator_interrupt")[-1] == "operator_interrupt"


def test_carrier_requires_consistent_terminal_and_checks_later_rows_before_start(tmp_path):
    assert _collect(tmp_path)[-1] == "formal_terminal_unavailable"
    for reason, expected in (("execution_blocked_infra", "formal_terminal_unavailable"),
                             ("OUTER_HARDWALL_EXCEEDED", None)):
        (tmp_path / "campaign_summary.json").write_text(json.dumps({"run_result": {"stop_reason": reason}}))
        assert _collect(tmp_path)[-1] == expected
    for name in ("status", "campaign_summary"):
        (tmp_path / f"{name}.json").write_text(json.dumps({"run_result": {"stop_reason": name}}))
    assert _collect(tmp_path)[-1] == "formal_terminal_conflict"
    with pytest.raises(ValueError):
        _collect(tmp_path, extra_row={"argv": ["run"]})


@pytest.mark.parametrize("options", [
    [], ["--provider-transient-retries", "0"], ["--provider-transient-retries", "1", STOP_FLAG],
    ["--provider-transient-retries", "0", STOP_FLAG, STOP_FLAG],
    ["--provider-transient-retries=1", "x", "--provider-transient-retries", "0", STOP_FLAG],
])
def test_p6_never_silently_enables_or_relaxes_stop(options):
    with pytest.raises(ValueError):
        guarded_options([sys.executable, "-B", "-m", "scion.cli.main", "run", *options])
