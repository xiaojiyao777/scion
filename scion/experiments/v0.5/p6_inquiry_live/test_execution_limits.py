"""Exercise inquiry billing with the native CLI and synthetic accounting gaps."""

import json
import socket
from types import SimpleNamespace

import limits
import pytest
import stop_policy as policy
from limits.fixtures import PROBE
from scion.cli.main import app
from scion.proposal.llm.client import LLMClient
from scion.tests.test_p6_shared_proxy import _arguments, _inject_unavailable, cv, wh
from typer.testing import CliRunner


def test_separate_accounting():
    assert limits.BUDGET["physical_calls"] == 144
    assert limits.CEILING["outer_wall_seconds"] == 43200
    assert limits.RULES["prelaunch_free_bytes"] == 14 * 2**30
    assert (
        policy.BUDGET["physical_calls"] == policy.settle.LIMITS["physical_calls"] == 112
    )
    assert (
        policy.BUDGET["outer_wall_seconds"]
        == policy.settle.LIMITS["outer_wall_seconds"]
        == 2700
    )
    assert policy.CEILING["outer_wall_seconds"] == 32400
    assert policy.CEILING["physical_calls"] == 1792
    assert policy.RULES["total_generation_ceiling"] == 1793


@pytest.mark.parametrize(
    "phase, floor", [("prelaunch", 12), ("slot", 9.5), ("running", 8)]
)
def test_protected_space(phase, floor, monkeypatch):
    stat = SimpleNamespace(f_favail=100000, f_bavail=int(floor * 2**30), f_frsize=1)
    monkeypatch.setattr("os.statvfs", lambda _: stat)
    assert not policy.storage_stop(".", phase)
    stat.f_bavail -= 1
    assert policy.storage_stop(".", phase) == "storage_floor"
    stat.f_bavail += 1
    stat.f_favail -= 1
    assert policy.storage_stop(".", phase) == "inode_floor"


@pytest.mark.parametrize("problem", [cv, wh], ids=("cv", "wh"))
@pytest.mark.parametrize("proxy", [False, True], ids=("concluded", "proxy"))
def test_terminal_without_network(tmp_path, monkeypatch, problem, proxy):
    def offline(*_):
        pytest.fail("unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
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
    argv[argv.index("--provider-call-cap") + 1] = "112"
    argv[-1:-1] = ["--outer-hardwall-sec", "2700", "--isolate-formal"]
    policy.check_argv(argv)
    calls = _inject_unavailable(monkeypatch, problem)
    if not proxy:

        def conclude(self, *args):
            calls.append(1)
            return {"action": "conclude_research", "reason": "No further evidence."}

        monkeypatch.setattr(LLMClient, "_tool_call_once", conclude)
    result = CliRunner().invoke(app, argv[4:])
    assert result.exit_code == (20 if proxy else 0), (result.output, result.exception)
    row = {"campaign_dir": str(output), "run_ref": "slot-01"}
    record, evidence, metrics, stop = policy.check_slot(row, result.exit_code, 2.5)
    assert stop == ("provider_proxy_unavailable" if proxy else None), evidence["issues"]
    assert evidence["issues"] == ([stop] if stop else [])
    assert record["costs"]["physical_calls"] == len(calls) == 1
    assert record["costs"]["input_tokens"] is None and not metrics
    assert policy.check_slot(row, result.exit_code, 2700)[-1] == (
        stop or "slot_wall_cap"
    )

    if proxy:
        for trace in (output / "llm_traces").glob("*.json"):
            trace.unlink()
        bad, _, _, stop = policy.check_slot(row, result.exit_code, 1)
        assert stop == "provider_proxy_unavailable"
        assert bad["admitted_dispatch_accounting_upper_bound"] == 112
        return

    rows = [record | {"run_ref": f"slot-{n:02}"} for n in range(1, 17)]
    end = policy.tally(rows, PROBE, 32399.5)
    assert end["status"] == "complete" and end["generation_upper_bound"] == 17
    assert policy.tally(rows, PROBE, 32400)["stop_reason"] == "batch_wall_cap"
    assert policy.tally(rows[::-1], PROBE, 1)["status"] == "incomplete"
    assert policy.tally(rows[:-1], PROBE, 1)["status"] == "incomplete"
    rows[0]["batch_stop"] = "operator_interrupt"
    assert policy.tally(rows, PROBE, 1)["stop_reason"] == "dispatch_after_stop"
    for name in ("status.json", "campaign_summary.json"):
        path = output / name
        data = json.loads(path.read_bytes())
        data["proposal_runtime"]["provider_calls"]["budget_admitted"] = 113
        path.write_text(json.dumps(data))
    excess, _, _, stop = policy.check_slot(row, result.exit_code, 1.5)
    assert stop and excess["admitted_dispatch_accounting_upper_bound"] == 113
