"""L12. Scripted campaign with native requests. No calls to a model."""

import json
from base64 import b64decode
from dataclasses import asdict

import pytest
from scion.observation.material_prompt import HEADER
from scion.tests import test_research_investigation as fixtures
from scion.tests.test_observation_execution import CHECK, RUN
from scion.tests.test_research_continuity import make_controller, opened
from tools.p6_loop_evidence import binary, read, require, same, tree

AUDIT = "This audit-only reason was not published as a research note."
NOTE = (
    "The handed-off reference run used seed 17. Its outcome at seed 18 is unresolved."
)
SELECTED = [
    f"observation-000001/{name}"
    for name in ("public_request.json", "public.json", "checker.result")
]


def page(ref, length=4096):
    return {"action": "read_research", "ref": ref, "offset": 0, "length": length}


def body(got, ref, raw):
    require(
        got["ref"] == ref
        and got["complete"]
        and got["offset"] == 0
        and got["next_offset"] == got["total_bytes"] == len(raw)
        and b64decode(got["data"], validate=True) == raw,
        "incomplete or changed",
    )


class Script:
    def __init__(self, warehouse, root):
        self.module = fixtures.wh if warehouse else fixtures.cv
        self.root = root
        self.public = root / "campaign/public_research"
        self.warehouse = warehouse
        self.calls = 0
        self.supplied = []

    def turn(self, snapshot):
        self.calls += 1
        ctx = snapshot.structured_context
        block = json.loads(snapshot.user_prompt.rpartition(HEADER)[2])
        assert AUDIT not in str(ctx) and AUDIT not in snapshot.user_prompt
        assert same(block["public_observation"], ctx["public_observation"])
        assert same(block["research_material_index"], ctx["research_material_index"])
        feedback = ctx["public_observation"]["tool_results"]
        entries = ctx["research_material_index"]
        answer = self.choose(ctx, feedback, entries)
        (self.root / f"script-{self.calls:02}.json").write_text(
            json.dumps({"snapshot": block, "response": answer})
        )
        return answer

    call_hypothesis_research_turn = turn
    call_code_research_turn = turn

    def choose(self, ctx, feedback, entries):
        n = self.calls
        if n == 1:
            self.measurement = fixtures.ResearchScript({}, {}, self.warehouse).observe(
                ctx, "current"
            )
            return self.measurement
        if n == 2:
            assert feedback[-1]["data"] == "valid"
            self.ref = next(
                e["ref"]
                for e in ctx["hypothesis_research"]["source_index"]
                if e.get("available", True)
            )
            return {"action": "read_source", "ref": self.ref}
        if n == 3:
            return {
                "action": "finalize_hypothesis",
                "hypothesis": self.module._hypothesis_response(),
                "research_basis": fixtures.htests._basis(self.ref),
                "handoff_refs": SELECTED,
            }
        if 4 <= n <= 8:
            assert "code_research" in ctx
            assert "reason" not in ctx["approved_hypothesis"]
            assert all(not e.get("origin_scope") for e in entries)
            copies = {
                e["origin_ref"]: e for e in entries if e["ref"].startswith("handoff-")
            }
            assert list(copies) == SELECTED
            if 5 <= n <= 7:
                original = SELECTED[n - 5]
                body(
                    feedback[-1], copies[original]["ref"], binary(self.public, original)
                )
                self.supplied.append(original)
            if n <= 6:
                return page(copies[SELECTED[n - 4]]["ref"])
            if n == 7:
                assert self.supplied == SELECTED
                return {"action": "write_research", "kind": "note", "content": NOTE}
            self.note = feedback[-1]["ref"]
            return {"action": "abandon", "reason": AUDIT}
        assert "hypothesis_research" in ctx
        if n == 9:
            history = {e["origin_ref"]: e for e in entries if e.get("origin_scope")}
            self.refs = [history[ref]["ref"] for ref in [self.note, *SELECTED]]
            assert history[self.note]["origin_scope"] == "session-000002"
            assert all(history[r]["origin_scope"] == "session-000001" for r in SELECTED)
            return {
                "action": "read_research",
                "pages": [{"ref": r, "offset": 0, "length": 4096} for r in self.refs],
            }
        if n == 10:
            for r, original, data in zip(
                self.refs, [self.note, *SELECTED], feedback[-1]["pages"], strict=True
            ):
                body(data, r, binary(self.public, original))
            assert binary(self.public, self.note) == NOTE.encode()
            return dict(self.measurement, seed=18, read_checker=True)
        if n == 11:
            assert feedback[-2]["data"] == "valid"
            ref = "observation-000002/checker.result"
            body(feedback[-1], ref, binary(self.public, ref))
            return {
                "action": "conclude_research",
                "reason": "The two measured seeds do not establish an algorithm change.",
            }
        raise AssertionError("unexpected turn")


