"""Optional comparison on a real C edit base, without any model calls."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import HypothesisProposal, PatchProposal
from scion.observation.config import (
    PublicResearchConfig,
    PublicResearchStop,
    normalize_public_research,
)
from scion.tests.test_code_decision_notes import CHECK, PASS, PRIVATE, READY
from scion.tests.test_development_test_materials import (
    ABANDON,
    TEST,
    failed,
    old,
    session,
)
from scion.tests.test_matched_observations import checker, match
from scion.tests.test_observation_execution import budget
from scion.tests.test_public_research_sessions import hypothesis, observe, opened
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_result_delivery import turn
from scion.tests.test_warehouse_direct_outer_smoke import _hypothesis_response

OPTIONS = {
    "matched_observations": True,
    "checker_readback": True,
    "paired_observations": True,
}


def setup_case(tmp_path, role="base", *, warehouse=False, enabled=True, **counts):
    ctrl = make_controller(
        tmp_path,
        warehouse=warehouse,
        limits=budget(**({"max_read_bytes": 65536} | counts)),
        **dict(OPTIONS, paired_observations=enabled),
    )
    approved = (
        HypothesisProposal(**_hypothesis_response()) if warehouse else hypothesis()
    )
    source = ctrl.source_roots[-1]
    c = ctrl.open_session(
        phase="code",
        source_root=source,
        initial_source=True,
        approved_hypothesis=approved,
    )
    target = approved.target_file
    base = (source / target).read_text()
    patch = PatchProposal(
        file_path=target, action="modify", code_content=base + "\n# trial\n"
    )
    request = observe(c, mode="compare_sources", first_role=role)
    del request["source_role"]
    if warehouse:
        request["public_args"]["max_iterations"] = 2
    snapshot = old._snapshot()
    context = snapshot.structured_context
    context.update(
        approved_hypothesis=asdict(approved),
        editable_source_context={
            "approved_target": target,
            "target_api_guidance": "Preserve the public callable.",
            "sources": [
                {"path": target, "content": base, "roles": ["target"], "visible": True}
            ],
            "public_tests": [],
        },
    )
    return (
        c,
        patch,
        request,
        replace(snapshot, structured_context_json=json.dumps(context)),
    )


def revise(patch, code=None):
    base = patch.code_content.removesuffix("\n# trial\n")
    return {
        "action": "revise",
        "patch": dict(
            old._patch(patch.file_path),
            old_string=base,
            new_string=code or patch.code_content,
        ),
    }


def test_default_opt_in_and_prerequisites():
    config = PublicResearchConfig(True, False, budget(), **OPTIONS)
    assert normalize_public_research(config.recorded_options()) == config
    assert (
        "paired_observations"
        not in replace(config, paired_observations=False).recorded_options()
    )
    for change in (
        {"paired_observations": 1},
        {"matched_observations": False},
        {"checker_readback": False},
        {"public_observation_enabled": False},
    ):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            replace(config, **change)


def test_not_offered_to_h_or_without_draft_and_reject_mixed_requests(tmp_path):
    c, patch, request, _ = setup_case(tmp_path)
    h = opened(make_controller(tmp_path / "other", **OPTIONS))
    assert "compare_sources" not in str(h.augment(turn("hypothesis")))
    assert (
        h.execute(request, draft=patch, draft_revision=1)["reason_code"]
        == "REQUEST_INVALID"
    )
    assert c.execute(request)["reason_code"] == "REQUEST_INVALID"
    for extra in (
        {"first_role": "current"},
        {"match_ref": "other"},
        {"source_role": "base"},
        {"read_checker": False},
        {"first_role": []},
    ):
        assert (
            c.execute(dict(request, **extra), draft=patch, draft_revision=1)[
                "reason_code"
            ]
            == "REQUEST_INVALID"
        )
    assert (
        c.execute(dict(request, input_ref="../formal"), draft=patch, draft_revision=1)[
            "reason_code"
        ]
        == "REF_NOT_VISIBLE"
    )
    assert c.service.usage["started_subjects"] == 0
    off, patch, request, _ = setup_case(tmp_path / "off", enabled=False)
    assert (
        off.execute(request, draft=patch, draft_revision=1)["reason_code"]
        == "REQUEST_INVALID"
    )
    assert off.service.usage["started_subjects"] == 0


@pytest.mark.parametrize(
    "warehouse,role,note", [(False, "base", True), (True, "draft", False)]
)
def test_two_real_sides_delivered_before_ready_like_two_manual_requests(
    tmp_path, warehouse, role, note
):
    c, patch, request, snapshot = setup_case(tmp_path, role, warehouse=warehouse)
    steps = [
        revise(patch),
        CHECK,
        dict(request, decision_note=PRIVATE) if note else request,
        READY,
        ABANDON,
    ]
    runner, client = session(
        c,
        steps,
        callback=PASS,
        limits=CodeResearchLimits(
            max_turns=4, max_decision_note_chars=100 if note else 0
        ),
    )
    result = runner.run(snapshot)
    assert result.code_content == patch.code_content
    assert len(client.snapshots) == 4
    first, _, probe, decision = client.snapshots
    assert "compare_sources" not in str(first.provider_tool)
    assert "compare_sources" in str(probe.provider_tool)
    assert ("decision_note" in str(probe.provider_tool)) == note
    if note:
        assert decision.structured_context["code_research"]["decision_notes"][-1] == {
            "text": PRIVATE,
            "action": "observe",
            "turn_index": 2,
            "draft_revision": 1,
        }
        assert json.dumps(PRIVATE) in decision.user_prompt
        assert "decision_notes" not in str(decision.system_blocks)
    pair = decision.structured_context["public_observation"]["tool_results"][-1]
    assert pair["ok"] and pair["reason_code"] == "COMPLETED"
    a, b = pair["runs"]
    assert a["source_condition"]["role"] == role and b["match_ref"] == a["ref"]
    assert c.service.session_actions == 4
    assert (
        c.service.usage["started_subjects"] == c.service.usage["started_checkers"] == 2
    )
    root = c.service.materials.root
    base = (c.controller.source_roots[-1] / patch.file_path).read_text()
    manual = dict(request, mode="subject_run", read_checker=True)
    manual["source_role"] = manual.pop("first_role")
    kwargs = {"draft": patch, "draft_revision": 1}
    x = c.execute(manual, **kwargs)
    y = c.execute(
        match(x["ref"], b["source_condition"]["role"], read_checker=True), **kwargs
    )
    assert c.service.session_actions == 8
    for side, other in ((a, x), (b, y)):
        assert side["source_condition"] == other["source_condition"]
        assert side["readback"]["text"].encode() == (root / checker(side)).read_bytes()
        assert checker(side) in decision.user_prompt and checker(side) not in str(
            decision.system_blocks
        )
    assert {r["source_condition"]["role"] for r in (a, b)} == {"base", "draft"}
    for side in (a, b, x, y):
        folder = root / Path(side["ref"]).parent
        draft = side["source_condition"]["role"] == "draft"
        assert side["source_condition"].get("draft_revision") == (1 if draft else None)
        assert (folder / "subject" / patch.file_path).read_text() == (
            patch.code_content if draft else base
        )
        req = json.loads((root / side["request_ref"]).read_bytes())
        assert "decision_note" not in req
        assert all(
            req[k] == request[k] for k in ("input_ref", "seed", "limits", "public_args")
        )
        run = json.loads((folder / "input/request.json").read_bytes())
        record = json.loads((folder / "record.json").read_bytes())
        if side is a:
            expected = run
            usage = record["usage"]
        assert all(run[k] == expected[k] for k in ("instance", "seed", "public_args"))
        for k in ("subject", "checker"):
            assert (
                record["usage"][k]["started"]
                and record["usage"][k]["limits"] == usage[k]["limits"]
            )
    c.close()
    for p in c.controller.continuity.root.rglob("*"):
        if p.is_file():
            assert b"decision_note" not in p.read_bytes()
            assert PRIVATE.encode() not in p.read_bytes()


@pytest.mark.parametrize(
    "counts",
    [
        {"max_actions_per_session": 3},
        {"max_subject_runs": 1},
        {"max_checker_runs": 1},
    ],
)
def test_refused_once_when_known_counts_cannot_cover_both_sides(tmp_path, counts):
    c, patch, req, _ = setup_case(tmp_path, **counts)
    result = c.execute(req, draft=patch, draft_revision=1)
    assert (
        result["reason_code"] == "LIMIT_NOT_AVAILABLE"
        and result["execution"] == "not_started"
    )
    assert c.service.session_actions == 1 and c.service.usage["started_subjects"] == 0
    assert not c.service.stopped


def test_global_stop_remains_terminal(tmp_path):
    c, patch, req, _ = setup_case(tmp_path)
    c.service.usage["started_subjects"] = c.service.budget.max_subject_runs
    with pytest.raises(PublicResearchStop, match="GLOBAL_RESEARCH_LIMIT"):
        c.execute(req, draft=patch, draft_revision=1)
    assert c.service.stopped


@pytest.mark.parametrize(
    "fault",
    [
        "partial",
        "stop",
        "changed",
        "first_error",
        "second_error",
        "remaining_wall",
        "retention",
    ],
)
def test_incomplete_never_claims_both_results(tmp_path, fault):
    c, patch, req, _ = setup_case(
        tmp_path,
        "draft" if fault == "first_error" else "base",
        max_read_bytes=4 if fault == "partial" else 65536,
    )
    root = c.service.materials.root
    if fault.endswith("_error"):
        patch = replace(
            patch,
            code_content="def solve(*args,**kwargs): raise RuntimeError('no result')\n",
        )

    def between(phase):
        assert phase == "code"
        if fault == "stop":
            raise PublicResearchStop("EXTERNAL_STOP_REQUESTED", phase=phase)
        if fault == "remaining_wall":
            c.service.usage["wall_seconds"] = c.service.budget.total_wall_seconds - 5
        if fault == "retention":
            c.controller.failure_reason = "PERSISTENCE_ERROR"
        if fault == "changed":
            path = root / req["input_ref"]
            path.write_bytes(path.read_bytes() + b" ")

    c.check_research_stop = between
    if fault in ("stop", "retention"):
        reason = (
            "PERSISTENCE_ERROR" if fault == "retention" else "EXTERNAL_STOP_REQUESTED"
        )
        with pytest.raises(PublicResearchStop, match=reason):
            c.execute(req, draft=patch, draft_revision=1)
    else:
        result = c.execute(req, draft=patch, draft_revision=1)
        assert not result["ok"] and result["reason_code"] == "PAIR_INCOMPLETE"
        runs = result["runs"]
        if fault == "partial":
            assert not runs[0]["readback"]["complete"] and len(runs) == 1
        if fault == "remaining_wall":
            assert runs[0]["readback"]["complete"]
            assert runs[1]["reason_code"] == "LIMIT_NOT_AVAILABLE"
            assert runs[1]["execution"] == "not_started"
            assert "wall_seconds" in runs[1]["limit_violations"]
        if fault == "changed":
            assert runs[1]["reason_code"] == "MATERIAL_UNAVAILABLE"
        if fault.endswith("_error"):
            assert (
                runs[-1]["reason_code"] == "SUBJECT_ERROR"
                and "readback" not in runs[-1]
            )
    assert (root / "observation-000001/public.json").exists()
    assert c.service.usage["started_subjects"] == (2 if fault == "second_error" else 1)
    assert c.service.session_actions == {
        "first_error": 1,
        "second_error": 3,
        "changed": 3,
        "remaining_wall": 3,
    }.get(fault, 2)


@pytest.mark.parametrize("veto", [False, True])
def test_comparison_cannot_qualify_or_clear_veto_and_revise_needs_retest(
    tmp_path, veto
):
    c, patch, req, snapshot = setup_case(tmp_path)
    steps = [
        revise(patch),
        *([TEST] if veto else []),
        req,
        READY,
        revise(patch, patch.code_content + "# changed\n"),
        READY,
        CHECK,
        READY,
        ABANDON,
    ]
    runner, client = session(
        c, steps, callback=lambda *args: failed(*args) if args[-1] else PASS(*args)
    )
    result = runner.run(snapshot)
    assert result.code_content.endswith("# changed\n")
    assert len(client.snapshots) == len(steps) - 1
    assert client.snapshots[3 + int(veto)].structured_context["code_research"][
        "tool_results"
    ][-1]["reason"] == (
        "latest_draft_falsifier_failed" if veto else "latest_draft_not_passing"
    )
    assert (
        client.snapshots[-2].structured_context["code_research"]["tool_results"][-1][
            "reason"
        ]
        == "latest_draft_not_passing"
    )


def test_formal_campaign_stop_after_first_check(tmp_path, monkeypatch):
    from scion.tests.test_research_investigation import make_campaign

    manager = make_campaign(
        tmp_path,
        monkeypatch,
        intent="formal_target",
        limit=None,
        public_options=OPTIONS,
    )
    ctrl = manager._public_research
    c = opened(ctrl, "code")
    target = hypothesis().target_file
    patch = PatchProposal(
        file_path=target,
        action="modify",
        code_content=(c.source_root / target).read_text() + "\n# check\n",
    )
    request = observe(c, mode="compare_sources", first_role="base")
    del request["source_role"]
    assert c.check_research_stop is None
    readback = c._readback

    def trigger(*args):
        page = readback(*args)
        assert page["complete"]
        manager.request_stop()
        return page

    monkeypatch.setattr(c, "_readback", trigger)
    with pytest.raises(PublicResearchStop, match="EXTERNAL_STOP_REQUESTED"):
        c.execute(request, draft=patch, draft_revision=1)
    assert (
        c.service.usage["started_subjects"] == c.service.usage["started_checkers"] == 1
    )
    assert (c.service.materials.root / "observation-000001/checker.result").is_file()
    assert not (c.service.materials.root / "observation-000002").exists()


def test_first_page_only_keeps_intention_without_promoting_partial_result(tmp_path):
    c, patch, req, snapshot = setup_case(tmp_path, max_read_bytes=4)
    steps = [
        revise(patch),
        dict(req, decision_note="still uncertain"),
        dict(req, first_role="unknown", decision_note="not executed"),
        ABANDON,
    ]
    runner, client = session(
        c, steps, limits=CodeResearchLimits(max_turns=3, max_decision_note_chars=64)
    )
    assert runner.run(snapshot).reason == ABANDON["reason"]
    last = client.snapshots[-1]
    assert "compare_sources" not in str(last.provider_tool)
    notes = last.structured_context["code_research"]["decision_notes"]
    assert [d["text"] for d in notes] == ["still uncertain"]
    assert "still uncertain" not in str(last.system_blocks)
    assert "not executed" not in last.user_prompt
    packet, error = last.structured_context["public_observation"]["tool_results"]
    assert not packet["ok"] and packet["reason_code"] == "PAIR_INCOMPLETE"
    assert not packet["runs"][0]["readback"]["complete"]
    assert error["reason_code"] == "REQUEST_INVALID"
    assert c.service.usage["started_subjects"] == 1 and c.service.session_actions == 3
