"""Evidence checks use the public instance and actual checker call, not a filename or score."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1]))
from p6_focus_live import accounting as evidence


def test_solver_tracks_instance_identity_independent_of_the_name_and_score(tmp_path, monkeypatch):
    src = tmp_path / "previous"
    monkeypatch.setattr(evidence, "previous", SimpleNamespace(ROOT=src))
    root = tmp_path / "public"
    slot = root / "obs"
    old = src / "runs/slot-06/public_research/observation-000001"
    for folder in [slot, old]:
        for part in ["subject", "checker", "runner"]:
            evidence.save(folder / part / "entry", {"part": part})
    entry = "local.input"
    inst = {"q": [9, 11]}
    req = {"input_ref": entry, "seed": 17, "public_args": {}, "source_role": "current"}
    item = {
        "execution": "completed",
        "data": "valid",
        "ref": "obs/result",
        "request_ref": "obs/req",
    }
    usage = {"started": True, "returncode": 0, "reason_code": "COMPLETED"}
    evidence.save(slot / "record.json", {"usage": {"subject": usage, "checker": usage}})
    evidence.save(root / entry, inst)
    evidence.save(slot / "input/instance.json", inst)
    evidence.save(slot / "input/request.json", dict(req, instance=inst, source_config={}))
    evidence.save(slot / "subject.result", {"outcome": "returned", "solution": [1]})
    check = slot / "checker_input/request.json"
    evidence.save(check, {"instance": inst, "solution": [1]})
    evidence.save(
        slot / "checker.result",
        {"feasibility": "pass", "consistency": "pass", "recomputed_objective": 599},
    )
    index = {entry: {"origin_scope": "import-000001"}}

    def call(instance):
        return evidence.solver(root, item, req, {"instance": instance, "key": "cv"}, index, "T002")

    assert not call({"q": [13, 7]})["current"]
    assert call(inst)["current"]
    assert not call({"q": [9.0, 11]})["current"]
    check.write_text('{"instance":{"q":[9,11]},"solution":[2]}')
    with pytest.raises(ValueError, match="different checked solution"):
        call(inst)


def test_analysis_limit_applies_to_both_raw_and_encoded_input():
    from p6_focus_live.feedback import lengths

    budget = {"max_input_bytes": 262144, "max_json_depth": 30, "max_collection_items": 20000}
    small = lengths({"foo": b"a" * 117210}, budget)
    large = lengths({"foo": b"a" * 233505}, budget)
    assert small["decode_error"] is None
    assert large["decoded_bytes"] < large["limit"] < large["encoded_bytes"]
    assert large["decode_error"] == "INPUT_SIZE_LIMIT"
    exact = dict(budget, max_input_bytes=large["encoded_bytes"])
    assert lengths({"foo": b"a" * 233505}, exact)["decode_error"] is None
