"""J01–J06. Scripted C choices, P4 provenance and outer investigation stops."""

import base64
import json
from dataclasses import replace

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.code_judgment import GUIDE
from scion.observation.config import PublicResearchStop
from scion.observation.source import ObservationError
from scion.proposal.code_research_session import (
    CODE_RESEARCH_FINALIZE_TOOL,
    CodeResearchAbandon,
)
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_development_test_materials import REVISE, TEST, failed, session
from scion.tests.test_public_research_sessions import (
    ctests,
    htests,
    hypothesis,
    note,
    opened,
)
from scion.tests.test_research_continuity import make_controller, read
from scion.tests.test_research_investigation import (
    CONCLUDE,
    HScript,
    context,
    cv,
    make_campaign,
)

AUDIT = "Private explanation ONLY 219."
SECRET = "Private host log ONLY 731."
JUDGMENT = {"why": "缺少检查入口。", "claim": "The caller checks the return value.", "scope": "This base."}
EARLY = {"action": "abandon", "reason": AUDIT}
FINAL = {"outcome": "abandon", "reason": AUDIT}
READY = {"action": "ready"}


def code(ctrl, **kwargs):
    c = opened(ctrl, "code", **kwargs)
    c.research_context = lambda: context(limit=1)
    return c


def run(c, turns, *, final=False, callback=failed):
    limit = CodeResearchLimits(max_turns=len(turns) - int(final))
    runner, script = session(c, turns, limits=limit, callback=callback)
    result = runner.run(ctests._snapshot())
    assert result == CodeResearchAbandon(reason=AUDIT)
    assert runner.provider_calls_used == len(script.snapshots) == len(turns)
    return script.snapshots


def judgment_row(h):
    (row,) = [e for e in h.entries if e["phase"] == "code" and e["kind"] == "note"]
    return row


