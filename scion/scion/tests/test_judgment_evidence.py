"""J6. Replay scripted H/C requests and reject unearned note receipts."""

import json
import shutil

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_development_test_materials import ABANDON, session
from scion.tests.test_note_readback import NOTE
from scion.tests.test_observation_execution import budget
from scion.tests.test_p6_research_loop import save
from scion.tests.test_public_research_sessions import ctests, htests, opened
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import CONCLUDE, HScript, context
from tools.p6_judgment_evidence import _deliver, timeline


def trace(root, phase="hypothesis", cap=65536):
    linked = phase == "hypothesis"
    ctrl = make_controller(
        root,
        materials=linked,
        note_readback=True,
        link_research_notes=linked,
        limits=budget(max_read_bytes=cap),
    )
    owner = opened(ctrl, phase)
    owner.research_context = lambda: context(limit=1)
    if linked:
        req = NOTE | {"evidence_refs": [owner.entries[0]["ref"]]}
        steps = [req, CONCLUDE]
        client = HScript(steps)
        runner = HypothesisResearchSession(
            client, CodeResearchLimits(max_turns=2), observation_session=owner
        )
        runner.run(htests._snapshot())
    else:
        steps = [NOTE, ABANDON]
        runner, client = session(owner, steps)
        runner.run(ctests._snapshot())
    ctrl.service.materials.root.rename(root / "public_research")
    for i, (snapshot, action) in enumerate(
        zip(client.snapshots, steps, strict=True), 1
    ):
        suffix = "finalize" if not linked and i == 2 else "turn"
        save(
            root,
            f"llm_traces/{i}.json",
            {
                "request_kind": f"{phase}_research_{suffix}",
                "structured_context": snapshot.structured_context,
                "user_prompt": snapshot.user_prompt,
                "tool_schema": snapshot.provider_tool["input_schema"],
                "response": action,
                "ok": True,
            },
        )
    return root


@pytest.fixture(scope="module")
def h(tmp_path_factory):
    return trace(tmp_path_factory.mktemp("notes"))


def replay(root):
    log = timeline(root)
    prev, turn = log.at(1), log.at(2)
    ref = turn.public_delta[0]["ref"]
    assert log.delivered == {(turn.session, ref): 2}
    assert turn.public_delta[1]["text"] == NOTE["content"]
    log.delivered.clear()
    return log, prev, turn, ref


@pytest.mark.parametrize(
    "part,changes",
    [
        ("response", {"action": "read_research"}),
        ("response", {"kind": "script"}),
        ("response", {"read_note": False}),
        ("response", {"content": "replacement"}),
        ("response", {"ref": "other"}),
        ("response", {"supersedes_ref": "hidden"}),
        ("response", {"evidence_refs": ["hidden"]}),
        ("response", {"evidence_refs": []}),
        ("write", {"ok": False}),
        ("index_and_write", {"origin_scope": "other"}),
        ("index_and_write", {"availability": "unavailable"}),
        ("index_and_write", {"phase": "code"}),
        ("limits", {"max_read_bytes": 1}),
        ("page", {"text": "replacement"}),
        ("page", {"data": "AAAA"}),
        ("page", {"ref": "other"}),
        ("page", {"offset": 1}),
        ("page", {"total_bytes": 1}),
        ("page", {"encoding": "utf-8"}),
    ],
)
def test_j6_reject_tampered_note(h, part, changes):
    log, prev, turn, ref = replay(h)
    first, page = turn.public_delta
    parts = {
        "response": [prev.response],
        "write": [first],
        "index_and_write": [first, turn.index[ref]],
        "page": [page],
        "limits": [prev.limits],
    }
    for item in parts[part]:
        item.update(changes)
    with pytest.raises(ValueError):
        _deliver(log, {}, turn, prev)
    assert not log.delivered


