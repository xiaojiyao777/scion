"""Only replay actual records or exercise the scalar decision rule. No public runs."""

import os
from pathlib import Path

import p6_choice_signals.exercise as ex
import pytest


@pytest.fixture
def record():
    folder = os.getenv("SCION_CHOICE_SIGNALS_RECORD")
    if not folder:
        pytest.skip("set SCION_CHOICE_SIGNALS_RECORD to a completed script exercise")
    return Path(folder)


def test_branch_never_depends_on_direction():
    assert ex.choose(1, 1) == ex.choose(2, 2) == "ready"
    assert ex.choose(1, 2) == ex.choose(2, 1) == "revise"


def test_replay(record):
    assert [r["choice"] for r in ex.batch(record).values()] == ["ready", "revise"] * 2


@pytest.mark.parametrize("problem", ["cv", "wh"])
def test_read_numbers_not_slot_name(record, problem):
    # Supply only a genuine seventh-turn context. Deliberately invert the extra label.
    for arm, label, expected in (("AS", "AF", "ready"), ("AF", "AS", "revise")):
        case = record / f"{problem}-{arm}"
        exported = ex.read(case, "export.json")
        patch = ex.PatchProposal(
            file_path=exported["path"],
            action="modify",
            code_content=ex.binary(case / "source", exported["path"]).decode()
            + "\n# trial\n",
        )
        assert (
            ex.action(
                problem, label, patch, 7, ex.delivered(ex.read(case, "turn-7.json"))
            )["action"]
            == expected
        )


@pytest.mark.parametrize(
    "bad",
    ["prior", "result", "late", "test", "ready", "comment", "role", "budget", "source"],
)
def test_reject_inconsistent_evidence(record, monkeypatch, bad):
    original = ex.read
    root = record / "cv-AF"

    def edited(folder, name):
        obj = original(folder, name)
        if name == "response-1.json" and bad == "prior":
            obj.pop("decision_note")
        if name == "turn-7.json":
            context = obj["context"]
            if bad == "result":
                context["public_observation"]["tool_results"][-1]["runs"][0].pop(
                    "readback"
                )
            if bad == "late":
                obj["user_prompt"] = original(root, "turn-6.json")["user_prompt"]
            if bad == "test":
                context["code_research"]["draft_revision"] = 2
        if name == "response-7.json" and bad == "ready":
            obj = {"action": "ready"}
        if name == "export.json" and bad == "comment":
            obj["source"] = (
                original(root, "response-1.json")["patch"]["new_string"]
                + "\n# capacity\n"
            )
        if name == "input/request.json" and bad == "budget":
            obj["public_args"]["time_limit_sec"] = 1
        if name == "record.json" and bad == "source":
            obj["usage"]["subject"]["started"] = False
        if name == "turn-7.json" and bad == "role":
            pair = context["public_observation"]["tool_results"][-1]
            pair["runs"].reverse()
            obj["user_prompt"] = ex.HEADER + ex.json.dumps(context)
        return obj

    monkeypatch.setattr(ex, "read", edited)
    with pytest.raises(ValueError):
        ex.verify(root, "cv", "AF", {})
