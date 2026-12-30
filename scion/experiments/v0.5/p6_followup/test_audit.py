"""Read-only controls for the real CLI traces, with in-memory faults."""

import json
import os
from pathlib import Path

import pytest
from p6_boundary import run as base
from p6_followup import audit, exercise
from tools.p6_judgment_evidence import timeline

DEFAULT = (
    "/home/clawd/research/scion-experiments/v05-p6-followup-offline-20261230/matrix01"
)


@pytest.fixture(scope="module")
def matrix():
    folder = Path(os.getenv("P6_FOLLOWUP_MATRIX", DEFAULT))
    if not folder.is_dir():
        pytest.skip("requires retained offline exercise")
    return folder


def test_complete_offline_matrix(matrix):
    rows = audit.reconcile(matrix)
    assert sum(r["calls"] for r in rows) == 90
    assert sum(r["subjects"] for r in rows) == 38
    for row in rows:
        assert row["screen"] == ["SCREENING_FAIL_CASE_QUALITY"]
        assert row["reveal"] == (None if row["assignment"] == "open" else 9)
        if row["assignment"] == "X":
            assert row["action"] == {
                "explanation": 13,
                "change": 14,
                "retest": 15,
                "ready": 18,
            }
            assert [p["order"] for p in row["pairs"]] == ["A", "X", "X", "A"]
        else:
            assert row["action"] == {"ready": row["calls"]}
            assert [p["order"] for p in row["pairs"]] == ["A", "S"]


@pytest.mark.parametrize("location", ["user_prompt", "system_blocks", "tool_schema"])
def test_reject_early_order(matrix, monkeypatch, location):
    row = exercise.table()[1]
    folder = matrix / row["slot"]
    cases = base.cases_for(row["problem"])
    body = exercise.config(cases, row["assignment"])["followup_input"]
    log = timeline(folder / "campaign")
    original = audit.read

    def changed(root, name):
        record = original(root, name)
        if str(name).startswith("llm_traces/"):
            record[location] = json.dumps({"preloaded": body})
        return record

    monkeypatch.setattr(audit, "read", changed)
    with pytest.raises(ValueError, match="early delivery|exposure"):
        audit.delivery(folder, cases, row, log)