def proof(root, script):
    public = script.public
    result = read(root, "campaign/campaign_summary.json")
    first, second = result["steps"]
    assert result["run_result"]["evaluated_rounds"] == 0
    assert first["contract_passed"]
    assert first["execution_outcome"]["reason_code"] == "CODE_RESEARCH_ABANDONED"
    assert second["execution_outcome"]["reason_code"] == "RESEARCH_CONCLUDED"
    assert not list((root / "campaign/llm_traces").glob("*.json"))
    assert not list((root / "campaign/metrics").glob("*.json"))
    for n, old in ((1, 1), (2, 3)):
        obs = public / f"observation-{n:06d}"
        record = read(obs, "record.json")
        source = {"role": "current", "source_ref": f"session-{old:06d}/current"}
        assert record["source_condition"] == source
        expected = asdict(RUN)
        assert same(record["requested_limits"], expected)
        assert same(record["usage"]["checker"]["limits"], asdict(CHECK))
        for key in ("wall_seconds", "cpu_seconds", "output_bytes"):
            expected[key] -= asdict(CHECK)[key]
        expected["wall_seconds"] -= 1
        assert same(record["usage"]["subject"]["limits"], expected)
        assert tree(obs, "subject") == tree(
            public, "retained_sources/retained-000001/projection"
        )
        req = read(obs, "input/request.json")
        assert req["seed"] == 16 + n and same(
            req["instance"], read(public, script.measurement["input_ref"])
        )
        assert same(req["public_args"], script.measurement["public_args"])
        assert same(
            read(obs, "checker_input/request.json"),
            {
                "instance": req["instance"],
                "solution": read(obs, "subject.result")["solution"],
            },
        )
        checked = read(obs, "checker.result")
        assert checked["feasibility"] == checked["consistency"] == "pass"
        assert checked["recomputed_objective"]
    assert script.calls == 11
    assert first["execution_outcome"]["outcome"] == "research_rejected"


@pytest.mark.parametrize("warehouse", [False, True], ids=["cv", "wh"])
def test_campaign(tmp_path, monkeypatch, warehouse):
    original = fixtures.config

    def options(**kwargs):
        if not kwargs:
            return original()
        return original(
            **kwargs,
            early_code_abandon=True,
            read_research_set=True,
            checker_readback=True,
            bounded_subject_diagnostics=True,
        )

    monkeypatch.setattr(fixtures, "config", options)
    campaign = fixtures.make_campaign(
        tmp_path, monkeypatch, warehouse=warehouse, limit=1, cap=16
    )
    monkeypatch.setattr(
        campaign._experiment_protocol,
        "run_experiment",
        lambda **kw: pytest.fail("unexpected formal request"),
    )
    script = Script(warehouse, tmp_path)
    campaign._proposal_pipeline.creative = script
    result = campaign.run()
    assert result.completed and result.stop_reason == "research_concluded"
    assert result.evaluated_rounds == 0
    proof(tmp_path, script)


@pytest.mark.parametrize("warehouse", [False, True])
@pytest.mark.parametrize(
    "materials,action",
    [(False, "write"), (True, "none"), (True, "large"), (True, "write")],
)
def test_note_visibility(tmp_path, warehouse, materials, action):
    ctrl = make_controller(tmp_path, warehouse=warehouse, materials=materials)
    c = opened(ctrl, "code")
    if action != "none":
        content = (
            NOTE
            if action == "write"
            else "x" * (ctrl.service.budget.max_input_bytes + 1)
        )
        result = c.execute(
            {"action": "write_research", "kind": "note", "content": content}
        )
        if action == "large":
            assert not result["ok"] and result["reason_code"] == "INPUT_INVALID"
        else:
            assert result["ok"]
    c.close()
    h = opened(ctrl)
    notes = [e["ref"] for e in h.entries if e["kind"] == "note"]
    assert len(notes) == int(materials and action == "write")
    if notes:
        assert not h.results
        ref = notes[0]
        truncated = h.execute(page(ref, 8))
        assert not truncated["complete"]
        with pytest.raises(ValueError, match="incomplete"):
            body(truncated, ref, NOTE.encode())
        received = h.execute(page(ref))
        body(received, ref, NOTE.encode())
        with pytest.raises(ValueError, match="changed"):
            body(received, ref, (NOTE[:-1] + "?").encode())
    h.close()
    later = opened(ctrl, "code")
    assert all(e["kind"] != "note" for e in later.entries)
    if notes:
        assert later.execute(page(ref))["reason_code"] == "REF_NOT_VISIBLE"
