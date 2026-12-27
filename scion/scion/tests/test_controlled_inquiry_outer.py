"""U2–U4. Scripted transport through real campaigns, public processes and the offline reader."""

import base64
import json
import shutil
from dataclasses import replace
from functools import partial

import pytest
from scion.observation.material_prompt import HEADER
from scion.tests import test_research_investigation as fixture
from scion.tests.test_public_research_outer import ResearchScript, _basis
from tools.p6_loop_evidence import binary, measure, read, timeline
from tools.p6_research_loop import acted, compare, verify

PRIVATE = "AUDIT-ONLY-9471"
WHY = "One paired run cannot establish a repeatable improvement."
REASSESS = "The previous single comparison does not establish stability. Defer a claim of repeatability."


def _page(results):
    page = results[-1]
    assert page["ok"] and page["complete"] and page["offset"] == 0
    return json.loads(base64.b64decode(page["data"], validate=True))


def _read(ref):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": 4096}


def _steps(warehouse, candidates):
    module = fixture.wh if warehouse else fixture.cv
    if warehouse:
        old = "vid = rng.choice(non_empty)"
        new = "vid = min(non_empty, key=lambda i: len(new_sol.vehicles[i].order_ids))"
        change = "Choose the vehicle with fewest orders for a downgrade attempt."
    else:
        old = "savings.sort(reverse=True)"
        new = "savings.sort(key=lambda item: -item[0])"
        change = "Break equal savings by original enumeration order."
    hypothesis = dict(
        module._hypothesis_response(),
        hypothesis_text=change,
        expected_effect="A changed selection could reduce cost on this public input.",
        target_weakness="Selection order may hide alternative solutions.",
    )
    patch = {
        "file_path": hypothesis["target_file"],
        "action": "modify",
        "edit_intent": "exact_replace",
        "old_string": old,
        "new_string": new,
        "replace_all": False,
        "test_hint": None,
    }
    h = yield
    h = yield ResearchScript(hypothesis, patch, warehouse).observe(h, "current") | {"read_checker": True}
    results = h["public_observation"]["tool_results"]
    assert _page(results)["feasibility"] == "pass"
    original = results[-2]["ref"]
    yield {"action": "read_source", "ref": "source-0001"}
    if candidates == 2:
        alternate = dict(hypothesis, hypothesis_text="Try the opposite selection order.")
        for slot, choice in enumerate((alternate, hypothesis), 1):
            yield {
                "action": "stage_hypothesis_candidate",
                "slot": slot,
                "hypothesis": choice,
                "research_basis": _basis("source-0001"),
            }
        submit = {"action": "select_hypothesis_candidate", "slot": 2}
    else:
        submit = {
            "action": "finalize_hypothesis",
            "hypothesis": hypothesis,
            "research_basis": _basis("source-0001"),
        }
    c = yield submit | {"handoff_observations": [original]}
    rows = [r for r in c["research_material_index"] if r["ref"] in c["research_handoff"]]
    assert len(rows) == 3 and rows[0]["origin_ref"] == original
    assert all("dependencies" not in r and "supersedes_ref" not in r for r in rows)
    copy = rows[0]["ref"]
    c = yield _read(rows[2]["ref"])
    assert _page(c["public_observation"]["tool_results"])["feasibility"] == "pass"
    c = yield {
        "action": "observe",
        "mode": "subject_run",
        "source_role": "base",
        "match_ref": copy,
        "read_checker": True,
    }
    results = c["public_observation"]["tool_results"]
    base, first = results[-2]["ref"], _page(results)
    yield {"action": "revise", "patch": patch}
    c = yield {
        "action": "observe",
        "mode": "subject_run",
        "source_role": "draft",
        "match_ref": base,
        "read_checker": True,
    }
    results = c["public_observation"]["tool_results"]
    draft, second = results[-2]["ref"], _page(results)
    assert first["consistency"] == second["consistency"] == "pass"
    scores = [x["recomputed_objective"] for x in (first, second)]
    h = yield {
        "action": "abandon",
        "reason": PRIVATE,
        "public_judgment": {
            "why": WHY,
            "claim": json.dumps(scores),
            "scope": "One input and one seed.",
            "evidence_refs": [copy, base, draft],
        },
    }
    (judgment,) = [r for r in h["research_material_index"] if r["phase"] == "code" and r["kind"] == "note"]
    assert not judgment["missing_dependencies"] and len(judgment["dependencies"]) == 3
    h = yield _read(judgment["ref"])
    body = _page(h["public_observation"]["tool_results"])
    assert body["why"] == WHY and body["latest_draft_revision"] == 1
    assert body["evidence_refs"] == [copy, base, draft] and json.loads(body["claim"]) == scores
    index = {r["ref"]: r for r in h["research_material_index"]}
    for ref, score in zip(judgment["dependencies"][1:], scores, strict=True):
        row = index[ref]
        (checker,) = [
            dep for dep in row["dependencies"] if index[dep]["origin_ref"].endswith("/checker.result")
        ]
        h = yield _read(checker)
        assert _page(h["public_observation"]["tool_results"])["recomputed_objective"] == score
    h = yield {
        "action": "write_research",
        "kind": "note",
        "content": REASSESS,
        "evidence_refs": [judgment["ref"]],
    }
    yield dict(fixture.CONCLUDE, note_refs=[h["public_observation"]["tool_results"][-1]["ref"]])


