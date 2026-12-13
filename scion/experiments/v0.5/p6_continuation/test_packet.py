"""Offline negative controls for the timing and provenance distinctions in this study."""

import pytest
from audit import chain, process, quality
from continuation import read, save
from packet import enrich


def test_separate_prior_evaluator_and_arrival(tmp_path):
    src, dst = tmp_path / "stage", tmp_path / "out"
    label = "123"
    d = src / "process" / label
    d.mkdir(parents=True)
    (dst / "quality").mkdir(parents=True)
    result = "observation-000003/analysis.stdout"
    public = tmp_path / "public_research"
    (public / result).parent.mkdir(parents=True)
    (public / result).write_bytes(b"entire output")
    (d / "old.bin").write_bytes(b"prior note")
    (d / "new.bin").write_bytes(b"entire")
    events = [
        {
            "id": "T001",
            "session_turn": 0,
            "arrived": [
                {"ok": True, "action": "read_research", "imported": True, "body": "old.bin"},
                {
                    "ok": True,
                    "action": "observe",
                    "feedback": {"ref": "observation-000003/public.json", "output_refs": [result]},
                },
            ],
        },
        {
            "id": "T002",
            "session_turn": 0,
            "arrived": [
                {
                    "ok": True,
                    "action": "read_research",
                    "imported": False,
                    "body": "new.bin",
                    "kind": "output",
                    "origin": result,
                    "range": [0, 6],
                    "total": 13,
                }
            ],
        },
    ]
    save(d / "timeline.json", {"events": events})
    save(
        src / "quality" / "123.json",
        {
            "question": "q",
            "instance": {},
            "ended": "stop",
            "events": [{"id": "T001", "observation": {"execution": "completed"}}],
        },
    )
    enrich(src, dst, label, {"campaign_dir": str(tmp_path), "role": "with"}, "453")
    q = read(dst / "quality" / "123.json")
    first, second = q["events"]
    assert first["session"] == 1 and second["session"] == 2
    assert (
        dst / "quality" / first["evaluator"]["files"]["analysis.stdout"]
    ).read_bytes() == b"entire output"
    assert (dst / "quality" / second["file"]).read_bytes() == b"entire"
    assert (dst / "process" / label / "old.bin").read_bytes() == b"prior note"
    assert all(b"prior note" not in p.read_bytes() for p in (dst / "quality").iterdir())
    (public / result).write_bytes(b"entire output cites continuity/files/set-001/a")
    natural = tmp_path / "mentions"
    (natural / "quality").mkdir(parents=True)
    assert enrich(src, natural, label, {"campaign_dir": str(tmp_path), "role": "with"}, "453") == [
        "123-T001-1-analysis.stdout"
    ]
    (public / result).write_bytes(b"/runs/slot-01")
    other = tmp_path / "leak"
    (other / "quality").mkdir(parents=True)
    with pytest.raises(AssertionError):
        enrich(src, other, label, {"campaign_dir": str(tmp_path), "role": "with"}, "453")


def evidence():
    events = {
        f"T00{i}": {"session": 1, "success": True, "response": {"action": a}}
        for i, a in enumerate(["write_research", "observe", "read_research", "observe"], 1)
    }
    value = {
        "hit": True,
        "before": "T001",
        "request": "T002",
        "received": "T004",
        "revision": "T004",
        "next": "T004",
        "reason": "synthetic",
    }
    return events, value


@pytest.mark.parametrize(
    "fault", ["fresh", "late", "retrospective", "stop", "failed", "invented", "nonmeasure"]
)
def test_reject_impossible_order(fault):
    events, value = evidence()
    chain(value, events, {}, None, across=False)
    prior = {"T001": {}}
    chain(value, events, prior, "T002", across=True)
    if fault == "fresh":
        events["T004"]["session"] = 2
    elif fault == "late":
        value["revision"] = "T003"
    elif fault == "stop":
        events["T004"]["response"]["action"] = "conclude_research"
    elif fault == "failed":
        events["T004"]["success"] = False
    elif fault == "nonmeasure":
        events["T002"]["response"]["action"] = "read_research"
    elif fault == "invented":
        value["before"] = "T099"
    with pytest.raises(AssertionError):
        chain(value, events, prior, "T003" if fault == "retrospective" else "T002", across=True)


def test_previous_tag_cannot_be_sourced_from_current():
    events, value = evidence()
    no = {k: None for k in value}
    no.update(hit=False, reason="none")
    row = {
        "role": "with",
        "use": "revise",
        "old_claim": "T004",
        "delivery": "T001",
        "condition": "T002",
        "action": "T004",
        "quote_at": "T004",
        "quote": "x",
        "material": "a",
        "strict": value,
        "across": no,
    }
    timeline = {"role": "with", "events": [dict(v, id=k) for k, v in events.items()]}
    with pytest.raises(AssertionError):
        process(row, timeline, [{"id": "T001"}])
    row["old_claim"] = "T001"
    assert process(row, timeline, [{"id": "T001"}])[2] == ["T001"]


@pytest.mark.parametrize(
    "field,value", [("quote", "title"), ("evidence", ["T010"]), ("evidence", [])]
)
def test_quality_requires_visible_evidence(field, value):
    row = {
        "claim_at": "T001",
        "quality": "supported",
        "guess": "unknown",
        "guess_reason": "ambiguous",
        "claim": "x",
        "quote": "x",
        "evidence": ["T001"],
    }
    visible = [{"id": "T001", "text": "x"}]
    quality(row, visible)
    row[field] = value
    with pytest.raises(AssertionError):
        quality(row, visible)
