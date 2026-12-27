"""F02–F04. No provider. Only public requests drive the scripted successor."""

import base64
import json
from functools import partial

import pytest
from p6_falsification_live import pair
from p6_note_reception import evidence
from p6_publication_offline.recheck import SCRIPTED
from scion.observation.code_judgment import GUIDE
from scion.observation.material_prompt import HEADER
from scion.tests import test_research_investigation as fixture
from scion.tests.test_code_judgment import EARLY, FINAL, code, run
from scion.tests.test_public_research_outer import _basis
from scion.tests.test_research_continuity import make_controller
from tools.p6_loop_evidence import binary, read, timeline
from tools.p6_research_loop import _origin

PRIVATE = "PRIVATE-AUDIT-18423"
NOTE = "No draft has been measured on this source."
WHY = "The comparison needs a baseline under the same limits."


def _check_choice(tool, field):
    (offer,) = [
        o for o in tool["input_schema"]["oneOf"] if "public_judgment" in o["properties"]
    ]
    props = offer["properties"]
    assert props[field]["enum"] == ["abandon"]
    assert set(props) == {field, "reason", "public_judgment"}
    assert set(offer["required"]) == {field, "reason"}
    assert offer["additionalProperties"] is False
    note = props["public_judgment"]
    assert note["additionalProperties"] is False
    assert note["required"] == ["why"]
    assert set(note["properties"]) == {"why", "claim", "scope", "evidence_refs"}
    assert "Only why is needed" in note["description"]


def test_final_choice_with_materials_only(tmp_path):
    ctrl = make_controller(tmp_path, observation=False, public_abandon_note=True)
    c = code(ctrl)
    refused, final = run(
        c, [EARLY, dict(FINAL, public_judgment={"why": WHY})], final=True
    )
    assert GUIDE not in refused.user_prompt and "public_judgment" not in str(
        refused.provider_tool
    )
    assert (
        "unsupported_action" in str(final.system_blocks) and GUIDE in final.user_prompt
    )
    _check_choice(final.provider_tool, "outcome")
    assert c.service.session_actions == 1
    c.close()


def test_formal_code_keeps_ordinary_writing_only(tmp_path):
    c = code(make_controller(tmp_path))
    c.research_context = lambda: fixture.context(intent="formal_target")
    ordinary = {"action": "write_research", "kind": "note", "content": NOTE}
    turns = run(c, [ordinary, FINAL], final=True)
    for call in turns:
        assert GUIDE not in call.user_prompt
        assert "public_judgment" not in str(call.provider_tool)
    assert c.service.session_actions == 1
    (note,) = [r for r in c.entries if r["kind"] == "note"]
    assert binary(c.service.materials.root, note["ref"]) == NOTE.encode()
    c.close()


def _successor(h):
    rows = [
        r
        for r in h["research_material_index"]
        if r["phase"] == "code" and r["kind"] == "note"
    ]
    if not rows:
        yield dict(fixture.CONCLUDE)
        return
    received = []
    for row in rows:
        ref = row["ref"]
        h = yield {"action": "read_research", "ref": ref, "offset": 0, "length": 4096}
        page = h["public_observation"]["tool_results"][-1]
        assert page["ref"] == ref and page["ok"] and page["complete"]
        text = base64.b64decode(page["data"], validate=True).decode()
        received.append(json.loads(text)["why"] if text.startswith("{") else text)
    h = yield {
        "action": "write_research",
        "kind": "note",
        "content": " ".join(received)
        + " There is no basis for a gain on this order yet.",
        "evidence_refs": [r["ref"] for r in rows],
    }
    yield dict(
        fixture.CONCLUDE, note_refs=[h["public_observation"]["tool_results"][-1]["ref"]]
    )


def _steps(hypothesis, mode):
    yield {"action": "read_source", "ref": "source-0001"}
    c = yield {
        "action": "finalize_hypothesis",
        "hypothesis": hypothesis,
        "research_basis": _basis("source-0001"),
    }
    decision = {"action": "abandon", "reason": PRIVATE}
    if mode in ("ordinary", "delta", "duplicate"):
        c = yield {"action": "write_research", "kind": "note", "content": NOTE}
    if mode == "short":
        decision["public_judgment"] = {"why": WHY}
    if mode in ("delta", "duplicate"):
        previous = c["public_observation"]["tool_results"][-1]
        assert previous["ok"]
        decision["public_judgment"] = {
            "why": WHY if mode == "delta" else NOTE,
            "evidence_refs": [previous["ref"]],
        }
    h = yield decision
    yield from _successor(h)


class Script:
    model = "scripted-offline"

    def __init__(self, hypothesis, mode):
        self.calls = 0
        self.steps = _steps(hypothesis, mode)

    def call_with_tool(self, prompt, tool, model, *, request_kind, system_blocks):
        self.calls += 1
        assert self.calls <= 9 and PRIVATE not in str((prompt, tool, system_blocks))
        if request_kind == "code_research_turn":
            assert GUIDE in prompt
            _check_choice(tool, "action")
        else:
            assert GUIDE not in prompt and "public_judgment" not in str(tool)
        if self.calls == 1:
            return next(self.steps)
        return self.steps.send(json.loads(prompt.rsplit(HEADER, 1)[1]))


