"""Optional public H citations across session and campaign boundaries."""

import json
from dataclasses import asdict

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.config import (
    PublicResearchStop,
    load_public_research,
    normalize_public_research,
)
from scion.observation.material_prompt import GUIDE, HEADER
from scion.observation.source import ObservationError
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_public_research_sessions import (
    config,
    htests,
    hypothesis,
    note,
    observe,
    opened,
)
from scion.tests.test_research_continuity import bundle, make_controller, read
from scion.tests.test_research_investigation import CONCLUDE, HScript, context
from scion.tests.unit.proposal.test_code_research_session import (
    _snapshot as code_snapshot,
)


def by_original(session, ref):
    (item,) = [entry for entry in session.entries if entry.get("origin_ref") == ref]
    return item


@pytest.mark.parametrize("key", ["link_research_notes", "group_source_rows"])
def test_explicit_config_only(tmp_path, key):
    raw = asdict(config(research_materials_enabled=True))
    for name in ("link_research_notes", "group_source_rows"):
        raw.pop(name)
    original = normalize_public_research(raw)
    assert not original.link_research_notes and not original.group_source_rows
    path = tmp_path / "public.json"
    path.write_text(json.dumps({**raw, key: True}))
    assert getattr(load_public_research(path), key) is True
    for row in [
        {**raw, key: 1},
        {**raw, key: None},
        {**raw, key: True, "research_materials_enabled": False},
    ]:
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(row)


@pytest.mark.parametrize(
    "links,grouped", [(False, False), (True, False), (False, True), (True, True)]
)
def test_independent_optional_h_views(tmp_path, links, grouped):
    ctrl = make_controller(
        tmp_path, observation=False, link_research_notes=links, group_source_rows=grouped
    )
    h = opened(ctrl)
    h.research_context = context
    initial = list(h.visible)
    script = HScript(
        [
            observe(h),
            {
                "action": "write_research",
                "kind": "note",
                "content": "optional",
                "evidence_refs": [initial[0]],
            },
            {"action": "write_research", "kind": "note", "content": "plain"},
            CONCLUDE,
        ]
    )
    runner = HypothesisResearchSession(
        script, CodeResearchLimits(max_turns=4), observation_session=h
    )
    assert runner.run(htests._snapshot()) == h.conclusion and h.conclusion is not None
    before = script.snapshots[0]
    assert (GUIDE in before.user_prompt) is grouped
    assert ("evidence_refs" in before.user_prompt) is links
    assert ("evidence_refs" in json.dumps(before.provider_tool)) is links
    assert [e["ref"] for e in before.structured_context["research_material_index"]] == list(initial)
    if not grouped:
        assert (
            json.loads(before.user_prompt.rpartition(HEADER)[2])["research_material_index"]
            == h.entries[: len(initial)]
        )
    refused, linked, plain = script.snapshots[-1].structured_context["public_observation"][
        "tool_results"
    ]
    assert refused["reason_code"] == "REQUEST_INVALID"
    assert linked["ok"] is links
    assert plain["ok"]
    assert before.structured_context["public_observation"]["tool_results"] == []
    h.close()
    assert ctrl.failure_reason is None


@pytest.mark.parametrize("warehouse", [True, False])
def test_follow_note_to_original_observation_after_close_and_fresh_import(tmp_path, warehouse):
    flags = {"link_research_notes": True, "group_source_rows": True, "warehouse": warehouse}
    ctrl = make_controller(tmp_path / "start", **flags)
    h = opened(ctrl)
    request = observe(h)
    if warehouse:
        request["public_args"]["max_iterations"] = 2
    result = h.execute(request)
    assert result["data"] == "valid"
    refs = [result["ref"], request["input_ref"]]
    original = refs.copy()
    saved = note(h, "What remains unknown under the same budget?", evidence_refs=refs)
    assert saved["dependencies"] == original
    refs.clear()
    saved["dependencies"].clear()
    assert h.entries[-1]["dependencies"] == original
    h.close()
    second = opened(ctrl)
    prior = by_original(second, saved["ref"])
    assert [second._entry(ref)["origin_ref"] for ref in prior["dependencies"]] == original
    revision = note(
        second,
        "Independent check pending",
        supersedes_ref=prior["ref"],
        evidence_refs=[prior["ref"], prior["dependencies"][0]],
    )
    second.research_context = context
    conclusion = second.conclude_research({**CONCLUDE, "note_refs": [revision["ref"]]})
    assert conclusion == second.conclusion
    second.close()
    new = make_controller(tmp_path / "new", imports=[ctrl.continuity.root], **flags)
    fresh = opened(new)
    end = by_original(fresh, conclusion.ref)
    (updated,) = end["dependencies"]
    updated = fresh._entry(updated)
    old, measurement = updated["dependencies"]
    entry = fresh._entry(old)
    assert updated["supersedes_ref"] == old
    assert read(fresh, old) == b"What remains unknown under the same budget?"
    assert read(fresh, updated["ref"]) == b"Independent check pending"
    observed, fixture = entry["dependencies"]
    assert observed == measurement
    assert fixture != request["input_ref"] and fixture in fresh._entry(observed)["dependencies"]
    assert json.loads(read(fresh, observed))["data"] == "valid"
    assert json.loads(read(fresh, by_original(fresh, result["request_ref"])["ref"])) == request
    assert not fresh.conclusion and new.service.usage["started_subjects"] == 0
    assert fresh.execute(observe(fresh, role="retained"))["reason_code"] == "REQUEST_INVALID"


