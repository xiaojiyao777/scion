"""Visibility of real H constraints and atomic delivery to C. No provider."""

import base64

import pytest
from pydantic import ValidationError
from scion.observation.source import ObservationError
from scion.proposal.hypothesis_research_session import (
    bind_hypothesis_research_turn_tool,
)
from scion.proposal.schemas import HYPOTHESIS_TOOL, HypothesisProposalInput
from scion.tests.test_public_research_sessions import (
    controller,
    hypothesis,
    observe,
    opened,
)
from scion.tests.unit.proposal import test_hypothesis_research_session as ht


@pytest.mark.parametrize("action", ["modify", "remove", "create_new"])
def test_anchor_always_required(action):
    payload = dict(ht._hypothesis(), action=action)
    HypothesisProposalInput(**payload)
    for bad in (None, "", " "):
        with pytest.raises(ValidationError):
            HypothesisProposalInput(**dict(payload, target_file=bad))
    del payload["target_file"]
    with pytest.raises(ValidationError):
        HypothesisProposalInput(**payload)


@pytest.mark.parametrize("count", [1, 2])
def test_h_schema_in_deliberation(count):
    bound = bind_hypothesis_research_turn_tool(
        HYPOTHESIS_TOOL, max_hypothesis_candidates=count
    )
    (candidate,) = [
        x["properties"]["hypothesis"]
        for x in bound["input_schema"]["oneOf"]
        if "hypothesis" in x["properties"]
    ]
    assert "target_file" in candidate["required"]
    prop = candidate["properties"]["target_file"]
    assert prop["type"] == "string" and prop["minLength"] == 1 and "default" not in prop


@pytest.mark.parametrize("warehouse", [False, True])
def test_shared_input_and_own_results(tmp_path, warehouse):
    ctrl = controller(tmp_path, warehouse=warehouse)
    h = opened(ctrl)
    req = observe(h)
    if warehouse:
        req["public_args"]["max_iterations"] = 2
    result = h.execute(req)
    assert result["data"] == "valid"
    checker = next(
        ref for ref in result["output_refs"] if ref.endswith("/checker.result")
    )
    refs = [result["request_ref"], result["ref"], checker]
    public = req["input_ref"]
    for bad in (public, checker, "continuity/files/set-000001/000001.bin", "unknown"):
        with pytest.raises(ObservationError, match="REF_NOT_VISIBLE"):
            h.freeze_handoff(hypothesis(), [*refs, bad])
        assert h.handoff is None and not list(
            ctrl.service.materials.root.glob("handoff-*")
        )
    c = opened(ctrl, "code", handoff=h.freeze_handoff(hypothesis(), refs))
    assert public in c.visible
    assert [e["origin_ref"] for e in c.handoff_entries] == refs
    for entry in c.handoff_entries:
        got = c.execute(
            {
                "action": "read_research",
                "ref": entry["ref"],
                "offset": 0,
                "length": 65536,
            }
        )
        original = ctrl.service.materials.root / entry["origin_ref"]
        assert (
            got["complete"] and base64.b64decode(got["data"]) == original.read_bytes()
        )


def test_selection_feedback_and_actual_schema(tmp_path):
    h = opened(controller(tmp_path))
    export = {
        "action": "finalize_hypothesis",
        "hypothesis": ht._hypothesis(),
        "research_basis": ht._basis("source-0001"),
    }
    session, client = ht._run(
        [
            {"action": "read_source", "ref": "source-0001"},
            dict(export, handoff_refs=[h.entries[0]["ref"]]),
            export,
        ]
    )
    session._observation = h
    assert isinstance(
        session.run(ht._snapshot(include_history=False)), ht.HypothesisResearchFinalized
    )
    tool = ht._tool_action(client.calls[1], "finalize_hypothesis")
    prop = tool["properties"]["handoff_refs"]
    assert prop["uniqueItems"] and "C already sees shared inputs" in prop["description"]
    assert "handoff_refs" not in tool["required"]
    assert "REF_NOT_VISIBLE" in client.calls[-1]["system_text"]


@pytest.mark.parametrize("warehouse", [False, True])
@pytest.mark.parametrize(
    "materials,write", [(False, True), (True, False), (True, True)]
)
def test_audit_reason_stays_private_across_attempts(
    tmp_path, warehouse, materials, write
):
    from scion.core.code_research_limits import CodeResearchLimits
    from scion.proposal.code_research_session import CodeResearchAbandon
    from scion.tests.test_code_choice import context, ctests, session
    from scion.tests.test_research_continuity import make_controller, read

    ctrl = make_controller(
        tmp_path, warehouse=warehouse, materials=materials, early_code_abandon=True
    )
    c = opened(ctrl, "code")
    c.research_context = lambda: context(limit=1, intent="investigation")
    public = "The implementation is missing a required caller argument."
    private = "Separate audit-only reason."
    note = {"action": "write_research", "kind": "note", "content": public}
    stop = {"action": "abandon", "reason": private}
    runner, script = session(
        c, [note, stop] if write else [stop], limits=CodeResearchLimits(max_turns=3)
    )
    assert runner.run(ctests._snapshot()) == CodeResearchAbandon(reason=private)
    assert runner.provider_calls_used == 1 + int(write)
    for snap in script.snapshots:
        assert "reason is for audit only" in snap.user_prompt
        assert ("separate public note" in snap.user_prompt) == materials
    c.close()
    h = opened(ctrl)
    assert private not in str(
        h.augment(ht._snapshot(), actions=False).structured_context
    )
    notes = [item for item in h.entries if item["kind"] == "note"]
    assert len(notes) == int(materials and write)
    if notes:
        assert read(h, notes[0]["ref"]) == public.encode()
    h.close()
    later = opened(ctrl, "code")
    assert all(item["kind"] != "note" for item in later.entries)
