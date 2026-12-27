"""Real isolated H observations and manually selected C copies, without a provider."""

import json
from copy import deepcopy

import pytest
from execution import _handoff_projection
from inquiry_plan import ARMS
from scion.tests.test_public_research_sessions import hypothesis, note, observe, opened
from scion.tests.test_research_continuity import make_controller, read
from scion.tests.unit.proposal.test_code_research_session import _snapshot


@pytest.mark.parametrize("arm", ["base", "guide", "match", "note"])
@pytest.mark.parametrize("warehouse", [False, True], ids=("cv", "wh"))
def test_manual_handoff_keeps_only_configured_metadata(tmp_path, arm, warehouse):
    enabled = ARMS[arm]
    controller = make_controller(
        tmp_path,
        warehouse=warehouse,
        link_research_notes=True,
        **({enabled: True} if enabled else {}),
    )
    root = controller.service.materials.root
    config = json.loads((root / "configuration.json").read_bytes())
    h = opened(controller)
    hidden = note(h, "Not selected")["ref"]
    fixture = (root / h.entries[0]["ref"]).read_text()
    own = h.execute(
        {
            "action": "write_research",
            "kind": "input",
            "content": fixture,
            "supersedes_ref": hidden,
        }
    )["ref"]
    request = observe(h, input_ref=own)
    if warehouse:
        request["public_args"]["max_iterations"] = 2
    result = h.execute(request)
    assert result["data"] == "valid"
    observation = result["ref"]
    linked = note(
        h, "Selected note", evidence_refs=[observation], supersedes_ref=hidden
    )["ref"]
    index = {e["ref"]: e for e in h.entries}
    before = deepcopy(index)
    selection = [observation, linked, own]
    handoff = h.freeze_handoff(hypothesis(), selection)
    c = opened(controller, "code", handoff=handoff)
    context = c.augment(_snapshot(), actions=False).structured_context
    targets = context["research_handoff"]
    copies = dict(zip(selection, targets, strict=True))
    selected = context["research_material_index"][len(controller.fixtures) :]
    assert selected == c.handoff_entries
    _handoff_projection(index, copies, selected, config)
    assert index == before
    assert (
        index[observation]["dependencies"] and index[linked]["supersedes_ref"] == hidden
    )
    assert "dependencies" not in selected[1] and "supersedes_ref" not in selected[1]
    if arm in {"base", "guide"}:
        assert selected[0]["dependencies"] == index[observation]["dependencies"]
        assert selected[2]["supersedes_ref"] == hidden
    else:
        assert "dependencies" not in selected[0] and "supersedes_ref" not in selected[2]
    assert read(c, copies[observation]) == (root / observation).read_bytes()
    for ref in (
        hidden,
        own,
        observation,
        result["request_ref"],
        *result["output_refs"],
    ):
        assert ref not in c.visible
        answer = c.execute(
            {"action": "read_research", "ref": ref, "offset": 0, "length": 1}
        )
        assert answer["reason_code"] == "REF_NOT_VISIBLE"

    for i, field, value in (
        (0, "dependencies", [hidden]),
        (0, "origin_ref", linked),
        (0, "source_condition", None),
        (1, "dependencies", [observation]),
        (1, "supersedes_ref", hidden),
        (2, "supersedes_ref", linked),
        (2, "extra", "unselected"),
    ):
        altered = deepcopy(selected)
        altered[i][field] = value
        with pytest.raises(ValueError):
            _handoff_projection(index, copies, altered, config)
    if arm in {"base", "guide"}:
        altered = deepcopy(selected)
        del altered[0]["dependencies"]
        with pytest.raises(ValueError):
            _handoff_projection(index, copies, altered, config)
    for wrong in (selected[::-1], selected[:-1], selected + [index[hidden]]):
        with pytest.raises(ValueError):
            _handoff_projection(index, copies, wrong, config)
