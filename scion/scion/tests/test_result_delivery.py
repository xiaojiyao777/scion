"""D1–D8. Scripted H/C turns and real isolated public runs only."""

import base64
import json
import random
import zlib
from dataclasses import asdict, replace

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.config import PublicResearchStop, normalize_public_research
from scion.observation.material_prompt import HEADER
from scion.observation.source import ObservationError
from scion.observation.wire import _encode, _encode_subject
from scion.proposal.bounded_research import BoundedResearchBudget, bounded_json
from scion.proposal.code_research_session import bind_code_research_turn_tool
from scion.proposal.engine.exceptions import ProposalValidationError
from scion.proposal.hypothesis_research_session import (
    bind_hypothesis_research_turn_tool,
)
from scion.tests.test_development_test_materials import ABANDON, REVISE, TEST, session
from scion.tests.test_observation_execution import (
    CHECK,
    RUN,
    budget,
    custom_source,
    service,
    simple_cvrp,
)
from scion.tests.test_observation_execution import (
    observe as run_subject,
)
from scion.tests.test_public_research_sessions import (
    config,
    ctests,
    htests,
    hypothesis,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller

OPTIONS = ("bounded_subject_diagnostics", "checker_readback", "script_readback")
SCRIPT = {
    "action": "write_research",
    "kind": "script",
    "content": "# µ漢字\nprint('private')\n",
    "read_script": True,
}


def rendered(snapshot):
    user = json.loads(snapshot.user_prompt.split(HEADER)[-1])
    assert user["public_observation"] == snapshot.structured_context["public_observation"]
    return user["public_observation"]["tool_results"]


def turn(phase="hypothesis"):
    if phase == "code":
        return replace(
            ctests._snapshot(), provider_tool=bind_code_research_turn_tool(CodeResearchLimits())
        )
    h = htests._snapshot()
    return replace(h, provider_tool=bind_hypothesis_research_turn_tool(h.provider_tool))


def fields(snapshot):
    return {name for s in snapshot.provider_tool["input_schema"]["oneOf"] for name in s["properties"]}


def results_budget(**changes):
    return BoundedResearchBudget(CodeResearchLimits(**changes), label="test", provider_cap=4)


@pytest.mark.parametrize("option", OPTIONS)
def test_d1_options_validate_old_configs_and_require_observation(option):
    original = asdict(config())
    for key in OPTIONS:
        original.pop(key)
    assert not getattr(normalize_public_research(original), option)
    assert getattr(normalize_public_research(original | {option: True}), option)
    for bad in (1, "false", None, []):
        with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
            normalize_public_research(original | {option: bad})
    with pytest.raises(PublicResearchStop, match="OBS_CONFIG_INVALID"):
        normalize_public_research(
            original
            | {
                option: True,
                "public_observation_enabled": False,
                "research_materials_enabled": True,
            }
        )


@pytest.mark.parametrize("phase", ["hypothesis", "code"])
@pytest.mark.parametrize("checker,script", [(False, False), (True, False), (False, True), (True, True)])
def test_d1_options_visible_only_on_open_eligible_tool_branches(tmp_path, phase, checker, script):
    ctrl = make_controller(
        tmp_path,
        checker_readback=checker,
        script_readback=script,
        read_research_set=True,
        link_research_notes=True,
    )
    owner = opened(ctrl, phase)
    original = turn(phase)
    before = owner.augment(original)
    for flag, enabled in (("read_checker", checker), ("read_script", script)):
        assert (flag in fields(before)) == (flag in before.user_prompt) == enabled
        assert flag not in str(before.system_blocks)
    for shape in before.provider_tool["input_schema"]["oneOf"]:
        props = shape["properties"]
        if "read_checker" in props:
            assert props["mode"]["enum"] == ["subject_run"]
        if "read_script" in props:
            assert props["kind"]["enum"] == ["script"]
    final = owner.augment(original, actions=False)
    assert final.provider_tool == original.provider_tool
    assert rendered(before) == []
    invalid = [
        observe(owner, read_checker=1),
        observe(owner, read_checker="observation-000001/checker.result"),
        observe(owner, read_checker=True, ref="other"),
        observe(owner, read_checker=True, mode="analysis"),
        SCRIPT | {"read_script": 1},
        SCRIPT | {"kind": "note"},
        SCRIPT | {"kind": "input"},
    ]
    if not checker:
        invalid.append(observe(owner, read_checker=False))
    if not script:
        invalid.append(SCRIPT)
    for request in invalid:
        assert owner.execute(request)["reason_code"] == "REQUEST_INVALID"
    assert ctrl.service.session_actions == len(invalid)
    assert ctrl.service.usage["started_subjects"] == 0 and not owner.own_refs


def test_d3_exact_fit_for_solution_and_zero_byte_omission_notice():
    value = {
        "solution": {"rows": ["α"]},
        "diagnostics": {"raw": random.Random(1).randbytes(8000).hex()},
    }
    total = len(_encode(value["diagnostics"]))
    notice = {
        "encoding": "base64",
        "total_bytes": total,
        "included_bytes": 0,
        "complete": False,
        "data": "",
        "missing_range": [0, total],
    }
    minimum = _encode({**value, "diagnostics": {"transport": notice}})
    assert _encode_subject(value, len(minimum)) == minimum
    assert _encode_subject(value, len(minimum) - 1) == _encode(value)
    for room in (4, 12, 16, 20, 136, 140):
        raw = _encode_subject(value, len(minimum) + room)
        assert len(raw) <= len(minimum) + room
        t = json.loads(raw)["diagnostics"]["transport"]
        assert t["included_bytes"] > 0 and t["missing_range"] == [t["included_bytes"], total]


@pytest.mark.parametrize("random_data", [False, True])
def test_d3_diagnostics_are_exact_or_have_an_explicit_missing_range(random_data):
    diagnostics = {"events": ["🙂" * 7000]}
    if random_data:
        diagnostics["events"] = [random.Random(1).randbytes(9000).hex()]
    original = _encode(diagnostics)
    payload = {"solution": {"rows": ["α"]}, "diagnostics": diagnostics, "outcome": "returned"}
    assert _encode_subject(payload, len(_encode(payload))) == _encode(payload)
    assert _encode_subject(payload, 1) == _encode(payload)
    raw = _encode_subject(payload, 1024)
    assert len(raw) <= 1024
    result = json.loads(raw)
    t = result.pop("diagnostics")["transport"]
    assert result == {"solution": payload["solution"], "outcome": "returned"}
    assert t["total_bytes"] == len(original)
    body = base64.b64decode(t["data"], validate=True)
    if random_data:
        assert not t["complete"] and t["encoding"] == "base64"
        assert 0 < t["included_bytes"] < len(original)
        assert t["missing_range"] == [len(body), len(original)]
        assert body == original[: t["included_bytes"]]
    else:
        assert t["complete"] and t["encoding"] == "zlib+base64"
        assert t["included_bytes"] == t["total_bytes"] and zlib.decompress(body) == original


@pytest.mark.parametrize("failure", ["tiny", "noise", "none"])
def test_d3_real_limits_still_apply_and_invalid_subject_never_uses_checker(tmp_path, failure):
    src = custom_source(
        tmp_path,
        """def solve(instance, rng, limit, context):
    context._audit["extra"] = "a" * 100000
    """
        + {
            "tiny": "return context.make_solution([[1,2]])",
            "noise": "print('x' * 10000, flush=True)\n    return context.make_solution([[1,2]])",
            "none": "return None",
        }[failure]
        + "\n",
    )
    svc = service(tmp_path, bounded_subject_diagnostics=True)
    maximum = 42 if failure == "tiny" else 4096
    result = run_subject(
        svc,
        source=src,
        value=simple_cvrp(),
        limits=replace(RUN, output_bytes=CHECK.output_bytes + maximum),
    )
    assert svc.usage["started_subjects"] == 1 and svc.usage["started_checkers"] == 0
    if failure == "none":
        assert result["reason_code"] == "SUBJECT_ERROR"
        assert result["payload"]["solution"] is None
    else:
        assert result["reason_code"] == "OUTPUT_LIMIT" and result["capture"] == "partial"
        assert (
            sum((svc.materials.root / ref).stat().st_size for ref in result["output_refs"]) == maximum
        )


@pytest.mark.parametrize("warehouse", [False, True])
def test_d2_d4_h_page_matches_separate_checker_and_is_not_part_of_handoff(tmp_path, warehouse):
    ctrl = make_controller(
        tmp_path,
        warehouse=warehouse,
        materials=False,
        bounded_subject_diagnostics=True,
        checker_readback=True,
    )
    h = opened(ctrl)
    args = {"time_limit_sec": 0.05}
    if warehouse:
        args["max_iterations"] = 2
    request = observe(h, read_checker=True, public_args=args)
    request["limits"]["output_bytes"] = 131072
    first = h.augment(turn())
    result = h.execute(request)
    b = results_budget()
    h.record_result(b, result)
    snapshot = h.augment(turn())
    view, page = rendered(snapshot)
    root = ctrl.service.materials.root
    raw = (root / page["ref"]).read_bytes()
    assert raw == page["text"].encode() == base64.b64decode(page["data"], validate=True)
    assert page["complete"] and page["via"] == "read_checker"
    assert page["ref"] in view["output_refs"] and page["ref"].endswith("/checker.result")
    assert json.loads(raw)["feasibility"] == "pass"
    assert view == {"action": "observe", "ok": True, **json.loads((root / view["ref"]).read_bytes())}
    assert b.tool_chars == sum(len(bounded_json(row)) for row in (view, page))
    assert ctrl.service.session_actions == 2 and not rendered(first)
    assert page["data"] not in str(snapshot.system_blocks)
    assert "recomputed_objective" not in str(snapshot.system_blocks)
    handoff = h.freeze_handoff(hypothesis(), [view["ref"]])
    c = opened(ctrl, "code", handoff=handoff)
    ref = c.handoff_entries[0]["ref"]
    copy = c.execute({"action": "read_research", "ref": ref, "offset": 0, "length": 4096})
    assert b"recomputed_objective" not in base64.b64decode(copy["data"])
    assert (
        c.execute({"action": "read_research", "ref": page["ref"], "offset": 0, "length": 100})[
            "reason_code"
        ]
        == "REF_NOT_VISIBLE"
    )
    assert c.execute(observe(c, "current", read_checker=True))["reason_code"] == "REQUEST_INVALID"


@pytest.mark.parametrize(
    "mutate", ["revision", "phase", "visibility", "scope", "missing", "alias", "changed"]
)
def test_d6_wrong_revision_role_or_missing_page_does_not_rewrite_primary(tmp_path, monkeypatch, mutate):
    ctrl = make_controller(tmp_path, materials=False, checker_readback=True)
    c = opened(ctrl, "code")
    primary = c.persist_index

    def corrupt():
        primary()
        entry = next(e for e in c.entries if e["ref"].endswith("checker.result"))
        path = ctrl.service.materials.root / entry["ref"]
        if mutate == "revision":
            entry["source_condition"]["draft_revision"] = 99
        if mutate == "phase":
            entry["phase"] = "hypothesis"
        if mutate == "scope":
            entry["origin_scope"] = "import-1"
        if mutate == "visibility":
            c.own_refs.remove(entry["ref"])
        if mutate == "missing":
            path.unlink()
        if mutate == "alias":
            (path.parent / "alias").hardlink_to(path)
        if mutate == "changed":
            path.write_bytes(b"0" * path.stat().st_size)

    monkeypatch.setattr(c, "persist_index", corrupt)
    result = c.execute(observe(c, read_checker=True))
    assert result["ok"] and result["execution"] == "completed" and result["data"] == "valid"
    page = result["readback"]
    assert not page["ok"] and page["reason_code"] in {"REF_NOT_VISIBLE", "MATERIAL_UNAVAILABLE"}
    assert "data" not in page and ctrl.service.session_actions == 2


def test_d6_small_read_budget_and_final_turn(tmp_path):
    ctrl = make_controller(
        tmp_path, materials=False, checker_readback=True, limits=budget(max_read_bytes=11)
    )
    c = opened(ctrl, "code")
    runner, client = session(c, [observe(c, read_checker=True), ABANDON])
    assert isinstance(runner.run(ctests._snapshot()), ctests.CodeResearchAbandon)
    assert len(client.snapshots) == 2
    page = rendered(client.snapshots[-1])[-1]
    assert page["next_offset"] == 11 and "text" not in page and not page["complete"]
    assert client.snapshots[-1].provider_tool["name"] == "finalize_code_research"


def test_d6_d7_script_only_chosen_new_version_and_real_read_accounting(tmp_path):
    ctrl = make_controller(tmp_path, script_readback=True)
    h = opened(ctrl)
    old = h.execute(SCRIPT | {"content": "old", "read_script": False})
    assert "readback" not in old
    result = h.execute(SCRIPT | {"supersedes_ref": old["ref"]})
    b = results_budget()
    h.record_result(b, result)
    first, page = rendered(h.augment(turn()))
    assert page["via"] == "read_script" and "text" not in page
    assert page["ref"] == first["ref"] != old["ref"]
    assert base64.b64decode(page["data"]) == SCRIPT["content"].encode()
    assert ctrl.service.session_actions == 3 and ctrl.service.usage["started_analyses"] == 0
    text = "漢" * 3000
    large = h.execute(SCRIPT | {"content": text})["readback"]
    assert not large["complete"] and large["next_offset"] == 4096
    assert base64.b64decode(large["data"]) == text.encode()[:4096]
    for opts in ({"max_tool_result_chars": 1000}, {"max_transcript_chars": 1000}):
        with pytest.raises(ProposalValidationError):
            h.record_result(
                results_budget(**opts), {"action": "write_research", "ok": True, "readback": large}
            )


@pytest.mark.parametrize(
    "error,reason",
    [
        (OSError(), "PERSISTENCE_ERROR"),
        (KeyboardInterrupt(), "USER_INTERRUPTED"),
        (ObservationError("GLOBAL_RESEARCH_LIMIT"), "GLOBAL_RESEARCH_LIMIT"),
        (ObservationError("ISOLATION_UNAVAILABLE"), "ISOLATION_UNAVAILABLE"),
    ],
)
def test_d7_failed_read_does_not_remove_original_or_reset_usage(tmp_path, monkeypatch, error, reason):
    ctrl = make_controller(tmp_path, script_readback=True)
    h = opened(ctrl)

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(ctrl.service, "read_material", fail)
    with pytest.raises(PublicResearchStop, match=reason):
        h.execute(SCRIPT)
    assert ctrl.service.session_actions == 2
    assert (ctrl.service.materials.root / next(iter(h.own_refs))).read_text() == SCRIPT["content"]


def test_d7_local_read_limit_preserves_observation(tmp_path):
    ctrl = make_controller(tmp_path, checker_readback=True, limits=budget(max_actions_per_session=1))
    c = opened(ctrl, "code")
    with pytest.raises(PublicResearchStop, match="PROPOSAL_LOCAL_LIMIT"):
        c.execute(observe(c, read_checker=True))
    assert ctrl.service.usage["started_subjects"] == ctrl.service.usage["started_checkers"] == 1
    assert (ctrl.service.materials.root / "observation-000001/checker.result").is_file()


@pytest.mark.parametrize("veto", [False, True])
def test_d8_positive_readback_cannot_clear_veto_or_delay_ready(tmp_path, veto):
    c = opened(make_controller(tmp_path, materials=False, checker_readback=True), "code")
    runner, client = session(
        c, [REVISE, TEST, observe(c, read_checker=True), {"action": "ready"}, ABANDON]
    )
    if not veto:
        runner._test_patch = ctests._passing_development_test
    result = runner.run(ctests._snapshot())
    assert rendered(client.snapshots[3])[-1]["via"] == "read_checker"
    if veto:
        assert isinstance(result, ctests.CodeResearchAbandon) and runner.provider_calls_used == 5
        assert "latest_draft_falsifier_failed" in str(client.snapshots[-1].system_blocks)
    else:
        assert isinstance(result, ctests.PatchProposal) and runner.provider_calls_used == 4


def test_d6_script_replaced_before_read_or_alias_is_not_leaked(tmp_path, monkeypatch):
    h = opened(make_controller(tmp_path, script_readback=True))
    persist = h.persist_index

    def change_file():
        persist()
        ref = next(iter(h.own_refs))
        (h.service.materials.root / ref).write_bytes(b"z" * len(SCRIPT["content"].encode()))

    monkeypatch.setattr(h, "persist_index", change_file)
    result = h.execute(SCRIPT)
    assert result["ok"] and result["readback"] == {
        "action": "read_research",
        "ok": False,
        "reason_code": "MATERIAL_UNAVAILABLE",
        "via": "read_script",
    }


def test_d7_missing_request_cannot_cross_into_a_fresh_session(tmp_path):
    from scion.core.resource_envelope import (
        ProviderCallBudget,
        ProviderCallCapExhausted,
    )

    ctrl = make_controller(tmp_path, script_readback=True, materials=False)
    c = opened(ctrl, "code")
    runner, client = ctests._run([SCRIPT, ABANDON], budget=ProviderCallBudget(1))
    runner._observation = c
    with pytest.raises(ProviderCallCapExhausted):
        runner.run(ctests._snapshot())
    assert len(client.calls) == 1 and ctrl.service.session_actions == 2
    assert "read_script=true" in client.calls[0]["prompt"]
    assert c.results[-1]["data"] not in client.calls[0]["prompt"]
    fresh = opened(ctrl)
    assert not rendered(fresh.augment(turn()))
    assert c.results[0]["ref"] not in fresh.visible


@pytest.mark.parametrize("status", ["counterexample", "not_evaluated", "invalid_json", "error"])
def test_d3_counterexamples_keep_null_and_failed_checker_cannot_supply_a_page(tmp_path, status):
    from scion.observation.sandbox import ObservationSandbox

    ctrl = make_controller(tmp_path, materials=False, checker_readback=True)
    h = opened(ctrl)

    class Fault(ObservationSandbox):
        def run(self, **kwargs):
            if kwargs["mode"] == "checker":
                module = kwargs["runtime"] / "scion/problems/cvrp/public_checker.py"
                module.write_text(
                    {
                        "counterexample": """from scion.observation.wire import emit
emit({"schema_version":1, "consistency":"pass", "feasibility":"fail",
      "recomputed_objective":{"total_distance":15}, "reason_codes":["FAILED"]})
""",
                        "not_evaluated": """from scion.observation.wire import emit
emit({"schema_version":1, "consistency":"fail", "feasibility":"not_evaluated",
      "recomputed_objective":None, "reason_codes":["INVALID"]})
""",
                        "invalid_json": "print('no result')",
                        "error": "raise RuntimeError('stopped')",
                    }[status]
                )
            return super().run(**kwargs)

    ctrl.service.sandbox = Fault()
    result = h.execute(observe(h, read_checker=True))
    if status in {"counterexample", "not_evaluated"}:
        check = json.loads(result["readback"]["text"])
        assert check["feasibility"] == ("fail" if status == "counterexample" else "not_evaluated")
        assert (check["recomputed_objective"] is None) == (status == "not_evaluated")
        assert ctrl.service.session_actions == 2
    else:
        assert result["reason_code"] in {"DATA_INVALID", "CHECKER_ERROR"}
        assert "readback" not in result and ctrl.service.session_actions == 1


@pytest.mark.parametrize("resource", ["cpu_seconds", "wall_seconds"])
def test_d7_read_work_can_exhaust_shared_budget_before_result_delivery(tmp_path, monkeypatch, resource):
    h = opened(make_controller(tmp_path, script_readback=True))
    original = h.service.read_material

    def consume(*args, **kwargs):
        page = original(*args, **kwargs)
        h.service.usage[resource] = getattr(h.service.budget, f"total_{resource}")
        return page

    monkeypatch.setattr(h.service, "read_material", consume)
    with pytest.raises(PublicResearchStop, match="GLOBAL_RESEARCH_LIMIT") as stop:
        h.execute(SCRIPT)
    assert stop.value.record.outcome.value == "resource_exhausted"
    assert h.service.stopped and h.service.session_actions == 2
    assert not h.results
    assert (h.service.materials.root / next(iter(h.own_refs))).read_text() == SCRIPT["content"]
