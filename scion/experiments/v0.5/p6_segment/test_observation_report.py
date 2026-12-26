"""Offline tests with temporary public outputs, without a solver."""

import json

import pytest
from observation_report import summarize


def test_check_reader_and_output_scope(tmp_path):
    f = tmp_path / "public_research/observation-000001"
    f.mkdir(parents=True)
    obs = {
        "mode": "subject_run",
        "source_condition": {"role": "draft"},
        "data": "valid",
        "usage": {"subject": {"limits": {"output_bytes": 100}}},
        "reason_code": "COMPLETED",
    }
    (f / "record.json").write_text(json.dumps(obs))
    (f / "subject.result").write_bytes(b"output")
    (f / "public_request.json").write_text("{}")
    ledger = {
        "dispositions": [
            {"run_ref": "plan/B", "terminal_ref": str(tmp_path / "summary.json")}
        ]
    }
    capture = [
        {
            "sequence": 1,
            "arm": "B",
            "stratum": "warehouse/open",
            "observations": [{}],
            "reads": [{"ref": "observation-000002/subject.result"}],
        }
    ]
    with pytest.raises(ValueError, match="checker evidence"):
        summarize(ledger, capture)
    (f / "checker.result").write_text(
        json.dumps({"feasibility": "pass", "consistency": "pass"})
    )
    detail = summarize(ledger, capture)["observations"]
    assert detail[0]["reads"] == []
    assert detail[0]["captured_result_bytes"] == 6
    capture[0]["arm"] = "A"
    with pytest.raises(ValueError, match="process order"):
        summarize(ledger, capture)
