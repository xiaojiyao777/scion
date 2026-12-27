"""CR1–CR4. Scripts test physical evidence only, never the quality of a judgment."""

import json
import shutil
from functools import partial

import pytest
from scion.tests import test_controlled_inquiry_outer as old
from scion.tests import test_research_investigation as fixture
from tools import p6_cross_role as cr
from tools.p6_judgment_evidence import _deliver, timeline
from tools.p6_loop_evidence import measure

PREDICTION = "Expect strictly lower cost on this input and seed."
EARLY_NOTE = "This public order may expose selection-order effects."
NOTE = (
    "This input does not support my lower-cost prediction. Drop the selection change."
)


def _steps(warehouse):
    # Reuse the real public controls and viable edits from U2, without its post-run publication.
    steps = old._steps(warehouse, 2 if warehouse else 1)
    next(steps)
    context = yield
    while True:
        command = steps.send(context)
        if command.get("source_role") == "current":
            original = command
        if command["action"] == "read_source":
            yield {"action": "write_research", "kind": "note", "content": EARLY_NOTE}
        if command.get("hypothesis") and command.get("slot") != 1:
            command["hypothesis"]["expected_effect"] = PREDICTION
        if command["action"] == "read_research":
            a, b, _ = context["research_handoff"]
            if warehouse:
                # The subsequent single checker read must not move the first receipt.
                yield {"action": "read_research", "handoff_observation": a}
            else:
                yield old._read(a)
                yield old._read(b)
        if warehouse and command.get("source_role") == "draft":
            command = dict(original, source_role="draft")
        if command["action"] == "revise":
            revision = command["patch"]
        if command.get("source_role") == "draft":
            recheck = command
        if command["action"] == "abandon":
            note = {"action": "write_research", "kind": "note", "content": NOTE}
            if warehouse:
                note["read_note"] = True
            yield note
            if not warehouse:
                yield recheck
                yield {
                    "action": "revise",
                    "patch": dict(
                        revision,
                        new_string="savings.sort(key=lambda item: (-item[0],item[2]))",
                        test_hint=NOTE,
                    ),
                }
            yield {"action": "abandon", "reason": old.PRIVATE}
            yield fixture.CONCLUDE.copy()
            return
        context = yield command


@pytest.fixture(scope="module", params=[False, True], ids=["cvrp", "warehouse"])
def campaign(tmp_path_factory, request):
    warehouse = request.param
    tmp = tmp_path_factory.mktemp("cross-role")
    script = old.Script(warehouse, 1)
    script.steps = _steps(warehouse)
    next(script.steps)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            fixture,
            "CodeResearchLimits",
            partial(
                fixture.CodeResearchLimits,
                max_hypothesis_candidates=2 if warehouse else 1,
            ),
        )
        patch.setattr(
            fixture.wh if warehouse else fixture.cv, "_CountingMockLLM", lambda: script
        )
        patch.setattr(
            fixture,
            "config",
            partial(
                fixture.config,
                research_materials_enabled=True,
                matched_observations=True,
                handoff_readback=warehouse,
                note_readback=warehouse,
                early_code_abandon=True,
                checker_readback=True,
                bounded_subject_diagnostics=True,
            ),
        )
        manager = fixture.make_campaign(
            tmp, patch, warehouse=warehouse, limit=1, cap=16
        )
        patch.setattr(
            manager._experiment_protocol,
            "run_experiment",
            lambda **kw: pytest.fail("formal use"),
        )
        result = manager.run()
        assert result.completed and result.stop_reason == "research_concluded", (
            result.to_projection()
        )
        assert result.evaluated_rounds == manager._n_experiments == 0
        assert (
            manager._step_history[0].execution_outcome.reason_code
            == "CODE_RESEARCH_ABANDONED"
        )
        assert script.calls == manager._provider_call_budget.used
        usage = manager._public_research.service.usage
        assert (
            usage["started_subjects"]
            == usage["started_checkers"]
            == (3 if warehouse else 4)
        )
    return tmp / "campaign", warehouse


@pytest.fixture
def case(campaign):
    path, warehouse = campaign
    log = timeline(path)
    draft = next(
        t.number for t in log.turns.values() if t.response.get("source_role") == "draft"
    )
    return (
        log,
        warehouse,
        {
            "h": 1,
            "draft": draft,
            "revision": 1,
            "prediction": {"field": "expected_effect", "quote": PREDICTION},
            "explanation": {"turn": draft + 1, "field": "content", "quote": NOTE},
            "action": draft + (2 if warehouse else 3),
        },
    )


