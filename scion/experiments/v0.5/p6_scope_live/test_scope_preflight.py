"""Check that secondary cases and the actual research rendering stay in scope."""

from pathlib import Path

import pytest
import scope_preflight as gate
from scope_plan import CHECK, cases
from tools.p6_loop_evidence import read


@pytest.mark.parametrize("key", ["cv", "wh"])
def test_alternate_order_is_in_the_exclusion_set(key, monkeypatch):
    main = [cases(k).instances()["A"] for k in ("cv", "wh")]
    excluded = cases(key).instances()["X"]
    monkeypatch.setattr(gate.exposure, "_staged", lambda _: (main, [excluded]))
    with pytest.raises(ValueError, match="known exposure fixture"):
        gate.overlap(Path("/not-accessed"))


def test_controlled_no_provider_matrix(monkeypatch, tmp_path):
    guard = gate.SEALED
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    (tmp_path / "operator").mkdir()
    with pytest.raises(ValueError, match="used root"):
        gate.check()
    assert guard.parent == CHECK


def test_actual_prompt_must_include_question(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    from scope_batch import previous, visibility

    monkeypatch.setattr(previous, "_visibility", lambda *args: None)
    traces = tmp_path / "llm_traces"
    traces.mkdir()
    row = {"question": "真实题面"}
    entry = {
        "request_kind": "code_research_turn",
        "structured_context": {},
        "user_prompt": '"current_question":' + json.dumps(row["question"]),
        "system_blocks": [{"text": "common"}],
    }
    path = traces / "example.json"
    path.write_text(json.dumps(entry))
    p = SimpleNamespace(output=tmp_path)
    visibility(p, row, {}, {})
    context = {"research_question": {"current_question": row["question"]}}
    heading = "## Direct V3 Canonical Hypothesis Evidence\n"
    h = dict(
        entry,
        request_kind="hypothesis_research_turn",
        structured_context=context,
        system_blocks=[{"text": heading + json.dumps(context)}],
    )
    path.write_text(json.dumps(h))
    visibility(p, row, {}, {})
    for wrong in (
        entry | {"user_prompt": ""},
        entry | {"structured_context": context},
        h
        | {
            "system_blocks": [{"text": heading + json.dumps({"research_question": {}})}]
        },
        h | {"system_blocks": []},
    ):
        path.write_text(json.dumps(wrong))
        with pytest.raises(ValueError):
            visibility(p, row, {}, {})


def test_original_failure_visible_only():
    import os

    if not os.environ.get("P6_SCOPE_REHEARSAL"):
        pytest.skip("requires retained first rehearsal")
    gate.first_stop()


def test_originals_when_configured():
    import os

    if not os.environ.get("P6_SCOPE_REHEARSAL"):
        pytest.skip("Set P6_SCOPE_REHEARSAL to replay the retained exercises")
    root = Path(os.environ["P6_SCOPE_REHEARSAL"])
    assert root == gate.REHEARSAL
    assert gate.rehearsal()["counts"]["paired_complete_pages"] == 24
    actual = gate.calibration()
    assert len(actual["cvrp"]) == 12 and len(actual["warehouse"]["pairs"]) == 6
    prior = gate.overlap(root)
    assert prior["matches"] == 0 and prior["distinct"] == 6
    assert read(root, "operator/execution/batch-terminal.json")["started"] == 6


def test_settled_exercises_and_early_cut(tmp_path):
    import os

    from p6_scope_review import packets
    from scope_close import audit

    if not os.environ.get("P6_SCOPE_REHEARSAL"):
        pytest.skip("requires both terminal records")
    first = CHECK / "carrier01"
    second = gate.REHEARSAL
    assert not audit(first)["verified"]
    assert len(audit(second)["verified"]) == 6
    for root, expected in ((first, 1), (second, 6)):
        before, after, index = packets.collect(root)
        assert len(before) == len(after) == len(index) == 6
        assert (
            sum(x["H"]["status"] == "not_run" for x in before.values()) == 6 - expected
        )
        for label, row in index.items():
            if row["disposition"] == "not_run":
                continue
            assert (
                before[label]["H"]["status"]
                == before[label]["C"]["status"]
                == "recorded"
            )
            assert after[label]["C"]["window"]
            (measure,) = [
                e for e in after[label]["C"]["events"] if e["n"] == row["C_cutoff"]
            ]
            pair = measure["measurements"]
            assert len(pair) == 2 and measure["repair_room"]
            condition = "范围内其他单" if row["pair"].endswith("-O") else "题面指定"
            assert all(m["condition"] == condition for m in pair)
            assert "recomputed_objective" not in str(before[label])
    work = tmp_path / "initial"
    packets.review("initial", second, work)
    assert not (work / "alpha/after.json").exists()
    with pytest.raises((ValueError, FileNotFoundError)):
        packets.review("second", second, work)