@pytest.mark.parametrize(
    "fault", ["parent_failed", "unoffered", "session", "phase", "old", "missing_text"]
)
def test_j6_require_same_session_and_complete_original(h, fault):
    log, prev, turn, ref = replay(h)
    if fault == "parent_failed":
        prev.ok = False
    elif fault == "unoffered":
        prev.options.remove("read_note")
    elif fault == "session":
        turn.session += 1
    elif fault == "phase":
        turn.phase = "code"
    elif fault == "old":
        prev.index[ref] = turn.index[ref]
    else:
        del turn.public_delta[1]["text"]
    with pytest.raises(ValueError):
        _deliver(log, {}, turn, prev)
    assert not log.delivered


def test_j6_c_cannot_invent_annotated_links(tmp_path):
    log, prev, turn, ref = replay(trace(tmp_path, "code"))
    links = [next(iter(prev.index))]
    prev.response["evidence_refs"] = links
    turn.index[ref]["dependencies"] = turn.public_delta[0]["dependencies"] = links
    with pytest.raises(ValueError):
        _deliver(log, {}, turn, prev)
    assert not log.delivered


@pytest.mark.parametrize(
    "fault",
    [
        "note_readback",
        "public_observation_enabled",
        "link_research_notes",
        "file",
        "prompt",
    ],
)
def test_j6_read_original_files(h, tmp_path, fault):
    log, _, _, ref = replay(h)
    root = shutil.copytree(log.root, tmp_path / "copy")
    if fault == "file":
        (root / "public_research" / ref).write_bytes(
            b"x" * len(NOTE["content"].encode())
        )
    elif fault == "prompt":
        path = root / "llm_traces/2.json"
        data = json.loads(path.read_bytes())
        data["user_prompt"] = data["user_prompt"].replace(
            "NOTE_RAW_MARKER", "replacement"
        )
        path.write_text(json.dumps(data))
    else:
        path = root / "public_research/configuration.json"
        data = json.loads(path.read_bytes())
        data[fault] = False
        path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        timeline(root)


@pytest.mark.parametrize("fault", ["request_failed", "read_failed", "missing"])
def test_j6_no_delivery_without_a_successful_request(h, fault):
    log, prev, turn, _ = replay(h)
    if fault == "request_failed":
        turn.ok = False
    elif fault == "read_failed":
        turn.public_delta[1] = {
            "action": "read_research",
            "ok": False,
            "via": "read_note",
            "reason_code": "REF_NOT_VISIBLE",
        }
    else:
        turn.public_delta.pop()
    _deliver(log, {}, turn, prev)
    assert not log.delivered


def test_j6_partial_page_does_not_prove_full_delivery(tmp_path):
    log = timeline(trace(tmp_path, cap=5))
    prev, turn = log.at(1), log.at(2)
    assert not log.delivered and not turn.public_delta[1]["complete"]
    turn.public_delta[1]["text"] = NOTE["content"]
    with pytest.raises(ValueError, match="partial text"):
        _deliver(log, {}, turn, prev)
    assert not log.delivered


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "content_limit",
        "extra_fields",
        "wrong_schema",
        "exhausted",
        "free_read",
    ],
)
def test_readback_requires_real_permissions_and_budget(tmp_path, fault):
    log, prev, turn, ref = replay(trace(tmp_path, "code"))
    if fault == "wrong_schema":
        path = tmp_path / "llm_traces/1.json"
        data = json.loads(path.read_bytes())
        rules = data["tool_schema"]["oneOf"]
        for rule in rules:
            rule["properties"].pop("read_note", None)
        rules[0]["properties"]["read_note"] = {"type": "boolean"}
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="outside note schema"):
            timeline(tmp_path)
        return
    if fault == "source":
        turn.index[ref]["source_condition"] = turn.public_delta[0][
            "source_condition"
        ] = {"role": "forged"}
    elif fault == "content_limit":
        config = log.public / "configuration.json"
        options = json.loads(config.read_bytes())
        options["budget"]["max_input_bytes"] = prev.limits["max_input_bytes"] = 1
        config.write_text(json.dumps(options))
    elif fault == "extra_fields":
        turn.public_delta[1]["other"] = "unexpected"
    elif fault == "exhausted":
        prev.remaining_actions = turn.remaining_actions = 0
    else:
        turn.remaining_actions = prev.remaining_actions - 1
    with pytest.raises(ValueError):
        _deliver(log, {}, turn, prev)
    assert not log.delivered