def test_cr1(case):
    log, warehouse, w = case
    (row,) = cr.sessions(log)
    assert not row["gaps"] and row["expected_effect_present"]
    facts = cr.verify(log, w)
    first = facts["first_c"]
    expected = [first + 1] * 3 if warehouse else [first + 1, first + 2, first + 3]
    assert row["runs"][0]["read"] == expected
    assert facts["h_received"] == 2 and facts["baseline_received_by_c"] == max(expected)
    assert facts["h_export"] == first - 1 == (6 if warehouse else 4)
    assert facts["matched"] is (not warehouse)
    assert facts["draft_received"] == facts["explanation"] == w["draft"] + 1
    assert facts["action"] == facts["decision_boundary"] == w["action"]
    assert (
        facts["kind"] == ("abandon" if warehouse else "revise")
        and facts["semantic_review_required"]
    )
    if not warehouse:
        # The repeated measurement is real. Only the reviewers can reject it as uninformative.
        assert cr.verify(log, dict(w, action=w["action"] - 1))["kind"] == "observe"
        with pytest.raises(ValueError, match="timing"):
            cr.verify(log, dict(w, action=w["action"] + 1))
        edit = {"turn": w["action"], "field": "patch.test_hint", "quote": NOTE}
        with pytest.raises(ValueError, match="timing"):
            cr.verify(log, dict(w, explanation=edit))
        assert (
            cr.verify(log, dict(w, explanation=edit, action=w["action"] + 1))["kind"]
            == "abandon"
        )
    assert old.PRIVATE not in json.dumps([row, facts])


@pytest.mark.parametrize(
    "fault",
    [
        "selection",
        "system",
        "private",
        "unselected",
        "missing",
        "late",
        "copy",
        "failed",
        "h_unread",
    ],
)
def test_cr2(case, tmp_path, fault):
    log, warehouse, w = case
    first = next(t for t in log.turns.values() if t.phase == "code")
    export = log.at(first.number - 1)
    handoff = (first.session, first.handoff[1])
    if fault == "selection":
        if warehouse:
            export.response["slot"] = 1
        else:
            export.response["hypothesis"]["expected_effect"] = "different"
    elif fault == "system":
        shutil.copytree(log.root / "llm_traces", tmp_path / "llm_traces")
        log.root = tmp_path
        path = sorted((tmp_path / "llm_traces").glob("*.json"))[first.number - 1]
        obj = json.loads(path.read_text())
        obj["system_blocks"][1]["text"] = ""
        path.write_text(json.dumps(obj))
    elif fault == "private":
        w["prediction"]["field"] = "research_basis"
    elif fault == "unselected":
        del export.response["handoff_observations"]
    elif fault == "missing":
        log.delivered.pop(handoff)
        (row,) = cr.sessions(log)
        assert row["runs"][0]["read"][1] is None
        assert row["pairs"][0]["baseline_received_by_c"] is None
    elif fault == "late":
        log.delivered[handoff] = w["draft"] + 1
        (row,) = cr.sessions(log)
        assert (
            row["pairs"][0]["both_by_boundary"]
            and not row["pairs"][0]["read_before_run"]
        )
    elif fault == "copy":
        log.public = shutil.copytree(log.public, tmp_path / "research")
        file = log.public / first.handoff[1]
        file.write_bytes(b"!" * file.stat().st_size)
    elif fault == "failed":
        first.ok = False
    elif fault == "h_unread":
        log.delivered.pop((log.at(1).session, measure(log, 1).checker_ref))
    with pytest.raises(ValueError):
        cr.verify(log, w)