@pytest.mark.parametrize("observation,early", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("publish", [False, True])
def test_j01_j02_only_offered_abandon_accepts_note(tmp_path, observation, early, publish):
    ctrl = make_controller(
        tmp_path, observation=observation, early_code_abandon=early, public_abandon_note=True
    )
    c = code(ctrl)
    decision = (EARLY if early else FINAL).copy()
    if publish:
        decision["public_judgment"] = JUDGMENT
    # No early permission. Attempting to attach public text cannot grant it.
    turns = [decision] if early else [dict(EARLY, public_judgment=JUDGMENT), decision]
    calls = run(c, turns, final=not early)
    if not early:
        assert "public_judgment" not in str(calls[0].provider_tool)
        assert GUIDE not in calls[0].user_prompt
        assert "unsupported_action" in str(calls[-1].system_blocks)
        assert AUDIT not in str(calls[-1])
    chosen = calls[-1]
    assert GUIDE in chosen.user_prompt and GUIDE not in str(chosen.system_blocks)
    for variant in chosen.provider_tool["input_schema"]["oneOf"]:
        props = variant["properties"]
        assert ("public_judgment" in props) == (props["action" if early else "outcome"].get("enum") == ["abandon"])
        assert "public_judgment" not in variant["required"]
    assert "public_judgment" not in str(CODE_RESEARCH_FINALIZE_TOOL)
    assert c.service.session_actions == int(publish)
    assert c.service.usage["started_subjects"] == 0
    c.close()
    h = opened(ctrl)
    h.research_context = lambda: context(limit=1)
    actions = []
    if publish:
        row = judgment_row(h)
        assert row["source_condition"] == c.source_condition
        assert row["dependencies"] == []
        actions.append({"action": "read_research", "ref": row["ref"], "offset": 0, "length": 4096})
    else:
        assert all(e["kind"] != "note" for e in h.entries)
    client = HScript([*actions, CONCLUDE])
    successor = HypothesisResearchSession(client, CodeResearchLimits(max_turns=2), observation_session=h)
    successor.run(htests._snapshot())
    assert all("public_judgment" not in str(call.provider_tool) for call in client.snapshots)
    assert AUDIT not in str(client.snapshots)
    if publish:
        call = client.snapshots[-1]
        page, = call.structured_context["public_observation"]["tool_results"]
        assert page["complete"] and page["data"] in call.user_prompt
        assert page["data"] not in str(call.system_blocks)
        assert json.loads(base64.b64decode(page["data"])) == {
            **JUDGMENT, "schema_version": 1, "operation": "code_abandon_judgment",
            "latest_draft_revision": 0, "evidence_refs": [],
        }


@pytest.mark.parametrize("warehouse", [False, True])
def test_j03_j04_j06_dependencies_and_veto_across_close_and_import(tmp_path, warehouse):
    ctrl = make_controller(
        tmp_path / "old", warehouse=warehouse, public_abandon_note=True, early_code_abandon=True
    )
    h = opened(ctrl)
    hidden, selected = [note(h, "same")["ref"] for _ in range(2)]
    handoff = h.freeze_handoff(hypothesis(), [selected])
    h.close()
    c = code(ctrl, handoff=handoff)
    copy = c.handoff_entries[0]["ref"]
    fixture = c.entries[0]["ref"]

    def choose(snapshot):
        ctx = snapshot.structured_context
        result = next(e for e in ctx["research_material_index"] if e["kind"] == "output")
        assert "latest_draft_falsifier_failed" in str(ctx["code_research"]["tool_results"])
        return dict(EARLY, public_judgment=dict(JUDGMENT, evidence_refs=[copy, result["ref"], fixture]))

    rejected = [
        dict(EARLY, public_judgment={"why": "Attempt", "evidence_refs": [copy, ref]})
        for ref in (hidden, selected, copy, "private-development-tests/result.json")
    ]
    run(c, [REVISE, TEST, READY, *rejected, REVISE, choose],
        callback=lambda *args: {**failed(*args), "stdout": SECRET})
    assert c.service.session_actions == 1 + len(rejected)
    saved = c.entries[-1]
    raw = (c.service.materials.root / saved["ref"]).read_bytes()
    assert json.loads(raw)["latest_draft_revision"] == 2
    assert json.loads(raw)["evidence_refs"] == saved["dependencies"]
    c.close()
    for path in ctrl.continuity.root.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert all(text.encode() not in data for text in (AUDIT, SECRET, "CODE_RESEARCH_ABANDONED"))
    source = ctrl
    for depth in range(3):
        if depth:
            source = make_controller(tmp_path / str(depth), warehouse=warehouse, observation=False,
                                     imports=[source.continuity.root])
        reader = opened(source)
        row = judgment_row(reader)
        assert row["session"] == c.ordinal and row["branch"] == c.branch
        assert row["origin_scope"].count("import-") == depth
        assert row["source_availability"] == ("projection_only" if depth else "retained")
        assert read(reader, row["ref"]) == raw and not row["missing_dependencies"]
        old_h, test, old_input = map(reader._entry, row["dependencies"])
        assert old_h["origin_ref"] == selected and read(reader, old_h["ref"]) == b"same"
        assert old_input["origin_ref"] == fixture
        assert test["source_condition"]["draft_revision"] == 1
        assert json.loads(read(reader, test["ref"]))["feedback"]["falsifier_outcome"] == "failed"
        with pytest.raises(ObservationError, match="REF_NOT_VISIBLE"):
            reader.freeze_handoff(hypothesis(), [row["ref"]])
        reader.close()
        other = code(source)
        assert other.execute({"action": "read_research", "ref": row["ref"], "offset": 0,
                              "length": 1})["reason_code"] == "REF_NOT_VISIBLE"
        assert other.execute({"action": "search_research", "query": JUDGMENT["why"],
                              "max_matches": 1})["matches"] == []
        if not depth:
            bad = dict(EARLY, public_judgment=dict(JUDGMENT, evidence_refs=[row["ref"]]))
            run(other, [bad, EARLY])
            assert not other.own_refs
        other.close()


@pytest.mark.parametrize("mismatch", [False, True])
def test_j04_missing_handoff_dependency_has_no_fallback(tmp_path, mismatch):
    ctrl = make_controller(tmp_path / "old", public_abandon_note=True, early_code_abandon=True)
    h = opened(ctrl)
    selected = note(h, "same")["ref"]
    note(h, "same")
    c = code(ctrl, handoff=h.freeze_handoff(hypothesis(), [selected]))
    ref = c.handoff_entries[0]["ref"]
    run(c, [dict(EARLY, public_judgment={"why": "Questionable.", "evidence_refs": [ref]})])
    if mismatch:
        (c.service.materials.root / ref).write_bytes(b"diff")
    c.close()
    if not mismatch:
        (ctrl.continuity.root / ctrl.continuity.local_refs[selected]).unlink()
    new = make_controller(tmp_path / "fresh", imports=[ctrl.continuity.root])
    reader = opened(new)
    row = judgment_row(reader)
    assert row["dependencies"] == row["missing_dependencies"]
    assert len(row["missing_dependencies"]) == 1
    assert json.loads(read(reader, row["ref"]))["evidence_refs"] == [ref]


@pytest.mark.parametrize("enabled", [False, True])
def test_j05_bad_shape_and_unavailable_option_never_publish(tmp_path, enabled):
    ctrl = make_controller(tmp_path, public_abandon_note=enabled, early_code_abandon=True)
    c = code(ctrl)
    c.service.budget = replace(c.service.budget, max_collection_items=2)
    bad = [None, {}, {"claim": AUDIT}, {"why": False}, {"why": " "}, {"why": "x" * 2001},
           {"why": "\ud800"}, dict(JUDGMENT, scope=None), dict(JUDGMENT, claim=" x"),
           dict(JUDGMENT, source_condition={}), dict(JUDGMENT, evidence_refs=[1]),
           dict(JUDGMENT, evidence_refs=["a", "b", "c"])] if enabled else [JUDGMENT]
    turns = [dict(EARLY, public_judgment=item) for item in bad]
    turns += [dict(EARLY, public_judgment=JUDGMENT, patch={}),
              dict(EARLY, public_judgment=JUDGMENT, reason=""),
              dict(READY, public_judgment=JUDGMENT)]
    calls = run(c, [*turns, EARLY])
    assert c.service.session_actions == (len(bad) if enabled else 0)
    assert AUDIT not in str(calls) and JUDGMENT["why"] not in str(calls)
    assert not c.own_refs
    for response in (dict(FINAL, public_judgment=bad[0]),
                     {"outcome": "finalize_patch", "public_judgment": JUDGMENT}):
        new = code(ctrl)
        runner, _ = session(new, [READY, response])
        with pytest.raises(ProposalValidationError):
            runner.run(ctests._snapshot())
        assert not new.own_refs


def test_j05_exact_byte_and_action_bounds(tmp_path):
    ctrl = make_controller(tmp_path, public_abandon_note=True, early_code_abandon=True)
    choice = dict(EARLY, public_judgment={"why": "字" * 2000, "evidence_refs": [ctrl.fixtures[0]["ref"]]})
    first = code(ctrl)
    run(first, [choice])
    size = first.entries[-1]["bytes"]
    for remaining in (-1, 0):
        c = code(ctrl)
        c.service.budget = replace(c.service.budget, max_input_bytes=size + remaining)
        run(c, [choice, EARLY] if remaining else [choice])
        assert bool(c.own_refs) == (remaining == 0)
    c = code(ctrl)
    c.service.budget = replace(c.service.budget, max_actions_per_session=1)
    note(c)
    with pytest.raises(PublicResearchStop, match="PROPOSAL_LOCAL_LIMIT"):
        run(c, [choice])
    assert len(c.own_refs) == 1


@pytest.mark.parametrize("fault,reason", [
    ("write", "PERSISTENCE_ERROR"), ("index", "PERSISTENCE_ERROR"), ("close", "PERSISTENCE_ERROR"),
    ("interrupt", "USER_INTERRUPTED"), ("internal", "INTERNAL_ERROR"),
    ("shared", "GLOBAL_RESEARCH_LIMIT"), ("cap", "PROVIDER_CALL_CAP_EXHAUSTED"),
])
def test_j05_abandon_cannot_mask_outer_stop(tmp_path, monkeypatch, fault, reason):
    campaign = make_campaign(tmp_path, monkeypatch, limit=1, cap=3 if fault == "cap" else 50)
    ctrl = campaign._public_research
    ctrl.early_code_abandon = ctrl.public_abandon_note = True
    budget = campaign._provider_call_budget

    def fail(*_):
        if fault == "interrupt":
            raise KeyboardInterrupt()
        if fault == "internal":
            raise RuntimeError(SECRET)
        raise OSError(SECRET)

    class Script:
        def call_hypothesis_research_turn(self, snapshot):
            budget.consume(request_kind="hypothesis_research_turn")
            if budget.used == 1:
                return {"action": "read_source", "ref": "source-0001"}
            assert budget.used == 2
            return {"action": "finalize_hypothesis", "hypothesis": cv._hypothesis_response(),
                    "research_basis": htests._basis("source-0001")}

        def call_code_research_turn(self, snapshot):
            budget.consume(request_kind="code_research_turn")
            assert "public_judgment" in str(snapshot.provider_tool)
            if fault in ("interrupt", "internal", "write"):
                monkeypatch.setattr(ctrl.service.materials, "append", fail)
            elif fault == "index":
                monkeypatch.setattr(ctrl.active, "persist_index", fail)
            elif fault == "close":
                monkeypatch.setattr(ctrl.continuity, "publish_session", fail)
            elif fault == "shared":
                ctrl.service.materials.max_storage_bytes = ctrl.service.materials.used_bytes()
            return dict(EARLY, public_judgment=JUDGMENT)

    campaign._proposal_pipeline.creative = Script()
    result = campaign.run()
    assert not result.completed and not result.conclusion_ref
    assert result.evaluated_rounds == 0 and budget.used == 3
    assert result.last_execution_outcome["reason_code"] == reason
    (step,) = campaign._step_history
    assert step.execution_outcome.reason_code == (
        "CODE_RESEARCH_ABANDONED" if fault in ("close", "cap") else reason
    )
    assert ctrl.active.closed
    if fault in ("index", "close", "cap"):
        (saved,) = ctrl.service.materials.root.glob("materials/*.note")
        assert json.loads(saved.read_bytes())["why"] == JUDGMENT["why"]
    published = [e for e in ctrl.continuity.rows if e["kind"] == "note"]
    assert len(published) == int(fault == "cap")


def test_j06_direct_ready_keeps_no_note_and_no_final_turn(tmp_path):
    c = code(make_controller(tmp_path, public_abandon_note=True, early_code_abandon=True))
    runner, _ = session(c, [REVISE, {"action": "test_patch"}, READY, FINAL],
                        callback=ctests._passing_development_test)
    assert isinstance(runner.run(ctests._snapshot()), ctests.PatchProposal)
    assert runner.provider_calls_used == 3 and all(e["kind"] != "note" for e in c.entries)
