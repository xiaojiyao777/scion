"""Exercise real terminal accounting through an offline CLI with a fake transport."""

import pytest
from scion.cli.main import app
from scion.proposal.llm.client import LLMClient
from scion.tests.test_p6_shared_proxy import _arguments, _inject_unavailable, cv, wh
from typer.testing import CliRunner

from . import check_argv, check_slot


@pytest.mark.parametrize("problem", [cv, wh], ids=("cv", "wh"))
@pytest.mark.parametrize("proxy", [False, True], ids=("concluded", "proxy"))
def test_terminal_without_network(tmp_path, monkeypatch, problem, proxy):
    output = tmp_path / "campaign"
    argv = _arguments(tmp_path, problem, output)
    end = argv.index("--time-limit-sec")
    argv[argv.index("--run-intent") : end + 2] = [
        "--run-intent",
        "investigation",
        "--formal-stage-limit",
        "1",
        "--time-limit-sec",
        "5",
    ]
    argv[argv.index("--provider-call-cap") + 1] = "144"
    argv[-1:-1] = ["--outer-hardwall-sec", "3600", "--isolate-formal"]
    check_argv(argv)
    calls = _inject_unavailable(monkeypatch, problem)
    if not proxy:

        def conclude(self, *args):
            calls.append(1)
            return {"action": "conclude_research", "reason": "No further evidence."}

        monkeypatch.setattr(LLMClient, "_tool_call_once", conclude)
    result = CliRunner().invoke(app, argv[4:])
    assert result.exit_code == (20 if proxy else 0), (result.output, result.exception)
    row = {"campaign_dir": str(output), "run_ref": "slot-01"}
    record, evidence, metrics, stop = check_slot(row, result.exit_code, 2.5)
    assert stop == ("provider_proxy_unavailable" if proxy else None), evidence["issues"]
    assert evidence["issues"] == ([stop] if stop else [])
    assert record["costs"]["physical_calls"] == len(calls) == 1
    assert record["costs"]["input_tokens"] is None and not metrics
