"""M16. Scripted public H/C materials, native H turns and real isolated solvers."""

import json
from base64 import b64decode

import pytest
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.material_prompt import HEADER
from scion.proposal.hypothesis_research_session import HypothesisResearchSession
from scion.tests.test_public_research_sessions import (
    htests,
    hypothesis,
    note,
    observe,
    opened,
)
from scion.tests.test_research_continuity import make_controller
from scion.tests.test_research_investigation import HScript, context


def request(*refs):
    return {
        "action": "read_research",
        "pages": [{"ref": ref, "offset": 0, "length": 4096} for ref in refs],
    }


def received(snapshot):
    data = json.loads(snapshot.user_prompt.rpartition(HEADER)[2])
    assert (
        data["public_observation"] == snapshot.structured_context["public_observation"]
    )
    return data["public_observation"]["tool_results"][-1]


def contents(result):
    assert result["ok"] and all(page["complete"] for page in result["pages"])
    return [b64decode(page["data"], validate=True) for page in result["pages"]]


def original(entries, ref):
    (entry,) = [e for e in entries if e.get("origin_ref") == ref]
    return entry


@pytest.mark.parametrize("warehouse", [False, True], ids=["cvrp", "warehouse"])
def test_public_h_closes_then_followup_compares_inputs_and_records_limits(
    tmp_path, warehouse
):
    options = {
        "warehouse": warehouse,
        "read_research_set": True,
        "checker_readback": True,
        "script_readback": True,
        "bounded_subject_diagnostics": True,
        "group_source_rows": True,
        "link_research_notes": True,
    }
    ctrl = make_controller(tmp_path / "one", **options)
    first = opened(ctrl)
    base = observe(first)
    if warehouse:
        base["public_args"]["max_iterations"] = 2
    result = first.execute(base)
    assert result["data"] == "valid", result
    initial = note(
        first,
        "Would the objective survive a change to this input?",
        evidence_refs=[result["ref"], base["input_ref"]],
    )
    handoff = first.freeze_handoff(hypothesis(), [])
    first.close()
    c = opened(ctrl, "code", handoff=handoff)
    constraint = note(c, "The changed input has not been measured.")
    c.close()
    h = opened(ctrl)
    h.research_context = context
    history = original(h.entries, initial["ref"])
    old_c = original(h.entries, constraint["ref"])
    old_observation, old_input = history["dependencies"]
    dependencies = [h._entry(ref) for ref in h._entry(old_observation)["dependencies"]]
    assert old_input in h._entry(old_observation)["dependencies"]
    assert any(e["kind"] == "source" for e in dependencies)
    old_request = original(dependencies, result["request_ref"])["ref"]
    (checker_ref,) = [r for r in result["output_refs"] if r.endswith("/checker.result")]
    old_checker = original(dependencies, checker_ref)["ref"]
    fixture = base["input_ref"]
    assert old_input != fixture and h._entry(old_input)["origin_ref"] == fixture
    old_measurements = []

    def variant(snapshot):
        claim, limit, state, raw_req, checked, previous, current = contents(
            received(snapshot)
        )
        assert claim.startswith(b"Would") and limit.startswith(b"The changed")
        assert json.loads(raw_req) == base
        assert {"action": "observe", "ok": True, **json.loads(state)} == result
        assert previous == current
        old_measurements.append(json.loads(checked)["recomputed_objective"])
        new = json.loads(current)
        if warehouse:
            new["orders"][0]["spu_list"][0]["quantity"] = 24
        else:
            new["nodes"][1]["x"] = 12.0
        return {"action": "write_research", "kind": "input", "content": json.dumps(new)}

    def run_variant(snapshot):
        return dict(base, input_ref=received(snapshot)["ref"], read_checker=True)

    def read_measurement(snapshot):
        page = received(snapshot)
        assert page["via"] == "read_checker" and page["complete"]
        observed = snapshot.structured_context["public_observation"]["tool_results"][-2]
        assert observed["data"] == "valid", observed
        (checker,) = [
            r for r in observed["output_refs"] if r.endswith("/checker.result")
        ]
        assert checker == page["ref"]
        return request(observed["request_ref"], observed["ref"], checker)

    def qualify(snapshot):
        raw_request, state, checked = map(json.loads, contents(received(snapshot)))
        inline = snapshot.structured_context["public_observation"]["tool_results"][-2]
        assert inline["data"] == received(snapshot)["pages"][2]["data"]
        assert state["data"] == "valid" and checked["feasibility"] == "pass"
        assert raw_request == dict(
            base, input_ref=raw_request["input_ref"], read_checker=True
        )
        assert raw_request["input_ref"] != fixture
        measured = checked["recomputed_objective"]
        return {
            "action": "write_research",
            "kind": "note",
            "content": f"Original {old_measurements[0]}, variant {measured}. Only these two inputs were checked.",
            "supersedes_ref": history["ref"],
            "evidence_refs": [old_c["ref"], old_observation, state["ref"]],
        }

    def stop(snapshot):
        return {
            "action": "conclude_research",
            "reason": "The comparison is limited to these inputs.",
            "note_refs": [received(snapshot)["ref"]],
        }

    script = HScript(
        [
            request(
                history["ref"],
                old_c["ref"],
                old_observation,
                old_request,
                old_checker,
                old_input,
                fixture,
            ),
            variant,
            run_variant,
            read_measurement,
            qualify,
            stop,
        ]
    )
    runner = HypothesisResearchSession(
        script, CodeResearchLimits(max_turns=6), observation_session=h
    )
    conclusion = runner.run(htests._snapshot())
    assert conclusion == h.conclusion and len(script.snapshots) == 6
    h.close()
    assert ctrl.failure_reason is None
    assert (
        ctrl.service.usage["started_subjects"]
        == ctrl.service.usage["started_checkers"]
        == 2
    )
    index = ctrl.continuity.root / "index.json"
    saved = index.read_bytes()
    imported = make_controller(
        tmp_path / "two", imports=[ctrl.continuity.root], **options
    )
    fresh = opened(imported)
    (revision,) = original(fresh.entries, conclusion.ref)["dependencies"]
    entry = fresh._entry(revision)
    earlier = entry["supersedes_ref"]
    prior, updated = entry["dependencies"][1:]
    assert fresh._entry(earlier)["dependencies"][0] == prior != updated
    assert all(
        fresh._entry(ref)["origin_scope"].startswith("import-000001/")
        for ref in [revision, earlier, prior, updated]
    )
    old, new, first_state, second_state = contents(
        fresh.execute(request(earlier, revision, prior, updated))
    )
    assert old.startswith(b"Would") and new.startswith(b"Original")
    assert json.loads(first_state)["ref"] != json.loads(second_state)["ref"]
    assert (
        saved == index.read_bytes() and imported.service.usage["started_subjects"] == 0
    )
    fresh.close()