def test_handoff_only_selected_local_note(tmp_path):
    ctrl = make_controller(tmp_path, link_research_notes=True, group_source_rows=True)
    first = opened(ctrl)
    original = note(first, "not handed off")
    first.close()
    h = opened(ctrl)
    old = by_original(h, original["ref"])["ref"]
    new = note(h, "selected", supersedes_ref=old, evidence_refs=[old])
    plain = note(h, "selected too", supersedes_ref=old)
    with pytest.raises(ObservationError, match="REF_NOT_VISIBLE"):
        h.freeze_handoff(hypothesis(), [old])
    handoff = h.freeze_handoff(hypothesis(), [new["ref"], plain["ref"]])
    h.close()
    code = opened(ctrl, "code", handoff=handoff)
    assert old not in handoff.entries_json
    material = code.service.materials.root / "handoff-000001/index.json"
    assert json.loads(material.read_bytes()) == json.loads(handoff.entries_json)
    assert read(code, code.handoff_entries[0]["ref"]) == b"selected"
    assert (
        code.execute({"action": "read_research", "ref": old, "offset": 0, "length": 5})[
            "reason_code"
        ]
        == "REF_NOT_VISIBLE"
    )
    assert note(code, "not allowed", evidence_refs=[])["reason_code"] == "REQUEST_INVALID"
    original_code = code_snapshot()
    snap = code.augment(original_code, actions=False)
    assert old not in snap.user_prompt and GUIDE not in snap.user_prompt
    assert snap.provider_tool == original_code.provider_tool
    assert all("dependencies" not in e and "supersedes_ref" not in e for e in code.handoff_entries)
    code.close()
    again = opened(ctrl)
    assert by_original(again, new["ref"])["dependencies"] == [old]


def test_rejections_before_write_and_accounting(tmp_path):
    ctrl = make_controller(tmp_path, link_research_notes=True)
    h = opened(ctrl)
    ref = h.visible[0]
    count = ctrl.service.session_actions
    size = len(h.entries)
    for refs, reason in [
        (ref, "REQUEST_INVALID"),
        ([ref, ref], "REQUEST_INVALID"),
        ([{}], "REQUEST_INVALID"),
        (["missing/file"], "REF_NOT_VISIBLE"),
        ([ref] * (ctrl.service.budget.max_collection_items + 1), "REQUEST_INVALID"),
    ]:
        assert note(h, evidence_refs=refs)["reason_code"] == reason
    assert (
        note(h, "x" * ctrl.service.budget.max_input_bytes, evidence_refs=[ref])["reason_code"]
        == "INPUT_INVALID"
    )
    for kind in ("script", "input"):
        reply = h.execute(
            {"action": "write_research", "kind": kind, "content": "{}", "evidence_refs": []}
        )
        assert reply["reason_code"] == "REQUEST_INVALID"
    assert ctrl.service.session_actions == count + 8 and len(h.entries) == size
    assert not list(ctrl.service.materials.root.glob("materials/*.note"))
    assert note(h, evidence_refs=[])["dependencies"] == []


def test_missing_is_not_substituted_after_second_import(tmp_path):
    root = tmp_path / "bundle"
    raw = bundle(root, content=b"why?", dependencies=["materials/000001.input"])
    raw["entries"].append(
        {
            "ref": "materials/000001.input",
            "kind": "input",
            "phase": "public",
            "bytes": 1,
            "source_condition": None,
        }
    )
    (root / "index.json").write_text(json.dumps(raw))
    ctrl = make_controller(tmp_path / "one", imports=[root], link_research_notes=True)
    first = opened(ctrl)
    local = first.entries[0]["ref"]
    target = by_original(first, local)
    assert local in first.visible and target["availability"] == "unavailable"
    assert note(first, evidence_refs=[target["ref"]])["reason_code"] == "MATERIAL_UNAVAILABLE"
    prior = by_original(first, "files/same.note")
    assert prior["missing_dependencies"] == [target["ref"]]
    newer = note(first, "The old input is missing", evidence_refs=[prior["ref"]])
    first.close()
    other = make_controller(tmp_path / "two", imports=[ctrl.continuity.root])
    fresh = opened(other)
    (ref,) = by_original(fresh, newer["ref"])["dependencies"]
    assert read(fresh, ref) == b"why?"
    (missing,) = fresh._entry(ref)["missing_dependencies"]
    assert (
        fresh.execute({"action": "read_research", "ref": missing, "offset": 0, "length": 1})[
            "reason_code"
        ]
        == "MATERIAL_UNAVAILABLE"
    )
