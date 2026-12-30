"""The C-side shortcut must never turn selection, copying or checking into receipt."""

import base64
from dataclasses import asdict, replace

import pytest
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.tests.test_matched_observations import match, measured, refs
from scion.tests.test_public_research_sessions import (
    config,
    hypothesis,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_result_delivery import fields, rendered, results_budget, turn


def request(ref):
    return {"action": "read_research", "handoff_observation": ref}


def pair(tmp_path, *, warehouse=False, materials=True, complete=True):
    ctrl = make_controller(
        tmp_path,
        matched_observations=True,
        handoff_readback=True,
        warehouse=warehouse,
        materials=materials,
    )
    h = opened(ctrl)
    first = observe(h)
    if warehouse:
        first["public_args"]["max_iterations"] = 2
    view = measured(h, first)
    assert "handoff_observation" not in fields(h.augment(turn()))
    assert h.execute(request(view["ref"]))["reason_code"] == "REQUEST_INVALID"
    group = refs(view)
    hand = h.freeze_handoff(
        hypothesis(), list(reversed(group)) if complete else group[:2]
    )
    c = opened(ctrl, "code", handoff=hand)
    return c, {e["origin_ref"]: e["ref"] for e in c.handoff_entries}, group


def test_c01_recording_and_dependencies():
    old = config(matched_observations=True)
    legacy = {
        k: v
        for k, v in asdict(old).items()
        if k not in ("note_readback", "handoff_readback", "paired_observations",
                     "compare_inputs", "followup_input")
    }
    assert old.recorded_options() == legacy
    for change in (
        {"handoff_readback": 1},
        {"note_readback": "yes"},
        {"handoff_readback": True, "matched_observations": False},
        {
            "note_readback": True,
            "public_observation_enabled": False,
            "matched_observations": False,
            "research_materials_enabled": True,
        },
    ):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(legacy | change)
    for key in ("handoff_readback", "note_readback"):
        current = normalize_public_research(legacy | {key: True})
        assert current.recorded_options() == legacy | {key: True}


@pytest.mark.parametrize("warehouse", [False, True])
@pytest.mark.parametrize("materials", [False, True])
def test_c02_exact_explicit_single_action(tmp_path, warehouse, materials):
    c, copies, group = pair(tmp_path, warehouse=warehouse, materials=materials)
    svc = c.service
    ask = request(copies[group[0]])
    initial = turn("code")
    assert "handoff_observation" in fields(c.augment(initial))
    assert "handoff_observation" not in fields(c.augment(initial, actions=False))
    c.controller.handoff_readback = False
    assert "handoff_observation" not in fields(c.augment(initial))
    assert c.execute(ask)["reason_code"] == "REQUEST_INVALID"
    c.controller.handoff_readback = True
    actions = svc.session_actions
    count = svc.usage["started_subjects"]
    got = c.execute(ask)
    assert svc.session_actions == actions + 1 and svc.usage["started_subjects"] == count
    c.record_result(results_budget(), got)
    after = c.augment(initial)
    assert initial.system_blocks == after.system_blocks
    assert rendered(after) == [got]
    for origin, page in zip(group, got["pages"], strict=True):
        data = (svc.materials.root / origin).read_bytes()
        assert page["ref"] == copies[origin] and page["complete"]
        assert base64.b64decode(page["data"]) == page["text"].encode() == data
    local = measured(c, match(copies[group[0]], "base"))
    assert c.execute(request(local["ref"]))["reason_code"] == "REF_NOT_VISIBLE"


def test_c03_reject_unselected_and_over_budget(tmp_path):
    c, copies, group = pair(tmp_path)
    ask = request(copies[group[0]])
    svc = c.service
    for bad in [
        ask | {"length": 1},
        ask | {"pages": []},
        request(None),
        request({}),
        request(""),
    ]:
        assert c.execute(bad)["reason_code"] == "REQUEST_INVALID"
    for bad in (group[0], copies[group[1]], "continuity/files/unavailable"):
        assert c.execute(request(bad))["reason_code"] == "REF_NOT_VISIBLE"
    original = svc.budget
    size = sum((svc.materials.root / ref).stat().st_size for ref in copies.values())
    for cut in [
        {"max_read_bytes": size - 1},
        {"max_collection_items": 2},
        {"max_files_per_action": 2},
    ]:
        svc.budget = replace(original, **cut)
        result = c.execute(ask)
        assert result["reason_code"] == "REQUEST_INVALID" and "pages" not in result
    svc.budget = replace(original, max_read_bytes=size)
    assert c.execute(ask)["ok"]
    c.branch = "another"
    assert c.execute(ask)["reason_code"] == "REF_NOT_VISIBLE"
    c, copies, group = pair(tmp_path / "partial", complete=False)
    assert "handoff_observation" not in fields(c.augment(turn("code")))
    assert not c.execute(request(copies[group[0]]))["ok"]


def test_c03_never_return_partial_or_changed_bytes(tmp_path):
    c, copies, group = pair(tmp_path)
    root = c.service.materials.root
    ask = request(copies[group[0]])
    for member in copies.values():
        path = root / member
        before = path.read_bytes()
        path.write_bytes(b"!" * len(before))
        refused = c.execute(ask)
        assert (
            refused["reason_code"] == "MATERIAL_UNAVAILABLE" and "pages" not in refused
        )
        path.write_bytes(before)
    (root / copies[group[-1]]).unlink()
    assert c.execute(ask)["reason_code"] == "REF_NOT_VISIBLE"