class Script:
    model = "scripted-offline"

    def __init__(self, warehouse, candidates):
        self.steps = _steps(warehouse, candidates)
        next(self.steps)
        self.calls = 0

    def call_with_tool(self, prompt, tool, model, *, request_kind, system_blocks):
        self.calls += 1
        assert self.calls <= 15
        assert PRIVATE not in prompt and PRIVATE not in str(system_blocks)
        assert request_kind == tool["name"]
        return self.steps.send(json.loads(prompt.rsplit(HEADER, 1)[1]))


@pytest.fixture(scope="module", params=[False, True], ids=["cvrp", "warehouse"])
def campaign(tmp_path_factory, request):
    with pytest.MonkeyPatch.context() as patch:
        return _inquiry(tmp_path_factory.mktemp("inquiry"), patch, request.param)


def _inquiry(tmp_path, monkeypatch, warehouse, candidates=1):
    script = Script(warehouse, candidates)
    monkeypatch.setattr(
        fixture,
        "CodeResearchLimits",
        partial(fixture.CodeResearchLimits, max_hypothesis_candidates=candidates),
    )
    monkeypatch.setattr(fixture.wh if warehouse else fixture.cv, "_CountingMockLLM", lambda: script)
    monkeypatch.setattr(
        fixture,
        "config",
        partial(
            fixture.config,
            research_materials_enabled=True,
            matched_observations=True,
            counterevidence_guidance=True,
            public_abandon_note=True,
            link_research_notes=True,
            early_code_abandon=True,
            checker_readback=True,
            bounded_subject_diagnostics=True,
        ),
    )
    manager = fixture.make_campaign(tmp_path, monkeypatch, warehouse=warehouse, limit=1, cap=16)
    monkeypatch.setattr(
        manager._experiment_protocol, "run_experiment", lambda **kw: pytest.fail("formal use")
    )
    result = manager.run()
    assert result.completed and result.stop_reason == "research_concluded", result.to_projection()
    assert result.evaluated_rounds == manager._n_experiments == 0 and manager._champion.version == 1
    assert manager._step_history[0].execution_outcome.reason_code == "CODE_RESEARCH_ABANDONED"
    assert script.calls == manager._provider_call_budget.used == (13 if candidates == 1 else 15)
    usage = manager._public_research.service.usage
    assert usage["started_subjects"] == usage["started_checkers"] == 3
    return tmp_path / "campaign"


def test_paired_inquiry_and_public_reason(campaign):
    log = timeline(campaign)
    h, base, draft = (measure(log, n) for n in (1, 5, 7))
    assert [m.receipt for m in (h, base, draft)] == [2, 6, 8]
    assert h.subject == base.subject != draft.subject
    assert h.condition == base.condition == draft.condition
    assert acted(log, log.at(6)) == "revise"
    compare([base, draft], [h.condition])
    with pytest.raises(ValueError, match="condition or snapshot mismatch|missing pair"):
        compare([h, draft], [h.condition, h.condition])
    assert log.at(8).response["reason"] == PRIVATE
    assert log.receipt(log.at(5), h.checker_ref) is None
    assert log.receipt(log.at(5), log.at(4).handoff[2]) == 5
    public_note = log.at(9).response["ref"]
    assert PRIVATE.encode() not in binary(log.public, public_note)
    facts = verify(
        log,
        {"question": fixture.QUESTION},
        "inheritance",
        {
            "ref": public_note,
            "application": {"turn": 12, "field": "content", "quote": REASSESS},
            "action": 13,
        },
    )
    assert facts["origin"] == "previous_session" and facts["received"] == 10


@pytest.mark.parametrize(
    "failure", ["implicit", "approval", "stale", "mixed", "undelivered", "copy", "source", "binding"]
)
def test_u4_no_inferred_match_or_receipt(campaign, tmp_path, failure):
    log = timeline(campaign)
    if failure == "implicit":
        log.at(3).response.pop("handoff_observations")
    elif failure == "approval":
        log.at(3).response["hypothesis"]["hypothesis_text"] = "different"
    elif failure == "stale":
        log.at(7).state["draft_revision"] += 1
    elif failure == "mixed":
        log.at(7).response["seed"] = 17
    elif failure == "undelivered":
        log.delivered.pop((2, measure(log, 5).checker_ref))
        assert measure(log, 5).receipt is None and measure(log, 7).receipt == 8
        return
    elif failure == "copy":
        copy = tmp_path / "research"
        shutil.copytree(log.public, copy)
        log.public = copy
        ref = copy / log.at(4).handoff[2]
        ref.write_bytes(b"X" + ref.read_bytes()[1:])
    elif failure == "source":
        log.at(7).index[log.at(7).response["match_ref"]]["origin_scope"] = "old"
    elif failure == "binding":
        name = log.at(6).public_delta[0]["request_ref"]
        log.at(6).index[name]["source_condition"]["role"] = "draft"
    with pytest.raises(ValueError):
        measure(log, 7)