def _campaign(tmp_path, monkeypatch, warehouse, mode, writes):
    module = fixture.wh if warehouse else fixture.cv
    script = Script(module._hypothesis_response(), mode)
    monkeypatch.setattr(module, "_CountingMockLLM", lambda: script)
    monkeypatch.setattr(
        fixture,
        "config",
        partial(
            fixture.config,
            research_materials_enabled=True,
            public_abandon_note=True,
            early_code_abandon=True,
            link_research_notes=True,
        ),
    )
    manager = fixture.make_campaign(
        tmp_path, monkeypatch, warehouse=warehouse, limit=1, cap=12
    )
    monkeypatch.setattr(
        manager._experiment_protocol,
        "run_experiment",
        lambda **kw: pytest.fail("formal use"),
    )
    service = manager._public_research.service
    begin = service.begin_session
    counts = []

    def start():
        counts.append(service.session_actions)
        begin()

    monkeypatch.setattr(service, "begin_session", start)
    result = manager.run()
    assert result.completed and result.stop_reason == "research_concluded", (
        result.to_projection()
    )
    assert (
        result.evaluated_rounds == manager._n_experiments == 0
        and manager._champion.version == 1
    )
    assert (
        manager._step_history[0].execution_outcome.reason_code
        == "CODE_RESEARCH_ABANDONED"
    )
    assert script.calls == manager._provider_call_budget.used
    assert len(counts) == 3 and counts[-1] == writes
    return tmp_path / "campaign"


@pytest.mark.parametrize("warehouse", [False, True], ids=["cvrp", "warehouse"])
@pytest.mark.parametrize(
    "mode,ordinary,published,reason",
    [
        ("private", False, False, "no_public_judgment"),
        ("ordinary", True, False, "no_public_judgment"),
        ("short", False, True, "eligible"),
        ("delta", True, True, "eligible"),
        ("duplicate", True, True, "already_public"),
    ],
)
def test_closed_choices(
    tmp_path, monkeypatch, warehouse, mode, ordinary, published, reason
):
    writes = ordinary + published
    campaign = _campaign(tmp_path, monkeypatch, warehouse, mode, writes)
    detail = pair.select(campaign)
    assert detail["reason"] == reason and detail["offered"] == detail["abandoned"] == 1
    assert detail["published"] == detail["closed"] == int(published)
    (author,) = detail["authors"]
    assert author["ordinary_notes"] == int(ordinary)
    log = timeline(campaign)
    last = log.at(author["last_turn"])
    assert last.response["reason"] == PRIVATE
    start = log.at(last.number + 1)
    refs = [
        r
        for r, row in start.index.items()
        if row["phase"] == "code" and row["kind"] == "note"
    ]
    closed = read(log.public, "continuity/index.json")["entries"]
    *notes, conclusion = [row for row in closed if row["kind"] == "note"]
    assert len(notes) == writes + bool(writes)
    assert conclusion["phase"] == "hypothesis"
    assert conclusion["dependencies"] == [r["ref"] for r in notes[writes:]]
    assert all(
        PRIVATE.encode() not in binary(log.public, "continuity/" + row["ref"])
        for row in [*notes, conclusion]
    )
    assert len(refs) == writes
    for i, ref in enumerate(refs, 1):
        assert _origin(log, start, ref, {}) == "previous_session"
        assert log.receipt(start, ref) == start.number + i
    if ordinary:
        assert binary(log.public, refs[0]) == NOTE.encode()
    if published:
        assert author["revision"] == 0 and not author["audit_repeated"]
        assert start.index[refs[-1]]["dependencies"] == refs[:-1]
        assert log.receipt(last, author["origin_ref"]) is None
        if ordinary:
            assert log.receipt(last, start.index[refs[0]]["origin_ref"]) is None
    if writes:
        explanation = log.at(start.number + writes)
        assert explanation.response["action"] == "write_research"
        assert explanation.response["evidence_refs"] == refs
        assert (NOTE in explanation.response["content"]) == ordinary
        assert (WHY in explanation.response["content"]) == (reason == "eligible")
        decision = log.after(explanation).response
        assert decision["action"] == "conclude_research"
        assert decision["note_refs"] == [notes[-1]["origin_ref"]]
        assert (
            notes[-1]["phase"] == "hypothesis"
            and notes[-1]["branch"] != notes[0]["branch"]
        )
        assert notes[-1]["dependencies"] == [row["ref"] for row in notes[:-1]]
        assert (
            binary(log.public, notes[-1]["origin_ref"])
            == explanation.response["content"].encode()
        )
    else:
        assert start.response["action"] == "conclude_research"
    if reason != "eligible":
        with pytest.raises(ValueError, match="ineligible author"):
            pair.prepare(campaign, tmp_path / "blocked", visible=True)
        return
    for visible in (True, False):
        dest = tmp_path / ("visible" if visible else "hidden")
        pair.prepare(campaign, dest, visible=visible)
        notes = [
            r
            for r in read(dest, "index.json")["entries"]
            if r["phase"] == "code" and r["kind"] == "note"
        ]
        assert len(notes) == ordinary + visible
        if ordinary:
            assert binary(dest, notes[0]["ref"]) == NOTE.encode()
        if visible:
            assert notes[-1]["ref"] == author["ref"]
            assert NOTE.encode() not in binary(dest, notes[-1]["ref"])


@pytest.mark.parametrize("problem", ["cvrp", "warehouse"])
def test_explanation_after_action_is_too_late(monkeypatch, problem):
    folder = SCRIPTED / problem / "visible"
    if not folder.exists() or not evidence.SOURCE.exists():
        pytest.skip("requires retained local scripted controls")
    material = evidence.original(problem)
    log = timeline(folder)
    end = log.at(len(log.turns))
    penultimate = log.at(end.number - 1)
    end.response, penultimate.response = penultimate.response, end.response
    monkeypatch.setattr(evidence, "timeline", lambda _: log)
    with pytest.raises(ValueError, match="no later conclusion"):
        evidence.inspect(folder, material, True)