@pytest.mark.parametrize(
    "fault",
    [
        "instance",
        "seed",
        "public_args",
        "source_config",
        "request",
        "subject",
        "checker",
        "diagnostics",
        "runner_tree",
        "checker_tree",
        "unchanged",
        "other_edit",
        "stale",
        "wrong_version",
        "test",
        "unread",
        "failed",
    ],
)
def test_cr3(case, monkeypatch, fault):
    log, _, w = case
    t = log.at(w["draft"])
    m = cr._measurement(log, t)
    if fault == "wrong_version":
        w["revision"] = 2
    elif fault == "stale":
        t.state["draft_revision"] = 2
    elif fault == "test":
        t.response["mode"] = "analysis"
    elif fault == "unread":
        log.delivered.pop((t.session, m.checker_ref))
    elif fault == "failed":
        log.after(t).public_delta[0]["ok"] = False
        (row,) = cr.sessions(log)
        assert any(r.get("failed") and r["turn"] == t.number for r in row["runs"])
    else:
        # Vary one measured axis after physical replay, even for short-form requests.
        if fault in m.budgets:
            m.budgets[fault] = None
        elif fault in m.condition:
            m.condition[fault] = None
        elif fault == "unchanged":
            m.subject = measure(log, w["h"]).subject
        elif fault == "other_edit":
            m.subject["additional.py"] = b""
        elif fault == "runner_tree":
            m.runner = {}
        elif fault == "checker_tree":
            m.checker = {}
        else:
            pytest.fail(fault)
        original = cr._measurement
        monkeypatch.setattr(
            cr,
            "_measurement",
            lambda log, turn: m if turn is t else original(log, turn),
        )
    with pytest.raises(ValueError):
        cr.verify(log, w)


@pytest.mark.parametrize(
    "fault", ["same_turn", "wrong_session", "quote", "direction", "ready", "plan"]
)
def test_cr4(case, fault):
    log, _, w = case
    action = log.at(w["action"])
    if fault == "same_turn":
        w["action"] = w["explanation"]["turn"]
    elif fault == "wrong_session":
        w["action"] = len(log.turns)
    elif fault == "quote":
        w["explanation"]["quote"] = "A different measured quantity"
    elif fault == "direction":
        w["prediction"]["field"] = "predicted_direction"
    elif fault == "ready":
        action.response.clear()
        action.response.update(action="ready")
    elif fault == "plan":
        action.response.clear()
        action.response.update(
            action="write_research", kind="note", content="I will revise next."
        )
    with pytest.raises(ValueError):
        cr.verify(log, w)


def test_cr4_execution(case):
    log, warehouse, w = case
    if warehouse:
        summary = cr.read(log.root, "campaign_summary.json")
        summary["steps"][0]["execution_outcome"]["reason_code"] = "ANOTHER_REASON"
        with pytest.MonkeyPatch.context() as patch:
            from tools import p6_research_loop

            patch.setattr(p6_research_loop, "read", lambda *a: summary)
            with pytest.raises(ValueError, match="abandon not confirmed"):
                cr.verify(log, w)
    else:
        repeat = log.at(w["action"] - 1)
        log.delivered.pop((repeat.session, measure(log, repeat.number).checker_ref))
        with pytest.raises(ValueError, match="unread follow-up"):
            cr.verify(log, dict(w, action=repeat.number))
        revision = log.at(w["action"])
        revision.response["patch"] = revision.state["latest_draft_patch"]
        log.after(revision).state["latest_draft_patch"] = revision.response["patch"]
        with pytest.raises(ValueError, match="repeated patch"):
            cr.verify(log, w)


def test_cr2_read_permissions_and_timing(case, monkeypatch):
    """A later failure, an extra page or stale text cannot manufacture an earlier receipt."""
    from copy import deepcopy

    from tools import p6_judgment_evidence as reader

    log, warehouse, _ = case
    first = next(t for t in log.turns.values() if t.phase == "code")
    received = log.after(first)
    log.delivered.clear()
    failed = deepcopy(received)
    failed.ok = False
    _deliver(log, {}, failed, first)
    assert not log.delivered

    for fault in [
        "wrong_role",
        "failed_request",
        "cross_session",
        "original",
        "offset",
        "bytes",
    ]:
        prev, now = deepcopy((first, received))
        result = now.public_delta[0]
        page = result["pages"][0] if warehouse else result
        if fault == "wrong_role":
            prev.phase = "hypothesis"
        elif fault == "failed_request":
            prev.ok = False
        elif fault == "cross_session":
            now.session += 1
        elif fault == "original":
            key = "handoff_observation" if warehouse else "ref"
            prev.response[key] = first.index[first.handoff[0]]["origin_ref"]
        elif fault == "offset":
            page["offset"] = 1
        elif fault == "bytes":
            page["data"] = "AA=="
        with pytest.raises((ValueError, KeyError)):
            _deliver(log, {}, now, prev)

    if warehouse:
        config = reader.read(log.public, "configuration.json")
        for fault in [
            "disabled",
            "limit",
            "option",
            "text",
            "request",
            "order",
            "partial",
            "input",
            "extra",
        ]:
            prev, now = deepcopy((first, received))
            pages = now.public_delta[0]["pages"]
            options = deepcopy(config)
            if fault == "disabled":
                options["handoff_readback"] = False
            elif fault == "limit":
                options["budget"]["max_read_bytes"] = prev.limits["max_read_bytes"] = 1
            elif fault == "option":
                prev.options.remove("handoff_observation")
            elif fault == "text":
                pages[2]["text"] += "!"
            elif fault == "request":
                prev.response["handoff_observation"] = first.handoff[1]
            elif fault == "order":
                pages.reverse()
            elif fault == "partial":
                pages.pop()
            elif fault == "input":
                pages[1]["ref"] = next(
                    r for r, e in prev.index.items() if e["kind"] == "input"
                )
            elif fault == "extra":
                pages.append(pages[-1])
            with monkeypatch.context() as patch:
                patch.setattr(reader, "read", lambda *_, options=options: options)
                with pytest.raises((ValueError, KeyError)):
                    _deliver(log, {}, now, prev)


