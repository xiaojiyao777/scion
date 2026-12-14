"""P6 D1–D3. Only authorized aggregates are observable, even on refusal."""

import base64
import json
from dataclasses import replace

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.config import PublicResearchStop
from scion.observation.material_prompt import HEADER
from scion.proposal.bounded_research import BoundedResearchBudget
from scion.tests.test_public_research_sessions import (
    controller,
    ctests,
    htests,
    note,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import CONCLUDE, hsession


def analysis(session, *refs):
    script = session.execute(
        {
            "action": "write_research",
            "kind": "script",
            "content": "from scion.observation.wire import read_request, emit\nemit(len(read_request()['instance']))\n",
        }
    )
    return {
        "action": "observe",
        "mode": "analysis",
        "input_refs": list(refs),
        "script_ref": script["ref"],
        "limits": observe(session)["limits"],
    }


def size_error(measure, size, maximum):
    return {
        "action": "observe",
        "mode": "analysis",
        "execution": "not_started",
        "ok": False,
        "reason_code": "INPUT_INVALID",
        "limit_violations": {measure: {"requested": size, "maximum": maximum}},
    }


def encoded(**files):
    return len(
        json.dumps(
            {
                ref: {"encoding": "base64", "data": base64.b64encode(data).decode()}
                for ref, data in files.items()
            }
        ).encode()
    )


def test_raw_single_aggregate_and_repeated_keys(tmp_path, monkeypatch):
    h = opened(controller(tmp_path))
    svc = h.service
    a, b = note(h, "a" * 100)["ref"], note(h, "b" * 100)["ref"]
    c = note(h, "c" * 201)["ref"]
    req = analysis(h, a, b)
    svc.budget = replace(svc.budget, max_input_bytes=200)
    full = encoded(**{a: b"a" * 100, b: b"b" * 100})
    # Exactly at the raw limit, the actual second check decides.
    assert h.execute(req) == size_error("encoded_input_bytes", full, 200)
    assert h.execute({**req, "input_refs": [a, a]})["execution"] == "completed"
    svc.budget = replace(svc.budget, max_input_bytes=199)
    original = type(tmp_path).open

    def forbid_body(path, *args, **kwargs):
        assert path.name not in {a.split("/")[-1], b.split("/")[-1], c.split("/")[-1]}
        return original(path, *args, **kwargs)

    monkeypatch.setattr(type(tmp_path), "open", forbid_body)
    for refs, total in (([a, a], 200), ([a, b], 200), ([c], 201), ([c, a, c], 502)):
        assert h.execute({**req, "input_refs": refs}) == size_error("raw_input_bytes", total, 199)
    assert svc.usage["started_analyses"] == 1


def test_full_key_cost_and_encoded_boundary(tmp_path):
    h = opened(controller(tmp_path))
    data = "测" * 120
    short = note(h, data)["ref"]
    long = short + "x"
    (h.service.materials.root / long).write_text(data)
    h._add(long, "note")
    req = analysis(h, short)
    limit = encoded(**{short: data.encode()})
    h.service.budget = replace(h.service.budget, max_input_bytes=limit)
    assert h.execute(req)["execution"] == "completed"
    assert h.execute({**req, "input_refs": [long]}) == size_error(
        "encoded_input_bytes", limit + 1, limit
    )
    assert h.service.usage["started_analyses"] == 1


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "problem", ["invisible", "missing", "unavailable", "symlink", "alias", "malformed"]
)
def test_no_size_disclosure_on_partial_visibility(tmp_path, problem, reverse):
    h = opened(controller(tmp_path))
    big = note(h, "b" * 400)["ref"]
    ref = note(h, "unavailable-content")["ref"]
    path = h.service.materials.root / ref
    reason = "REF_NOT_VISIBLE"
    if problem == "invisible":
        h.entries.pop()
    elif problem == "unavailable":
        h.entries[-1]["availability"] = "unavailable"
        reason = "MATERIAL_UNAVAILABLE"
    elif problem == "missing":
        path.unlink()
    elif problem == "alias":
        (tmp_path / "alias").hardlink_to(path)
    elif problem == "symlink":
        path.unlink()
        path.symlink_to(h.service.materials.root / big)
    else:
        ref = []
    req = analysis(h, *([ref, big] if reverse else [big, ref]))
    h.service.budget = replace(h.service.budget, max_input_bytes=300)
    assert h.execute(req) == {"action": "observe", "ok": False, "reason_code": reason}
    assert h.service.usage["started_analyses"] == 0


