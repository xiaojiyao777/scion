"""MO1–MO6. Scripted selection, real public runs and failure paths only."""

import base64
import json
from dataclasses import replace
from pathlib import Path

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.core.models import HypothesisProposal, PatchProposal
from scion.observation.config import PublicResearchStop
from scion.observation.source import ObservationError
from scion.tests.test_development_test_materials import ABANDON, REVISE, TEST, session
from scion.tests.test_observation_execution import budget
from scion.tests.test_public_research_sessions import (
    ctests,
    htests,
    hypothesis,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller, read
from scion.tests.test_research_investigation import context
from scion.tests.test_result_delivery import fields, rendered, results_budget, turn
from scion.tests.test_warehouse_direct_outer_smoke import _hypothesis_response
from scion.tests.unit.proposal.test_m32_hypothesis_candidate_bank import _select, _stage


def match(ref, role="current", **extra):
    return {
        "action": "observe",
        "mode": "subject_run",
        "source_role": role,
        "match_ref": ref,
        **extra,
    }


def checker(view):
    return view["ref"].removesuffix("public.json") + "checker.result"


def refs(view):
    return [view["ref"], view["request_ref"], checker(view)]


def measured(owner, request, **kwargs):
    result = owner.execute(request, **kwargs)
    assert result.get("data") == "valid" and result["reason_code"] == "COMPLETED", (
        result
    )
    return result


def own_input(h):
    path = h.service.materials.root / h.entries[0]["ref"]
    return h.execute(
        {"action": "write_research", "kind": "input", "content": " " + path.read_text()}
    )["ref"]


@pytest.mark.parametrize(
    "phase,limit", [("hypothesis", 1), ("hypothesis", 0), ("code", 1)]
)
def test_mo1_opt_in_shapes_and_rejected_mixed_requests(tmp_path, phase, limit):
    ctrl = make_controller(tmp_path, materials=False)
    owner = opened(ctrl, phase)
    owner.research_context = lambda: context(limit=limit)
    base = turn(phase)
    before = owner.augment(base)
    assert "match_ref" not in fields(before) and "match_ref" not in before.user_prompt
    request = match(
        "observation-000001/public.json", "base" if phase == "code" else "current"
    )
    assert owner.execute(request)["reason_code"] == "REQUEST_INVALID"
    with pytest.raises(ObservationError, match="REQUEST_INVALID"):
        owner.freeze_handoff(hypothesis(), [], observations=[])
    ctrl.matched_observations = True
    for bad_group in ((), None, "", [None]):
        with pytest.raises(ObservationError, match="REQUEST_INVALID"):
            owner.freeze_handoff(hypothesis(), [], observations=bad_group)
    snap = owner.augment(base)
    assert "match_ref" in fields(snap) and "match_ref" in snap.user_prompt
    export = phase == "hypothesis" and limit > 0
    assert ("handoff_observations" in fields(snap)) == export
    assert ("handoff_observations" in snap.user_prompt) == export
    assert "match_ref" not in str(snap.system_blocks)
    assert owner.augment(base, actions=False).provider_tool == base.provider_tool
    bad = [
        request | {key: value}
        for key, value in observe(owner).items()
        if key not in request
    ]
    bad += [
        request | changes
        for changes in (
            {"mode": "analysis"},
            {"read_checker": False},
            {"draft_revision": 1},
            {"source_role": "base" if phase == "hypothesis" else "current"},
        )
    ]
    for invalid in bad:
        assert owner.execute(invalid)["reason_code"] == "REQUEST_INVALID"
    assert ctrl.service.session_actions == len(bad) + 1
    assert ctrl.service.usage["started_subjects"] == 0


@pytest.mark.parametrize("candidates", [1, 2])
def test_mo1_mo2_group_selection_in_the_actual_h_loop(tmp_path, candidates):
    h = opened(make_controller(tmp_path, matched_observations=True, materials=False))
    view = measured(h, observe(h))
    first = [{"action": "read_source", "ref": "source-0001"}]
    if candidates == 1:
        submit = {
            "action": "finalize_hypothesis",
            "hypothesis": htests._hypothesis(),
            "research_basis": htests._basis("source-0001"),
        }
    else:
        first += [
            _stage(
                i, dict(htests._hypothesis(), hypothesis_text=f"Different proposal {i}")
            )
            for i in (1, 2)
        ]
        submit = _select(2)
    steps = first + [
        submit | {"handoff_observations": [view["ref"], "unknown"]},
        submit | {"handoff_observations": [view["ref"]]},
    ]
    runner, client = htests._run(
        steps,
        limits=CodeResearchLimits(
            max_turns=len(steps), max_hypothesis_candidates=candidates
        ),
    )
    runner._observation = h
    assert isinstance(
        runner.run(htests._snapshot(include_history=False)),
        htests.HypothesisResearchFinalized,
    )
    action = htests._tool_action(client.calls[-1], submit["action"])
    assert "handoff_observations" in action["properties"]
    assert "handoff_observations" not in action["required"]
    assert "REF_NOT_VISIBLE" in client.calls[-1]["system_text"]
    assert [e["origin_ref"] for e in json.loads(h.handoff.entries_json)] == refs(view)
    assert h.controller.handoff_count == 1


@pytest.mark.parametrize("warehouse", [False, True])
@pytest.mark.parametrize("custom", [False, True])
def test_mo2_mo3_real_tree_versions_conditions_and_checks(tmp_path, warehouse, custom):
    ctrl = make_controller(
        tmp_path,
        matched_observations=True,
        checker_readback=True,
        materials=custom,
        warehouse=warehouse,
    )
    h = opened(ctrl)
    source = ctrl.source_roots[-1]
    root = ctrl.service.materials.root
    approved = (
        HypothesisProposal(**_hypothesis_response()) if warehouse else hypothesis()
    )
    initial = observe(h, seed=29)
    if warehouse:
        initial["public_args"]["max_iterations"] = 2
    if custom:
        initial["input_ref"] = own_input(h)
    first = measured(h, initial)
    second = measured(h, match(first["ref"]))
    assert second["match_ref"] == first["ref"] and "readback" not in second
    with pytest.raises(ObservationError, match="REQUEST_INVALID"):
        h.freeze_handoff(approved, [], observations=[first["ref"]] * 2)
    with pytest.raises(ObservationError, match="REF_NOT_VISIBLE"):
        h.freeze_handoff(
            approved, [], observations=[first["ref"], first["request_ref"]]
        )
    assert h.handoff is None and not list(root.glob("handoff-*"))
    handoff = h.freeze_handoff(
        approved, [first["request_ref"]], observations=[first["ref"], second["ref"]]
    )
    c = ctrl.open_session(
        phase="code",
        source_root=source,
        initial_source=True,
        approved_hypothesis=approved,
        handoff=handoff,
    )
    copies = {e["origin_ref"]: e["ref"] for e in c.handoff_entries}
    inputs = [initial["input_ref"]] if custom else []
    assert list(copies) == [
        first["request_ref"],
        first["ref"],
        checker(first),
        *inputs,
        *refs(second),
    ]
    assert not set(c.visible).intersection(copies)
    for ref, path in copies.items():
        assert (root / ref).read_bytes() == (root / path).read_bytes()
    assert c.execute(match(first["ref"], "base"))["reason_code"] == "REF_NOT_VISIBLE"
    reference = copies[first["ref"]]
    assert (
        c.execute(match(reference, "draft"))["reason_code"]
        == "DRAFT_PREFLIGHT_REJECTED"
    )
    base = measured(c, match(reference, "base"))
    target = approved.target_file
    original = (source / target).read_text()
    prior = base
    for revision in (1, 2):
        code = original + f"\n# measured version {revision}\n"
        patch = PatchProposal(file_path=target, action="modify", code_content=code)
        draft = measured(
            c,
            match(prior["ref"], "draft", read_checker=True),
            draft=patch,
            draft_revision=revision,
        )
        assert draft["source_condition"]["draft_revision"] == revision
        assert (
            root / Path(draft["ref"]).parent / "subject" / target
        ).read_text() == code
        assert (
            draft["readback"]["text"].encode() == (root / checker(draft)).read_bytes()
        )
        prior = draft
    last = measured(c, match(prior["ref"], "base"))
    assert (
        root / Path(last["ref"]).parent / "subject" / target
    ).read_text() == original
    assert (source / target).read_text() == original
    for i in range(1, 7):
        folder = root / f"observation-{i:06d}"
        run = json.loads((folder / "input/request.json").read_bytes())
        record = json.loads((folder / "record.json").read_bytes())
        req = json.loads((folder / "public_request.json").read_bytes())
        view = json.loads((folder / "public.json").read_bytes())
        if i == 1:
            expected, limits = run, record
        assert req["limits"] == initial["limits"]
        assert req.get("match_ref") == view.get("match_ref")
        assert (root / req["input_ref"]).read_bytes() == (
            root / initial["input_ref"]
        ).read_bytes()
        assert all(
            run[key] == expected[key] for key in ("seed", "instance", "public_args")
        )
        assert record["requested_limits"] == limits["requested_limits"]
        for side in ("subject", "checker"):
            assert record["usage"][side]["started"]
            assert record["usage"][side]["limits"] == limits["usage"][side]["limits"]
            assert record["usage"][side]["wall_seconds"] > 0
    assert (
        ctrl.service.usage["started_subjects"]
        == ctrl.service.usage["started_checkers"]
        == 6
    )
    assert ctrl.service.session_actions == 8


@pytest.mark.parametrize(
    "selection", ["status", "wrong_checker", "missing_input", "complete"]
)
def test_mo2_manual_selection_never_expands_in_c(tmp_path, selection):
    ctrl = make_controller(tmp_path, matched_observations=True, materials=False)
    h = opened(ctrl)
    source = own_input(h)
    view = measured(h, observe(h, input_ref=source))
    choices = refs(view)
    if selection == "status":
        choices = choices[:1]
    elif selection == "wrong_checker":
        other = measured(h, observe(h, input_ref=source))
        choices = [*choices[:2], checker(other), source]
    elif selection == "complete":
        choices.append(source)
    handoff = h.freeze_handoff(hypothesis(), choices)
    c = opened(ctrl, "code", handoff=handoff)
    assert [e["origin_ref"] for e in c.handoff_entries] == choices
    before = ctrl.service.usage["started_subjects"]
    response = c.execute(match(c.handoff_entries[0]["ref"], "base"))
    if selection == "complete":
        assert response["data"] == "valid" and "readback" not in response
    else:
        assert response["reason_code"] == "REF_NOT_VISIBLE"
    assert ctrl.service.usage["started_subjects"] == before + int(
        selection == "complete"
    )


@pytest.mark.parametrize("handed", [False, True])
def test_mo4_refuse_tampering_even_with_equal_lengths_and_same_inputs(tmp_path, handed):
    ctrl = make_controller(tmp_path, matched_observations=True, materials=False)
    h = opened(ctrl)
    source = own_input(h)
    view = measured(h, observe(h, input_ref=source))
    owner, role = h, "current"
    names = [*refs(view), source]
    if handed:
        handoff = h.freeze_handoff(hypothesis(), [], observations=[view["ref"]])
        owner, role = opened(ctrl, "code", handoff=handoff), "base"
        names = [e["ref"] for e in owner.handoff_entries]
    request = match(names[0], role)
    root = ctrl.service.materials.root
    for index, old, new in (
        (0, b'"valid"', b'"xxxxx"'),
        (1, b'"wall_seconds":8', b'"wall_seconds":7'),
        (1, b'"time_limit_sec":0.03', b'"time_limit_sec":0.02'),
        (1, b'"seed":17', b'"seed":18'),
        (2, b'"pass"', b'"fail"'),
        (3, b" ", b"\t"),
    ):
        path = root / names[index]
        body = path.read_bytes()
        assert old in body and len(old) == len(new)
        path.write_bytes(body.replace(old, new, 1))
        assert owner.execute(request)["reason_code"] == "MATERIAL_UNAVAILABLE"
        if not handed:
            with pytest.raises(ObservationError, match="MATERIAL_UNAVAILABLE"):
                h.freeze_handoff(hypothesis(), [], observations=[view["ref"]])
        path.write_bytes(body)
    for idx in (0, 1, 2):
        row = owner._entry(names[idx])
        previous = row["source_condition"]
        row["source_condition"] = previous | {"draft_revision": 2}
        assert owner.execute(request)["reason_code"] in {
            "REF_NOT_VISIBLE",
            "MATERIAL_UNAVAILABLE",
        }
        row["source_condition"] = previous
    saved = ctrl.service.budget
    ctrl.service.budget = replace(saved, preparation_wall_seconds=2)
    assert owner.execute(request)["reason_code"] == "MATERIAL_UNAVAILABLE"
    ctrl.service.budget = saved
    path = root / names[2]
    copy = tmp_path / "other"
    path.rename(copy)
    assert owner.execute(request)["reason_code"] == "REF_NOT_VISIBLE"
    for alias in (path.symlink_to, path.hardlink_to):
        alias(copy)
        assert owner.execute(request)["reason_code"] == "REF_NOT_VISIBLE"
        path.unlink()
    assert ctrl.service.usage["started_subjects"] == 1


def test_mo4_no_analysis_failed_source_or_implicit_recovery(tmp_path):
    ctrl = make_controller(tmp_path, matched_observations=True, materials=False)
    c = opened(ctrl, "code")
    script = c.execute(
        {"action": "write_research", "kind": "script", "content": "print(42)"}
    )
    req = observe(c)
    analysis = c.execute(
        {
            "action": "observe",
            "mode": "analysis",
            "input_refs": [],
            "script_ref": script["ref"],
            "limits": req["limits"],
        }
    )
    too_small = req | {
        "limits": req["limits"]
        | {"output_bytes": ctrl.service.budget.checker.output_bytes + 1}
    }
    failed = c.execute(too_small)
    assert failed["reason_code"] == "OUTPUT_LIMIT"
    for ref in (analysis["ref"], failed["ref"], failed["request_ref"], script["ref"]):
        assert c.execute(match(ref, "base"))["reason_code"] == "REF_NOT_VISIBLE"
    first = measured(c, req)
    patch = PatchProposal(
        file_path=hypothesis().target_file,
        action="modify",
        code_content="def broken(: pass",
    )
    assert (
        c.execute(match(first["ref"], "draft"), draft=patch, draft_revision=1)[
            "reason_code"
        ]
        == "DRAFT_PREFLIGHT_REJECTED"
    )
    svc = ctrl.service
    svc.usage["wall_seconds"] = svc.budget.total_wall_seconds - 4
    result = c.execute(match(first["ref"], "base"))
    assert result["reason_code"] == "LIMIT_NOT_AVAILABLE"
    assert (
        result["limit_violations"]["wall_seconds"]["requested"]
        == req["limits"]["wall_seconds"]
    )
    assert svc.usage["started_subjects"] == 2 and svc.usage["started_checkers"] == 1


def test_mo5_c_reads_prior_checker_only_on_request_and_p4_links(tmp_path):
    ctrl = make_controller(
        tmp_path / "from", matched_observations=True, checker_readback=True
    )
    h = opened(ctrl)
    inp = own_input(h)
    first = measured(h, observe(h, input_ref=inp))
    c = opened(
        ctrl,
        "code",
        handoff=h.freeze_handoff(hypothesis(), [], observations=[first["ref"]]),
    )
    copies = {e["origin_ref"]: e["ref"] for e in c.handoff_entries}
    assert rendered(c.augment(turn("code"))) == []
    b = results_budget()
    prior = c.execute(
        {
            "action": "read_research",
            "ref": copies[checker(first)],
            "offset": 0,
            "length": 4096,
        }
    )
    c.record_result(b, prior)
    second = measured(c, match(copies[first["ref"]], "base", read_checker=True))
    c.record_result(b, second)
    old, view, current = rendered(c.augment(turn("code")))
    assert view["match_ref"] == copies[first["ref"]]
    assert current["via"] == "read_checker" and "via" not in old
    for page, original in ((old, first), (current, second)):
        assert page["complete"]
        assert (
            base64.b64decode(page["data"], validate=True)
            == (ctrl.service.materials.root / checker(original)).read_bytes()
        )
    assert ctrl.service.session_actions == 3
    c.close()
    assert ctrl.failure_reason is None
    imported = make_controller(
        tmp_path / "import", matched_observations=True, imports=[ctrl.continuity.root]
    )
    for fresh in (opened(ctrl), opened(imported)):
        index = {e["origin_ref"]: e for e in fresh.entries if "origin_scope" in e}
        row = index[second["ref"]]
        assert not row["missing_dependencies"]
        assert index[inp]["ref"] in row["dependencies"]
        assert index[first["ref"]]["ref"] in row["dependencies"]
        assert json.loads(read(fresh, row["ref"]))["match_ref"] == copies[first["ref"]]
        assert fresh.execute(match(row["ref"]))["reason_code"] == "REF_NOT_VISIBLE"
        old_input_run = measured(fresh, observe(fresh, input_ref=index[inp]["ref"]))
        with pytest.raises(ObservationError, match="REF_NOT_VISIBLE"):
            fresh.freeze_handoff(hypothesis(), [], observations=[old_input_run["ref"]])


@pytest.mark.parametrize("mode", ["untested", "veto", "ready"])
def test_mo6_positive_result_does_not_establish_or_delay_ready(tmp_path, mode):
    ctrl = make_controller(
        tmp_path, matched_observations=True, checker_readback=True, materials=False
    )
    c = opened(ctrl, "code")
    first = measured(c, observe(c))
    steps = [REVISE] + ([] if mode == "untested" else [TEST])
    steps += [
        match(first["ref"], "base", read_checker=True),
        {"action": "ready"},
        ABANDON,
    ]
    runner, script = session(c, steps)
    if mode == "ready":
        runner._test_patch = ctests._passing_development_test
    result = runner.run(ctests._snapshot())
    assert rendered(script.snapshots[-1])[-1]["via"] == "read_checker"
    if mode == "ready":
        assert (
            isinstance(result, PatchProposal)
            and runner.provider_calls_used == len(steps) - 1
        )
    else:
        assert isinstance(
            result, ctests.CodeResearchAbandon
        ) and runner.provider_calls_used == len(steps)
        if mode == "veto":
            assert "latest_draft_falsifier_failed" in str(
                script.snapshots[-1].system_blocks
            )


@pytest.mark.parametrize(
    "failure,reason",
    [
        ("local", "PROPOSAL_LOCAL_LIMIT"),
        ("shared", "GLOBAL_RESEARCH_LIMIT"),
        ("isolation", "ISOLATION_UNAVAILABLE"),
        ("persistence", "PERSISTENCE_ERROR"),
        ("stop", "USER_INTERRUPTED"),
    ],
)
def test_mo6_reuse_keeps_typed_stops_and_charges(
    tmp_path, monkeypatch, failure, reason
):
    limits = budget(
        max_actions_per_session=1 if failure == "local" else 10,
        max_subject_runs=1 if failure == "shared" else 10,
    )
    ctrl = make_controller(
        tmp_path, matched_observations=True, materials=False, limits=limits
    )
    h = opened(ctrl)
    first = measured(h, observe(h))
    if failure in ("isolation", "persistence", "stop"):

        def fault(*args, **kwargs):
            raise {
                "isolation": ObservationError(reason),
                "persistence": OSError(),
                "stop": KeyboardInterrupt(),
            }[failure]

        monkeypatch.setattr(ctrl.service.sandbox, "run", fault)
    with pytest.raises(PublicResearchStop, match=reason):
        h.execute(match(first["ref"]))
    assert ctrl.service.usage["started_subjects"] == 1
    assert ctrl.service.session_actions == 2
    assert (ctrl.service.materials.root / checker(first)).is_file()


@pytest.mark.parametrize(
    "matched,publish", [(False, False), (True, False), (False, True), (True, True)]
)
def test_mo2_private_links_live_on_h_originals_only_under_new_options(
    tmp_path, matched, publish
):
    ctrl = make_controller(
        tmp_path, matched_observations=matched, public_abandon_note=publish
    )
    early = opened(ctrl)
    early.execute(
        {"action": "write_research", "kind": "note", "content": "Earlier finding"}
    )
    early.close()
    h = opened(ctrl)
    old = next(e["ref"] for e in h.entries if e["kind"] == "note")
    note = h.execute(
        {
            "action": "write_research",
            "kind": "note",
            "content": "A revision",
            "supersedes_ref": old,
        }
    )
    content = (ctrl.service.materials.root / h.entries[0]["ref"]).read_text()
    source = h.execute(
        {
            "action": "write_research",
            "kind": "input",
            "content": content,
            "supersedes_ref": old,
        }
    )
    observed = measured(h, observe(h, input_ref=source["ref"]))
    group = [observed["ref"]] if matched else []
    items = [note["ref"]] + ([] if matched else [source["ref"], observed["ref"]])
    handoff = h.freeze_handoff(
        hypothesis(), items, **({"observations": group} if matched else {})
    )
    c = opened(ctrl, "code", handoff=handoff)
    rows = {r["origin_ref"]: r for r in c.handoff_entries}
    assert old not in c.visible
    for ref in (note["ref"], source["ref"]):
        assert ("supersedes_ref" in rows[ref]) == (not matched and not publish)
        assert h._entry(ref)["supersedes_ref"] == old
    assert ("dependencies" in rows[observed["ref"]]) == (not matched and not publish)
    assert any("/subject/" in ref for ref in h._entry(observed["ref"])["dependencies"])
    fresh = opened(ctrl)
    original = {e["origin_ref"]: e for e in fresh.entries if "origin_scope" in e}
    for ref in (note["ref"], source["ref"]):
        assert original[ref]["supersedes_ref"] == old
    assert original[source["ref"]]["ref"] in original[observed["ref"]]["dependencies"]
