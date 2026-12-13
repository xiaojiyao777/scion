"""Exercise the exact eight-row accounting and early stop without generation."""

import tempfile
from pathlib import Path

from launch import PRIVATE, carrier, collect, plan, read, run_guarded_batch, save


def exercise(stop):
    data = plan()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        for r in data["sequential_runs"]:
            r["campaign_dir"] = str(home / r["run_ref"])
            r["argv"][r["argv"].index("--campaign-dir") + 1] = r["campaign_dir"]

        def fake(row, logs, key, deadline, should_stop):
            root = Path(row["campaign_dir"])
            terminal = {"stop_reason": "research_concluded", "evaluated_rounds": 0}
            if stop and row["sequence"] == 2:
                terminal.update(
                    stop_reason="execution_blocked_infra",
                    last_execution_outcome={"reason_code": "PROVIDER_PROXY_UNAVAILABLE"},
                )
            for name in ("status.json", "campaign_summary.json"):
                save(
                    root / name,
                    {
                        "run_result": terminal,
                        "proposal_runtime": {"provider_calls": {"budget_admitted": 1}},
                    },
                )
            save(root / "llm_traces/a.json", {"model": "gpt-6.2-sol"})
            return (20 if "last_execution_outcome" in terminal else 0), None

        run_guarded_batch(
            carrier.run_batch,
            data,
            home / "logs",
            "",
            launch=fake,
            preflight=lambda *args: True,
            collect=collect,
            preserve=lambda *args: None,
        )
        summary = read(home / "logs/batch-terminal.json")
        assert summary["started"] == (2 if stop else 8)
        assert summary["dispositions"].get("not_run", 0) == (6 if stop else 0)
        assert summary["stop_reason"] == ("provider_proxy_unavailable" if stop else None)
        assert summary["admitted_dispatch_accounting_upper_bound"] == summary["started"]
        return summary


if __name__ == "__main__":
    save(PRIVATE / "carrier-rehearsal.json", [exercise(False), exercise(True)])
