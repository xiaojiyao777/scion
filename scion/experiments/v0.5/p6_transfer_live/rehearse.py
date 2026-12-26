"""Run the serial carrier with scripted, tool-free conclusions and no network."""

import os
import sys
from pathlib import Path


def scripted():
    from unittest.mock import patch

    from scion.cli.main import app
    from scion.proposal.llm.client import LLMClient

    assert os.environ["SCION_API_KEY"] == "offline"
    with patch.object(
        LLMClient,
        "_tool_call_once",
        return_value={
            "action": "conclude_research",
            "reason": "Scripted rehearsal only.",
        },
    ):
        app(args=sys.argv[2:])


def rehearse():
    from launch import Batch, Originals
    from limits.fixtures import PROBE
    from pilot_plan import CHECK, PYTHON, plan, prepare, require, save
    from retention import retain
    from supervisor import enable_batch_reaper

    class Offline(Batch):
        def supply(self, mode):
            if mode == "probe":
                self.probe = PROBE

        def command(self, row):
            argv, env = super().command(row)
            env["SCION_BASE_URL"] = "http://127.0.0.1:1"
            return [
                PYTHON,
                "-B",
                str(Path(__file__).resolve()),
                "--script",
                *argv[4:],
            ], env

    require(
        len(sys.argv) == 2 and sys.argv[1].startswith("carrier"), "fresh rehearsal name"
    )
    root = CHECK / sys.argv[1]
    prepare(root, "rehearsal")
    enable_batch_reaper()
    save(
        root / "scripted.json",
        {"real_requests": 0, "synthetic_probe_and_replies": True},
    )
    end = Offline(root, plan(root), "offline", Originals(root), retain).run()
    print(end["status"], end["stop_reason"], end["dispositions"])
    require(end["status"] == "complete" and end["started"] == 12, "carrier failed")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["--script"]:
        scripted()
    else:
        rehearse()