@pytest.mark.parametrize("field", ["seed", "limits", "input_ref", "public_args", "diagnostics"])
def test_u4_expansion_cannot_change_an_execution(campaign, tmp_path, field):
    log = timeline(campaign)
    copy = tmp_path / "research"
    shutil.copytree(log.public, copy)
    log.public = copy
    folder = copy / "observation-000003"
    request = read(folder, "public_request.json")
    if field == "limits":
        # Change the reservation, the actual invocation and its independent accounting together.
        request["limits"]["cpu_seconds"] += 1
        record = read(folder, "record.json")
        record["requested_limits"]["cpu_seconds"] += 1
        record["usage"]["subject"]["limits"]["cpu_seconds"] += 1
        (folder / "record.json").write_text(json.dumps(record))
        log.at(7).limits["per_action"]["cpu_seconds"] += 1
    elif field == "input_ref":
        # Identical bytes in another visible input still do not identify the chosen order.
        previous = request["input_ref"]
        request["input_ref"] = "other.input"
        log.at(7).index["other.input"] = dict(log.at(7).index[previous], ref="other.input")
        (copy / "other.input").write_bytes(binary(copy, previous))
    elif field == "diagnostics":
        args = read(folder, "input/request.json")
        del args["subject_output_bytes"]
        (folder / "input/request.json").write_text(json.dumps(args))
    else:
        args = read(folder, "input/request.json")
        request[field] = 18 if field == "seed" else {"time_limit_sec": 0.02}
        args[field] = request[field]
        (folder / "input/request.json").write_text(json.dumps(args))
    expanded = json.dumps(request).encode()
    (folder / "public_request.json").write_bytes(expanded)
    log.at(8).index[log.at(8).public_delta[0]["request_ref"]]["bytes"] = len(expanded)
    with pytest.raises(ValueError, match="changed matched conditions"):
        measure(log, 7)


def test_u4_tree_and_registry_must_be_exact(campaign):
    log = timeline(campaign)
    base, draft = (measure(log, n) for n in (5, 7))
    with pytest.raises(ValueError, match="draft differs"):
        compare([base, replace(draft, subject=base.subject)], [base.condition])
    if "registry.yaml" not in base.subject:
        return
    # Disallow even unknown extra fields and new whitespace in the synchronized output.
    registry = draft.subject["registry.yaml"]
    for changed in (registry.replace(b"0.15", b"0.25"), registry + b"\n", registry + b"extra: 1\n"):
        assert changed != registry
        bad = replace(draft, subject=draft.subject | {"registry.yaml": changed})
        with pytest.raises(ValueError, match="draft differs"):
            compare([base, bad], [base.condition])


def test_u4_authorized_defaults(campaign):
    log = timeline(campaign)
    final = log.at(3)
    offered = final.response["hypothesis"]
    del offered["predicted_direction"]
    assert measure(log, 5).role == "base"
    assert acted(log, final) == "finalize_hypothesis"


def test_u4_real_candidate_slot(tmp_path, monkeypatch):
    log = timeline(_inquiry(tmp_path, monkeypatch, warehouse=False, candidates=2))
    final = log.at(5)
    assert measure(log, 7).role == "base"
    final.response["slot"] = 1
    with pytest.raises(ValueError, match="missing approved H handoff"):
        measure(log, 7)


def test_u4_changed_base_even_if_the_same_change_was_applied_to_draft(campaign, tmp_path):
    log = timeline(campaign)
    copy = tmp_path / "research"
    shutil.copytree(log.public, copy)
    log.public = copy
    target = log.at(5).approved["target_file"]
    for n in (2, 3):
        subject = copy / f"observation-{n:06d}" / "subject" / target
        subject.write_bytes(subject.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="changed matched source"):
        measure(log, 7)


def test_u4_negative_reference_preserves_conditions_but_not_success(campaign, monkeypatch):
    from tools import p6_loop_evidence as evidence

    log = timeline(campaign)

    def negative(root, name):
        payload = read(root, name)
        if name == "checker.result" and root.name == "observation-000001":
            return dict(payload, feasibility="fail", recomputed_objective=None)
        return payload

    monkeypatch.setattr(evidence, "read", negative)
    assert measure(log, 7).role == "draft"
    with pytest.raises(ValueError, match="checker mismatch"):
        measure(log, 1)