def test_unrelated_errors_and_resource_precedence(tmp_path):
    h = opened(controller(tmp_path))
    ref = note(h, "x" * 400)["ref"]
    req = analysis(h, ref)
    svc = h.service
    svc.budget = replace(svc.budget, max_json_depth=1)
    generic = {"action": "observe", "ok": False, "reason_code": "INPUT_INVALID"}
    assert h.execute(req) == generic
    svc.budget = replace(svc.budget, max_json_depth=30, max_collection_items=2)
    assert h.execute(req) == generic
    assert h.execute({**req, "input_refs": [ref] * 3})["reason_code"] == "REQUEST_INVALID"
    svc.budget = replace(svc.budget, max_collection_items=20, max_input_bytes=451)
    script = svc.materials.root / req["script_ref"]
    script.write_bytes(b"\xff")
    assert h.execute(req) == generic
    script.write_bytes(b" " * 452)
    assert h.execute(req) == generic
    script.write_bytes(b"pass")
    reserved = h.execute({**req, "limits": {**req["limits"], "wall_seconds": 0.1}})
    assert reserved["reason_code"] == "LIMIT_NOT_AVAILABLE"
    assert set(reserved["limit_violations"]) == {"wall_seconds"}
    svc.usage["started_analyses"] = svc.budget.max_analysis_runs
    with pytest.raises(PublicResearchStop, match="GLOBAL_RESEARCH_LIMIT"):
        h.execute(req)


def test_h_deliberate_recovery_through_real_analysis(tmp_path):
    data = b"z" * 30000
    h, runner, client = hsession(tmp_path, [None, None, CONCLUDE])
    a, b = note(h, data.decode())["ref"], note(h, data.decode())["ref"]
    req = analysis(h, a, b)
    actions = h.service.session_actions
    before = dict(h.service.usage)
    expected = size_error("encoded_input_bytes", encoded(**{a: data, b: data}), 65536)

    def recover(snapshot):
        assert h.service.session_actions == actions + 1
        assert h.service.usage["wall_seconds"] > before["wall_seconds"]
        assert h.service.usage["cpu_seconds"] > before["cpu_seconds"]
        assert not list(h.service.materials.root.glob("observation-*"))
        view = snapshot.structured_context["public_observation"]
        assert view["tool_results"] == [expected]
        assert all(view["usage"][f"started_{k}"] == 0 for k in ("subjects", "analyses", "checkers"))
        assert "encoded_input_bytes" not in json.dumps(snapshot.system_blocks)
        assert (
            "raw_input_bytes" in snapshot.user_prompt
            and "encoded_input_bytes" in snapshot.user_prompt
        )
        return {**req, "input_refs": [b]}

    client.actions[:2] = [req, recover]
    assert runner.run(htests._snapshot()) == h.conclusion
    views = [s.structured_context["public_observation"] for s in client.snapshots]
    assert views[0]["tool_results"] == [] and views[1]["tool_results"] == [expected]
    assert views[2]["tool_results"][0] == expected
    assert views[2]["tool_results"][-1]["execution"] == "completed"
    assert h.service.usage["started_analyses"] == 1


def test_code_only_sees_own_bytes_and_o_off_has_no_new_guidance(tmp_path):
    ctrl = controller(tmp_path)
    h = opened(ctrl)
    hidden = note(h, "not handed off")["ref"]
    c = opened(ctrl, "code")
    data = note(c, "c" * 50000)["ref"]
    req = analysis(c, data, data)
    assert c.execute({**req, "input_refs": [data, data, hidden]}) == {
        "action": "observe",
        "ok": False,
        "reason_code": "REF_NOT_VISIBLE",
    }
    result = c.execute(req)
    assert result == size_error("raw_input_bytes", 100000, 65536)
    budget = BoundedResearchBudget(CodeResearchLimits(), label="code", provider_cap=1)
    c.record_result(budget, result)
    assert budget.results == [
        {"action": "observe", "ok": False, "result_available_in": "public_observation"}
    ]
    snap = c.augment(ctests._snapshot(), actions=False)
    assert snap.structured_context["public_observation"]["tool_results"] == [result]
    rendered = json.loads(snap.user_prompt.rpartition(HEADER)[2])
    assert rendered["public_observation"]["tool_results"] == [result]
    assert "raw_input_bytes" not in json.dumps(snap.system_blocks)
    inactive = opened(make_controller(tmp_path / "off", observation=False))
    assert "raw_input_bytes" not in inactive.augment(htests._snapshot(), actions=False).user_prompt
    assert inactive.execute(req)["reason_code"] == "REQUEST_INVALID"