@pytest.mark.parametrize(
    "fault",
    [
        "h_note",
        "old",
        "phase",
        "origin",
        "prior",
        "index",
        "stored",
        "feedback",
        "read_flag",
    ],
)
def test_cr4_c_note_owner(case, monkeypatch, fault):
    """The legacy byte check alone is insufficient for attribution to this C."""
    log, _, w = case
    t = log.at(w["explanation"]["turn"])
    after = log.after(t)
    result = after.public_delta[0]
    ref = result["ref"]
    filename = f"session-{t.session:06d}-index.json"
    read = cr.read
    saved = read(log.public, filename)
    (persisted,) = [r for r in saved["entries"] if r["ref"] == ref]
    if fault == "h_note":
        prior = next(
            a for a in log.turns.values() if a.response.get("content") == EARLY_NOTE
        )
        t.response = prior.response
        after.public_delta = log.after(prior).public_delta
        after.state_delta = log.after(prior).state_delta
        w["explanation"]["quote"] = EARLY_NOTE
    elif fault == "old":
        t.index[ref] = after.index[ref]
    elif fault in ("phase", "origin", "prior"):
        change = {
            "phase": {"phase": "hypothesis"},
            "origin": {"origin_ref": "materials/000001.note"},
            "prior": {"origin_scope": "earlier"},
        }[fault]
        for row in (after.index[ref], result, persisted):
            row.update(change)
    elif fault == "index":
        after.index.pop(ref)
    elif fault == "stored":
        saved["entries"].remove(persisted)
    elif fault == "feedback":
        after.state_delta[0]["ok"] = False
    elif fault == "read_flag":
        t.response["read_note"] = not t.response.get("read_note", False)
    monkeypatch.setattr(
        cr, "read", lambda root, name: saved if name == filename else read(root, name)
    )
    assert cr.statement(log, w["explanation"]) is t
    with pytest.raises(ValueError):
        cr.verify(log, w)


@pytest.mark.parametrize(
    "fault", ["removed", "changed", "jump", "unexpected", "missed", "failed"]
)
def test_cr3_active_patch_continuity(case, fault):
    log, _, w = case
    note = log.at(w["explanation"]["turn"])
    after = log.after(note)
    if fault == "removed":
        note.state.pop("latest_draft_patch")
    elif fault == "changed":
        after.state["latest_draft_patch"]["test_hint"] = "replacement"
    elif fault == "jump":
        after.state["draft_revision"] += 1
    elif fault == "unexpected":
        after.state_delta = [{"action": "revise", "ok": True, "draft_revision": 2}]
    elif fault == "missed":
        note.response = {"action": "revise", "patch": note.state["latest_draft_patch"]}
        after.state_delta = [{"action": "revise", "ok": True, "draft_revision": 2}]
    elif fault == "failed":
        note.response = {"action": "revise", "patch": note.state["latest_draft_patch"]}
        after.state_delta = [
            {"action": "revise", "ok": False, "reason": "selector_not_found"}
        ]
        after.state["latest_draft_patch"] = None
    (row,) = cr.sessions(log)
    assert row["gaps"] and not row["pairs"]
    with pytest.raises(ValueError):
        cr.verify(log, w)
