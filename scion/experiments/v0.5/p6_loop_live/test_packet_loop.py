"""Only synthetic records, no native study directories, agents, or solver runs."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from packet_loop import extract
from scion.tests.test_p6_research_loop import OLD, ORDER, Example, bundle, page, save
from tools.p6_loop_evidence import read

EXEC = "operator/execution/"
LABEL = "802"
TRACE = "runs/slot-01/llm_traces/"
CAMP = "runs/slot-01/"
CURRENT = {"order": "new"}


def study(root, e, *, imported=False, formal=False):
    runs = root / "runs"
    runs.mkdir()
    e.public.parent.rename(runs / "slot-01")
    if imported:
        (root / "previous/cv").mkdir(parents=True)
        (root / "library").rename(root / "previous/cv/continuity")
    labels = {}
    rows, results = [], []
    for key in ("cv", "wh"):
        case = dict(e.condition, instance=CURRENT, question=e.question, secret="case secret")
        save(root, f"private/{key}-case.json", case)
        for arm in ("CDAB" if imported else "ABCD"):
            index = len(rows) + 1
            ref = f"slot-{index:02}"
            labels[str(803 - index)] = ref
            row = {
                "arm": arm,
                "sequence": index,
                "question": e.question,
                "run_ref": ref,
                "campaign_dir": str(runs / ref),
                "pair": key,
                "imported": arm in "CD",
                "environment": {"API_KEY": "secret"},
            }
            if row["imported"]:
                row["previous_library"] = str(root / "previous" / key / "continuity")
            rows.append(row)
            results.append(
                {"run_ref": ref, "disposition": "not_run", "terminal_reason": "interrupted"}
            )
    results[0].update(
        disposition="closed",
        terminal_reason="end",
        trace_refs=sorted(str(p) for p in (root / TRACE).glob("*.json")),
    )
    save(root, "run-plan.json", {"sequential_runs": rows})
    save(root, "private/review/map.json", labels)
    save(root, EXEC + "results.json", {"dispositions": results})
    save(
        root,
        EXEC + "batch-terminal.json",
        {"started": 1, "dispositions": {"closed": 1, "not_run": 7}},
    )
    step = {
        "round": 1,
        "execution_outcome": {
            "outcome": "evaluated" if formal else "research_rejected",
            "reason_code": "gate secret" if formal else "CODE_RESEARCH_ABANDONED",
        },
        "protocol_result": {"metrics": "heldout secret"} if formal else None,
        "decision": "private decision",
    }
    calls = {"budget_admitted": e.n}
    runtime = {"provider_calls": calls, "attempts": [{"provider_calls": calls, "round_num": 1}]}
    save(root, CAMP + "campaign_summary.json", {"steps": [step], "proposal_runtime": runtime})


def test_full_assignment_blind_then_import_origin_and_action(tmp_path):
    e = bundle(tmp_path, imported=True)
    study(tmp_path, e, imported=True)
    first = extract(tmp_path)
    assert list(first) == sorted(first) and len(first) == 8
    assert sum(item["not_run"] for item in first.values()) == 7
    events = first[LABEL]["events"]
    assert len(events) == 8 and events[0]["phase"] == "code"
    assert events[3]["complete_before_response"][0]["body"].startswith("Old result")
    assert events[5]["complete_before_response"][0]["ref"].endswith("/checker.result")
    for key in (
        "continuity/",
        "import-",
        "arm",
        "via",
        "read_checker",
        "terminal_reason",
        "private decision",
        "secret",
        "slot-",
        "attempts",
        "user_prompt",
        str(tmp_path),
    ):
        assert key not in json.dumps(first)
    details = extract(tmp_path, details=True)[LABEL]
    doc = events[3]["complete_before_response"][0]["ref"]
    assert details["first_view_documents"][doc] == OLD
    assert details["events"][3]["complete_before_response"][0]["origin"] == "fresh_import"
    assert details["events"][6]["confirmed_action"] == "finalize_hypothesis"
    (measurement,) = details["executions"]
    assert measurement["current"] and measurement["main_settings"]
    assert measurement["first_complete_in_session"] == 6


def test_equal_pair_unseen_draft_and_formal_privacy(tmp_path):
    e = Example(tmp_path, "warehouse")
    e.code(deliver=False)
    study(tmp_path, e, formal=True)
    blind = extract(tmp_path)[LABEL]
    assert not blind["events"][3]["complete_before_response"]
    assert "audit_only_objective" not in json.dumps(blind)
    second = extract(tmp_path, True)[LABEL]
    assert second["pairs"] == [{"base": 2, "draft": 3, "same_conditions_and_changed_tree": True}]
    base, draft = second["executions"]
    assert base["audit_only_objective"] == draft["audit_only_objective"] == {"cost": 11}
    assert base["first_complete_in_session"] == 3 and draft["first_complete_in_session"] is None
    assert second["attempts"][0]["entered_protocol"]
    assert "secret" not in json.dumps(second) and "private decision" not in json.dumps(second)


def test_unsent_checker_failed_dispatch_never_in_first_view(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    e.measure("current")
    e.send({"action": "ignore_failure"}, ok=False)
    study(tmp_path, e)
    first = extract(tmp_path)[LABEL]
    assert first["events"][1]["ok"] is False
    assert "recomputed_objective" not in json.dumps(first)
    assert "ignore_failure" not in json.dumps(first)
    assert extract(tmp_path, True)[LABEL]["executions"][0]["missing"] == "failed request"


def test_ordinary_read_and_wrong_order_are_not_merged(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    alt = "materials/000002.input"
    e.condition["instance"] = {"order": "old"}
    save(e.public, alt, e.condition["instance"])
    e.add(alt, "input", None)
    e.measure("current", input_ref=alt)
    e.condition["instance"] = CURRENT
    e.measure("current", deliver=False)
    checker = "observation-000002/checker.result"
    e.send({"action": "read_research", "ref": checker, "offset": 0, "length": 1024})
    e.results.append(dict(page(e.public, checker), action="read_research", ok=True))
    e.send({"action": "abstain"})
    study(tmp_path, e)
    second = extract(tmp_path, True)[LABEL]
    wrong, current = second["executions"]
    assert not wrong["current"] and wrong["main_settings"]
    assert current["current"] and current["first_complete_in_session"] == 4
    assert second["events"][3]["complete_before_response"][0]["ref"] == checker


@pytest.mark.parametrize("case", ["truncated", "bad_response", "missing_calls", "prompt", "origin"])
def test_partial_failure_is_local_and_explicit(tmp_path, case):
    e = bundle(tmp_path, imported=True)
    study(tmp_path, e, imported=True)
    if case == "truncated":
        (tmp_path / CAMP / "public_research/observation-000005/subject.result").unlink()
    elif case == "missing_calls":
        (tmp_path / TRACE / "003.json").unlink()
    elif case == "origin":
        save(tmp_path, "previous/cv/continuity/" + OLD.removeprefix("continuity/"), b"other")
    else:
        trace = read(tmp_path, TRACE + "003.json")
        if case == "prompt":
            trace["user_prompt"] = "bad"
        else:
            trace["response"] = ["secret"]
        save(tmp_path, TRACE + "003.json", trace)
    second = extract(tmp_path, True)
    assert len(second) == 8 and "secret" not in json.dumps(second)
    slot = second[LABEL]
    if case == "truncated":
        assert "missing" in slot["executions"][0] and len(slot["events"]) == 8
    elif case == "origin":
        assert "missing_origin" in slot["events"][3]["complete_before_response"][0]
    else:
        assert "missing" in slot


@pytest.mark.parametrize("case", ["active", "map", "results", "terminal"])
def test_refuse_misleading_complete_packet(tmp_path, case):
    study(tmp_path, bundle(tmp_path))
    if case == "active":
        save(tmp_path, EXEC + "active-slot.json", {})
    if case == "map":
        labels = read(tmp_path, "private/review/map.json")
        labels[LABEL] = "slot-02"
        save(tmp_path, "private/review/map.json", labels)
    if case == "results":
        save(tmp_path, EXEC + "results.json", {"dispositions": []})
    if case == "terminal":
        save(tmp_path, EXEC + "batch-terminal.json", {"started": 8, "dispositions": {"closed": 8}})
    with pytest.raises(ValueError):
        extract(tmp_path)


def test_cli_is_read_only_and_masks_paths_and_model_in_notes(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    e.note("slot-02 gpt-6.2-sol /home/clawd/old/path checker_readback " + ORDER)
    e.send({"action": "abstain"})
    study(tmp_path, e)

    def snapshot():
        return {k: k.read_bytes() for k in tmp_path.rglob("*") if k.is_file()}

    before = snapshot()
    tool = Path(__file__).with_name("packet_loop.py")
    out = subprocess.check_output([sys.executable, "-B", str(tool), str(tmp_path)])
    assert json.loads(out) == extract(tmp_path)
    assert snapshot() == before
    for item in (b"gpt-", b"/home/", b"slot-02", b"checker_readback", b"materials/"):
        assert item not in out


def test_failed_first_request_keeps_number_when_later_prompt_is_broken(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    e.send({"action": "unused"}, ok=False)
    e.session("hypothesis")
    e.send({"action": "abstain"})
    study(tmp_path, e)
    save(tmp_path, TRACE + "002.json", {})
    for details in (True, False):
        result = extract(tmp_path, details)[LABEL]
        assert result["missing"]
        assert result["events"][0] == {"turn": 1, "ok": False, "unverified": True}
        assert result["events"][1] == {"turn": 2, "missing": "dispatch", "unverified": True}


def test_subject_rejection_before_success_is_visible(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    e.send(
        {
            "action": "observe",
            "mode": "subject_run",
            "source_role": "current",
            "input_ref": ORDER,
            "seed": e.condition["seed"],
            "public_args": e.condition["public_args"],
            "limits": {},
        }
    )
    e.results.append({"action": "observe", "ok": False, "reason_code": "INPUT_INVALID"})
    e.measure("current")
    e.send({"action": "abstain"})
    study(tmp_path, e)
    item = extract(tmp_path, True)[LABEL]
    failed, success = item["executions"]
    assert failed["turn"] == 1 and "missing" in failed and failed["main_settings"]
    assert item["events"][1]["feedback"][0]["reason_code"] == "INPUT_INVALID"
    assert success["turn"] == 2 and success["first_complete_in_session"] == 3


def test_different_solver_budgets_never_claim_an_equal_budget_pair(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("code")
    e.edit(2)
    e.measure("base")
    e.condition["public_args"] = {"max_iterations": 60}
    e.measure("draft")
    e.send({"action": "ready", "model": "secret", "authorization": "secret"})
    study(tmp_path, e)
    item = extract(tmp_path, True)[LABEL]
    assert "secret" not in json.dumps(item)
    assert item["pairs"] == [
        {"base": 2, "draft": 3, "unconfirmed_pair": "condition or snapshot mismatch"}
    ]
