"""Timing, authority and negative controls for the independent evidence pass."""

from base64 import b64encode
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


def local(name):
    # The historical continuation study also has packet.py and audit.py.
    spec = spec_from_file_location(f"pursuit_{name}", Path(__file__).with_name(f"{name}.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit, packet = local("audit"), local("packet")


def test_private_body_and_earlier_name_stay_distinct(tmp_path):
    public, previous, qdir, process = [tmp_path / k for k in ["current", "old", "q", "p"]]
    for p in (public, previous, qdir, process):
        p.mkdir()
    old = "continuity/files/set-000001/000003.bin"
    new = "materials/000001.input"
    oldfile = public / old
    oldfile.parent.mkdir(parents=True)
    oldfile.write_bytes(b"prior")
    (previous / "old.input").write_bytes(b"prior")
    (public / "materials").mkdir()
    (public / new).write_bytes(b"local")
    entries = {
        old: {
            "origin_scope": "import-000001/s",
            "origin_ref": new,
            "reference_origins": [{"ref": "old.input"}],
            "bytes": 5,
            "kind": "input",
        },
        new: {"bytes": 5, "kind": "input"},
    }
    visible = []
    for k, ref in enumerate((old, new)):
        item = {
            "action": "read_research",
            "ok": True,
            "ref": ref,
            "encoding": "base64",
            "offset": 1,
            "next_offset": 4,
            "total_bytes": 5,
            "complete": False,
            "data": b64encode((public / ref).read_bytes()[1:4]).decode(),
        }
        packet.arrival(item, entries, process, qdir, f"123-T00{k}", public, {}, previous, visible)
    assert len(visible) == 1 and visible[0]["range"] == [1, 4]
    assert [p.read_bytes() for p in qdir.iterdir()] == [b"oca"]
    assert (process / "123-T000.bin").read_bytes() == b"rio"
    assert packet.anonymize([old, new, old], {}) == ["document-1", "document-2", "document-1"]


def test_not_run_is_exported_and_group_hidden(tmp_path):
    (tmp_path / "quality").mkdir()
    d = {"terminal_reason": "stopped", "disposition": "not_run", "run_ref": "slot-01"}
    case = {"question": "q", "instance": {}, "reference": "r"}
    row = {
        "role": "group",
        "run_ref": "slot-01",
        "imported": True,
        "campaign_dir": str(tmp_path / "unused"),
        "previous_library": "legacy",
    }
    record = packet.export(tmp_path, "123", row, d, case, "prior-cv")
    q = packet.read(tmp_path / "quality/123.json")
    t = packet.read(tmp_path / "process/123/timeline.json")
    assert q["events"] == t["events"] == [] and not record["traces"]
    assert "role" not in q and "previous" not in q
    assert t["role"] == "with" and t["previous"] == "prior-cv"


@pytest.mark.parametrize("fault", ["future", "failed", "absent", "invented"])
def test_claim_requires_actual_earlier_evidence(fault):
    visible = [{"id": "T001", "success": True}, {"id": "T002", "text": "word", "success": True}]
    row = {
        "quality": "supported",
        "claim": "x",
        "claim_at": "T002",
        "quote": "word",
        "guess": "unknown",
        "guess_reason": "no",
        "evidence": ["T001"],
    }
    audit.quality(row, visible)
    if fault == "future":
        visible.append({"id": "T003", "success": True})
        row["evidence"] = ["T003"]
    if fault == "failed":
        visible[0]["success"] = False
    if fault == "absent":
        row["evidence"] = []
    if fault == "invented":
        row["quote"] = "else"
    with pytest.raises(AssertionError):
        audit.quality(row, visible)


def sequence():
    events = {}
    previous = []
    for i, act in enumerate(
        [
            "read_research",
            "write_research",
            "observe",
            "read_research",
            "write_research",
            "observe",
            "conclude_research",
        ],
        1,
    ):
        tag = f"T{i:03d}"
        events[tag] = {
            "id": tag,
            "success": True,
            "session": 1,
            "response": {"action": act, "mode": "subject_run"},
            "arrived": previous,
            "other_results": [],
        }
        entry = {"action": act, "ok": True}
        if act == "observe":
            entry["feedback"] = {
                "mode": "subject_run",
                "usage": {"started_subjects": 1},
                "capture": "complete",
                "execution": "completed",
                "data": "valid",
            }
        previous = [entry]
    chain = {
        "kind": "inherited",
        "before": "T002",
        "before_quote": "a",
        "request": "T003",
        "received": "T005",
        "revision": "T005",
        "revision_quote": "b",
        "next": "T006",
        "old": "T015",
        "delivery": "T002",
        "reason": "x",
    }
    row = {
        "role": "with",
        "material": "x",
        "ending": "sound",
        "old_claim": "T015",
        "condition": "T005",
        "use": "revise",
        "delivery": "T002",
        "actions": ["T006", "T007"],
        "chains": [chain],
        "quote_at": "T005",
        "quote": "b",
    }
    t = {"events": list(events.values()), "role": "with", "ended": "research_concluded"}
    return t, events, row, chain


@pytest.mark.parametrize(
    "fault",
    [
        "fresh",
        "late",
        "nonmeasurement",
        "failed",
        "unread",
        "missing",
        "unstarted",
        "partial",
        "stop",
        "plan",
        "no_feedback",
        "nonarrival",
    ],
)
def test_require_measurement_revision_and_execution(fault):
    _, events, row, c = sequence()
    prior = {"T015": {}}
    audit.chain(c, events, prior, row["actions"])
    if fault == "fresh":
        events["T002"]["session"] = 2
    if fault == "late":
        c["delivery"] = "T005"
    if fault == "nonmeasurement":
        events["T003"]["response"]["action"] = "read_research"
    if fault == "failed":
        events["T005"]["success"] = False
    if fault == "unread":
        c["received"] = "T007"
    if fault == "missing":
        c["old"] = "T002"
    if fault == "unstarted":
        events["T007"]["arrived"][0]["feedback"]["usage"]["started_subjects"] = 0
    if fault == "partial":
        events["T004"]["arrived"][0]["feedback"]["capture"] = "partial"
    if fault == "stop":
        c["next"] = "T007"
    if fault == "plan":
        c["next"] = "T005"
    if fault == "no_feedback":
        del events["T007"]
    if fault == "nonarrival":
        events["T005"]["arrived"] = []
    with pytest.raises(AssertionError):
        audit.chain(c, events, prior, row["actions"])


def test_usage_may_conclude_but_not_after_a_technical_failure():
    t, _, row, _ = sequence()
    row.update(actions=["T007"], chains=[])
    audit.process(row, t, {"T015": {}})
    t["ended"] = "storage_floor"
    with pytest.raises(AssertionError):
        audit.process(row, t, {"T015": {}})


def test_independent_local_revision_without_previous_material():
    t, _, row, c = sequence()
    t["role"] = "empty"
    c.update(kind="local", old=None, delivery=None)
    row.update(role="empty", use="independent", old_claim=None, delivery=None, actions=[])
    audit.process(row, t, {})
    c.update(kind="inherited")
    with pytest.raises(AssertionError):
        audit.process(row, t, {})
