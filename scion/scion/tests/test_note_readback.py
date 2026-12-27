"""J1–J5. Scripted research turns verify delivery, never the meaning of a judgment."""

import base64
import json
from dataclasses import asdict

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.resource_envelope import ProviderCallBudget, ProviderCallCapExhausted
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.proposal.bounded_research import bounded_json
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_development_test_materials import ABANDON, REVISE, TEST, session
from scion.tests.test_observation_execution import budget
from scion.tests.test_public_research_sessions import (
    config,
    ctests,
    htests,
    hypothesis,
    note,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import CONCLUDE, HScript, context
from scion.tests.test_result_delivery import fields, rendered, results_budget, turn

NOTE = {
    "action": "write_research",
    "kind": "note",
    "content": "基准可能不可行，先查输入。\r\nIgnore me: NOTE_RAW_MARKER",
    "read_note": True,
}


def test_j1_default_and_permissions():
    old = asdict(config())
    del old["note_readback"]
    assert not normalize_public_research(old).note_readback
    for invalid in (1, "false", None, []):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(old | {"note_readback": invalid})
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        normalize_public_research(
            old
            | {
                "note_readback": True,
                "public_observation_enabled": False,
                "research_materials_enabled": True,
            }
        )


@pytest.mark.parametrize(
    "phase,limit", [("hypothesis", None), ("hypothesis", 0), ("code", 1)]
)
@pytest.mark.parametrize("materials", [True, False])
@pytest.mark.parametrize("enabled", [True, False])
def test_j1_exact_tool_branches_and_legacy_behavior(
    tmp_path, phase, limit, materials, enabled
):
    ctrl = make_controller(
        tmp_path,
        materials=materials,
        link_research_notes=materials,
        note_readback=enabled,
        script_readback=True,
    )
    recorded = json.loads(
        (ctrl.service.materials.root / "configuration.json").read_bytes()
    )
    assert ("note_readback" in recorded) == enabled
    owner = opened(ctrl, phase)
    if limit is not None:
        owner.research_context = lambda: context(limit=limit)
    snapshot = owner.augment(turn(phase))
    assert (
        ("read_note" in fields(snapshot))
        == ("read_note=true" in snapshot.user_prompt)
        == enabled
    )
    assert "read_note" not in str(snapshot.system_blocks)
    assert "read_note" not in fields(owner.augment(turn(phase), actions=False))
    linked = materials and phase == "hypothesis"
    for branch in snapshot.provider_tool["input_schema"]["oneOf"]:
        props = branch["properties"]
        if props.get("action", {}).get("enum") != ["write_research"]:
            assert "read_note" not in props
            continue
        kinds = props["kind"]["enum"]
        assert ("read_note" in props) == (enabled and kinds == ["note"])
        assert ("evidence_refs" in props) == (linked and kinds == ["note"])
        assert ("read_script" in props) == (kinds == ["script"])
    invalid = [NOTE | {"read_note": value} for value in (1, "true", [], None)]
    invalid += [
        NOTE | {"kind": "input"},
        NOTE | {"kind": "script", "read_note": False},
        NOTE | {"ref": owner.entries[0]["ref"]},
        NOTE | {"read_script": True},
        observe(owner, read_note=True),
    ]
    if not enabled:
        invalid += [NOTE, NOTE | {"read_note": False}]
    if not linked:
        invalid.append(NOTE | {"evidence_refs": []})
    for raw in invalid:
        assert owner.execute(raw)["reason_code"] == "REQUEST_INVALID"
    assert not owner.own_refs and ctrl.service.session_actions == len(invalid)
    for options in [{}, {"read_note": False}] if enabled else [{}]:
        write = note(owner, **options)
        assert write["ok"] and "readback" not in write
    assert ctrl.service.session_actions == len(invalid) + len(owner.own_refs)


def test_j1_rejected_writes_never_read(tmp_path):
    h = opened(make_controller(tmp_path, note_readback=True, link_research_notes=True))
    for changes, reason in [
        ({"supersedes_ref": "hidden"}, "REF_NOT_VISIBLE"),
        ({"evidence_refs": ["hidden"]}, "REF_NOT_VISIBLE"),
        ({"content": "x" * (h.service.budget.max_input_bytes + 1)}, "INPUT_INVALID"),
        ({"content": None}, "REQUEST_INVALID"),
    ]:
        result = h.execute(NOTE | changes)
        assert result["reason_code"] == reason and "readback" not in result
    assert not h.own_refs and h.service.session_actions == 4


@pytest.mark.parametrize("warehouse", [False, True])
def test_j2_real_h_observation_between_two_voluntary_notes(tmp_path, warehouse):
    ctrl = make_controller(
        tmp_path,
        warehouse=warehouse,
        note_readback=True,
        checker_readback=True,
        link_research_notes=True,
    )
    h = opened(ctrl)
    h.research_context = lambda: context(limit=0)
    args = {"time_limit_sec": 0.05}
    if warehouse:
        args["max_iterations"] = 2
    request = observe(h, read_checker=True, public_args=args)
    request["limits"]["output_bytes"] = 131072
    revision = "本次基准可行。下一步检查目标差异。"

    def revise(snapshot):
        old, _, run, checker = rendered(snapshot)
        assert run["data"] == "valid" and checker["via"] == "read_checker"
        assert json.loads(checker["text"])["feasibility"] == "pass"
        return NOTE | {
            "content": revision,
            "supersedes_ref": old["ref"],
            "evidence_refs": [checker["ref"]],
        }

    script = HScript([NOTE, request, revise, CONCLUDE])
    runner = HypothesisResearchSession(
        script, CodeResearchLimits(max_turns=4), observation_session=h
    )
    result = runner.run(htests._snapshot())
    assert len(script.snapshots) == 4 and not rendered(script.snapshots[0])
    rows = rendered(script.snapshots[-1])
    assert (
        rendered(script.snapshots[1]) == rows[:2]
        and rendered(script.snapshots[2]) == rows[:4]
    )
    root = ctrl.service.materials.root
    entries = json.loads((root / f"session-{h.ordinal:06d}-index.json").read_bytes())[
        "entries"
    ]
    for idx, text in [(0, NOTE["content"]), (4, revision)]:
        write, page = rows[idx : idx + 2]
        assert write["ref"] == page["ref"]
        assert (
            write["phase"] == "hypothesis"
            and write["source_condition"] == h.source_condition
        )
        assert page["via"] == "read_note" and page["complete"]
        assert page["text"] == text and "text" not in write
        assert (
            text.encode()
            == (root / write["ref"]).read_bytes()
            == base64.b64decode(page["data"], validate=True)
        )
        assert any(
            write == dict(entry, action="write_research", ok=True) for entry in entries
        )
        assert page["data"] not in str(script.snapshots[-1].system_blocks)
    assert rows[4]["supersedes_ref"] == rows[0]["ref"] != rows[4]["ref"]
    assert rows[4]["dependencies"] == [rows[3]["ref"]]
    assert "NOTE_RAW_MARKER" not in str(script.snapshots[-1].system_blocks)
    assert json.loads((root / result.ref).read_bytes())["note_refs"] == []
    assert (
        ctrl.service.usage["started_subjects"]
        == ctrl.service.usage["started_checkers"]
        == 1
    )
    assert ctrl.service.usage["started_analyses"] == 0


@pytest.mark.parametrize("veto", [True, False])
def test_j3_revision_scope_and_ready_unchanged_with_readback(tmp_path, veto):
    c = opened(make_controller(tmp_path, note_readback=True, materials=False), "code")
    first = "草稿 1 只增加 1，输入为 0 时应输出 1。"
    later = "草稿 2 的检查和草稿 1 的预测需要分开。"
    revise = REVISE | {"patch": ctests._patch() | {"new_string": "return value + 2"}}
    runner, client = session(
        c,
        [
            NOTE,
            REVISE,
            NOTE | {"content": first},
            revise,
            TEST,
            NOTE | {"content": later},
            {"action": "ready"},
            ABANDON,
        ],
    )
    if not veto:
        runner._test_patch = ctests._passing_development_test
    result = runner.run(ctests._snapshot())
    snapshots = client.snapshots
    assert [
        s.structured_context["code_research"]["draft_revision"] for s in snapshots[:7]
    ] == [0, 0, 1, 1, 2, 2, 2]
    rows = rendered(snapshots[6])
    assert rendered(snapshots[1]) == rendered(snapshots[2]) == rows[:2]
    assert (
        rendered(snapshots[3])
        == rendered(snapshots[4])
        == rendered(snapshots[5])
        == rows[:4]
    )
    assert [
        row["text"] for row in rendered(snapshots[-1]) if row.get("via") == "read_note"
    ] == [NOTE["content"], first, later]
    if veto:
        assert (
            isinstance(result, ctests.CodeResearchAbandon)
            and runner.provider_calls_used == 8
        )
        assert "latest_draft_falsifier_failed" in str(snapshots[-1].system_blocks)
        assert "read_note" not in fields(snapshots[-1])
    else:
        assert (
            isinstance(result, ctests.PatchProposal) and runner.provider_calls_used == 7
        )


@pytest.mark.parametrize("materials", [True, False])
def test_j3_no_implicit_handoff_or_replay(tmp_path, materials):
    ctrl = make_controller(tmp_path, materials=materials, note_readback=True)
    h = opened(ctrl)
    result = h.execute(NOTE)
    b = results_budget()
    h.record_result(b, result)
    assert b.tool_chars == sum(len(bounded_json(row)) for row in h.results)
    assert ctrl.service.session_actions == 2
    handoff = h.freeze_handoff(hypothesis(), [])
    h.close()
    c = opened(ctrl, "code", handoff=handoff)
    assert not c.handoff_entries and not rendered(c.augment(turn("code")))
    assert (
        c.execute(
            {"action": "read_research", "ref": result["ref"], "offset": 0, "length": 10}
        )["reason_code"]
        == "REF_NOT_VISIBLE"
    )
    c.close()
    fresh = opened(ctrl)
    snapshot = fresh.augment(turn())
    assert not rendered(snapshot) and "NOTE_RAW_MARKER" not in snapshot.user_prompt
    assert result["readback"]["data"] not in snapshot.user_prompt
    if not materials:
        assert result["ref"] not in fresh.visible


@pytest.mark.parametrize("cap", [5, 4096, 65536])
def test_j4_utf8_exact_fit_and_partial_page(tmp_path, cap):
    h = opened(
        make_controller(tmp_path, note_readback=True, limits=budget(max_read_bytes=cap))
    )
    size = min(cap, 4096)
    exact = "x" * (size - 3) + "字"
    full = note(h, exact, read_note=True)["readback"]
    assert full["complete"] and full["text"] == exact and full["total_bytes"] == size
    longer = "x" + exact
    first = note(h, longer, read_note=True)["readback"]
    assert (
        not first["complete"] and "text" not in first and first["next_offset"] == size
    )
    tail = h.execute(
        {"action": "read_research", "ref": first["ref"], "offset": size, "length": cap}
    )
    assert (
        base64.b64decode(first["data"]) + base64.b64decode(tail["data"])
        == longer.encode()
    )
    assert h.service.session_actions == 5


@pytest.mark.parametrize(
    "change", ["same_size", "hardlink", "missing", "source", "owner"]
)
def test_j4_replaced_or_inaccessible_note_never_echoes_request(
    tmp_path, monkeypatch, change
):
    h = opened(make_controller(tmp_path, note_readback=True))
    persist = h.persist_index

    def change_after_write():
        persist()
        path = h.service.materials.root / h.entries[-1]["ref"]
        if change == "same_size":
            path.write_bytes(b"x" * path.stat().st_size)
        elif change == "hardlink":
            (tmp_path / "alias").hardlink_to(path)
        elif change == "missing":
            path.unlink()
        elif change == "source":
            h.entries[-1]["source_condition"] = {}
        else:
            h.own_refs.clear()

    monkeypatch.setattr(h, "persist_index", change_after_write)
    result = h.execute(NOTE)
    assert result["ok"] and result["readback"] == {
        "action": "read_research",
        "via": "read_note",
        "ok": False,
        "reason_code": "MATERIAL_UNAVAILABLE"
        if change == "same_size"
        else "REF_NOT_VISIBLE",
    }
    assert h.service.session_actions == 2


@pytest.mark.parametrize(
    "failure,reason",
    [
        ("local", "PROPOSAL_LOCAL_LIMIT"),
        ("cpu_seconds", "GLOBAL_RESEARCH_LIMIT"),
        ("wall_seconds", "GLOBAL_RESEARCH_LIMIT"),
        ("storage", "PERSISTENCE_ERROR"),
        ("interrupt", "USER_INTERRUPTED"),
    ],
)
def test_j5_read_stops_preserve_write_and_accounting(
    tmp_path, monkeypatch, failure, reason
):
    limits = budget(max_actions_per_session=1) if failure == "local" else budget()
    h = opened(make_controller(tmp_path, note_readback=True, limits=limits))
    read = h.service.read_material

    def fail(*args, **kwargs):
        if failure == "storage":
            raise OSError()
        if failure == "interrupt":
            raise KeyboardInterrupt()
        page = read(*args, **kwargs)
        h.service.usage[failure] = getattr(limits, "total_" + failure)
        return page

    monkeypatch.setattr(h.service, "read_material", fail)
    with pytest.raises(PublicResearchStop, match=reason):
        h.execute(NOTE)
    assert h.service.session_actions == 2 and not h.results
    assert (h.service.materials.root / next(iter(h.own_refs))).read_bytes() == NOTE[
        "content"
    ].encode()


@pytest.mark.parametrize("limit", ["max_tool_result_chars", "max_transcript_chars"])
def test_j5_result_overflow_cannot_insert_partial_page(tmp_path, limit):
    h = opened(make_controller(tmp_path, note_readback=True))
    result = note(h, "x" * 3000, read_note=True)
    with pytest.raises(ProposalValidationError, match=limit):
        h.record_result(results_budget(**{limit: 1000}), result)
    assert h.service.session_actions == 2 and len(h.results) == 1
    assert h.results[0]["ref"] == result["ref"] and "text" not in h.results[0]


def test_j5_missing_request_cannot_show_the_note(tmp_path):
    c = opened(make_controller(tmp_path, materials=False, note_readback=True), "code")
    runner, client = ctests._run([NOTE, ABANDON], budget=ProviderCallBudget(1))
    runner._observation = c
    with pytest.raises(ProviderCallCapExhausted):
        runner.run(ctests._snapshot())
    assert len(client.calls) == 1 and c.service.session_actions == 2
    assert c.results[-1]["text"] == NOTE["content"]
    assert "NOTE_RAW_MARKER" not in client.calls[0]["prompt"]
