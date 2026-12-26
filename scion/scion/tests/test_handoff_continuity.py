"""A C handoff copy is evidence of a specific H publication, never an extra grant."""

import json
from copy import deepcopy

import pytest
from scion.tests.test_public_research_sessions import hypothesis, note, observe, opened
from scion.tests.test_research_continuity import make_controller, read


def original(session, ref):
    (entry,) = [e for e in session.entries if e.get("origin_ref") == ref]
    return entry


@pytest.mark.parametrize("warehouse", [False, True])
def test_c_handoff_dependencies_survive_close_and_import(tmp_path, warehouse):
    ctrl = make_controller(
        tmp_path / "from", warehouse=warehouse, link_research_notes=True
    )
    h = opened(ctrl)
    hidden = note(h, "same")
    selected = note(h, "same", evidence_refs=[hidden["ref"]])
    script = h.execute(
        {
            "action": "write_research",
            "kind": "script",
            "content": "from scion.observation.wire import emit, read_request\n"
            "emit({'inputs': len(read_request()['instance'])})\n",
        }
    )
    handoff = h.freeze_handoff(hypothesis(), [script["ref"], selected["ref"]])
    h.close()
    first = deepcopy(ctrl.continuity.rows)
    c = opened(ctrl, "code", handoff=handoff)
    code_script, code_note = c.handoff_entries
    assert "dependencies" not in code_note
    assert not set(c.visible).intersection(
        [hidden["ref"], selected["ref"], script["ref"]]
    )
    assert not any(ref.startswith("continuity/") for ref in c.visible)
    request = {
        "action": "observe",
        "mode": "analysis",
        "script_ref": code_script["ref"],
        "input_refs": [code_note["ref"], code_note["ref"]],
        "limits": observe(c)["limits"],
    }
    result = c.execute(request)
    assert result["execution"] == "completed" and result["reason_code"] == "COMPLETED"
    revision = note(c, "revise", supersedes_ref=code_note["ref"])
    old_projection = deepcopy(c.entries)
    c.close()
    assert ctrl.failure_reason is None and c.entries == old_projection
    assert ctrl.continuity.rows[: len(first)] == first
    assert not any(e["origin_ref"].startswith("handoff-") for e in ctrl.continuity.rows)

    imported = make_controller(
        tmp_path / "to", warehouse=warehouse, imports=[ctrl.continuity.root]
    )
    for fresh in (opened(ctrl), opened(imported)):
        source = original(fresh, selected["ref"])
        assert source["dependencies"] == [original(fresh, hidden["ref"])["ref"]]
        assert original(fresh, revision["ref"])["supersedes_ref"] == source["ref"]
        item = original(fresh, result["ref"])
        assert not item["missing_dependencies"]
        refs = [fresh._entry(ref)["origin_ref"] for ref in item["dependencies"]]
        prefix = [
            result["request_ref"],
            *result["output_refs"],
            script["ref"],
            selected["ref"],
            selected["ref"],
        ]
        assert refs[: len(prefix)] == prefix
        assert json.loads(read(fresh, item["dependencies"][0])) == request
        assert read(fresh, source["ref"]) == b"same"
        assert not any(ref.startswith("handoff-") for ref in fresh.visible)


@pytest.mark.parametrize(
    "fault", ["handoff", "original", "published", "deleted", "stale", "branch", "alias"]
)
def test_c_does_not_substitute_an_identical_unselected_note(tmp_path, fault):
    ctrl = make_controller(tmp_path)
    h = opened(ctrl)
    note(h, "same")
    selected = note(h, "same")
    handoff = h.freeze_handoff(hypothesis(), [selected["ref"]])
    h.close()
    if fault == "stale":
        note(opened(ctrl), "same")
    c = opened(
        ctrl,
        "code",
        handoff=handoff,
        branch="other" if fault == "branch" else "campaign",
    )
    ref = c.handoff_entries[0]["ref"]
    result = note(c, "change", supersedes_ref=ref)
    root = ctrl.service.materials.root
    published = ctrl.continuity.root / ctrl.continuity.local_refs[selected["ref"]]
    if fault in ("handoff", "original", "published"):
        {
            "handoff": root / ref,
            "original": root / selected["ref"],
            "published": published,
        }[fault].write_bytes(b"diff")
    elif fault == "deleted":
        published.unlink()
    elif fault == "alias":
        (tmp_path / "alias").hardlink_to(root / ref)
    c.close()
    if fault == "alias":
        assert ctrl.failure_reason == "PUBLIC_CLOSURE_INVALID"
        return
    assert ctrl.failure_reason is None
    row = original(opened(ctrl), result["ref"])
    assert row["supersedes_ref"] == f"continuity/missing/session-{c.ordinal:06d}/{ref}"
