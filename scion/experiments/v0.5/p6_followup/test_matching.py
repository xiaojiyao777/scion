"""Re-read closed evidence only. Faults below change in-memory copies."""

import json
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from p6_choice_factorial import packets
from p6_followup import matching
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read
from tools.p6_research_loop import MISSING

EVIDENCE = Path("/home/clawd/research/scion-experiments")


@pytest.fixture(scope="module")
def root():
    study = Path(
        os.getenv("P6_FOLLOWUP_HISTORY", EVIDENCE / "v05-p6-scope-sol62-20261229")
    )
    if not study.is_dir():
        pytest.skip("set P6_FOLLOWUP_HISTORY to the closed six-order study")
    terminal = read(study, "operator/execution/batch-terminal.json")
    assert terminal["status"] == "complete" and terminal["started"] == 6
    return study / "runs"


@pytest.fixture(scope="module")
def fourth(root):
    return timeline(root / "slot-04")


def _args(log):
    traces = {
        i: str(p.relative_to(log.root))
        for i, p in enumerate(sorted((log.root / "llm_traces").glob("*.json")), 1)
    }
    return log, [t for t in log.turns.values() if t.phase == "code"], traces


def test_repeated_pair(fourth):
    args = _args(fourth)
    old = packets.session(*args)
    prior, body, detail = matching.session(*args)
    assert prior == old[0] and body["window"] == old[1]["window"] == [40]
    assert packets.session(*args) == old
    assert old[2]["events"]["38"]["unresolved"] == "missing or ambiguous match source"
    events = {e["n"]: e for e in body["events"]}
    assert [e for e in old[1]["events"] if e["n"] not in (38, 39)] == [
        e for e in body["events"] if e["n"] not in (38, 39)
    ]
    assert [
        (x["base"], x["draft"]) for x in body["same_conditions"] if x["numeric"]
    ] == [(31, 31), (31, 38)]
    for n, checks in ((31, [8, 9]), (32, [10]), (38, [11])):
        assert detail["events"][str(n)]["raw"] == [
            f"observation-{k:06}/checker.result" for k in checks
        ]
        assert all(m["received"] == n + 1 for m in events[n]["measurements"])
        assert [r["from"] for r in events[n + 1]["received"]] == [n] * len(checks)
    base, first = matching.paired(fourth, 31)
    later = matching.measure(fourth, 38)
    assert later.role == "draft" and later.turn.state["draft_revision"] == 2
    assert (
        base.condition
        == first.condition
        == later.condition
        != matching.measure(fourth, 32).condition
    )
    assert later.subject != first.subject
    assert json.loads(events[39]["received"][0]["text"]) == read(
        fourth.public, later.checker_ref
    )


def test_chain_links(fourth):
    # Test the parent lookup separately on two alternate reference edges.
    # No speculative execution is added to the archived session.
    child = matching.measure(fourth, 38)
    side = replace(
        child, request=dict(child.request, match_ref="observation-000009/public.json")
    )
    parent, base = matching._source(fourth, side)
    assert parent.role == "draft" and base.role == "base"
    assert parent.checker_ref == "observation-000009/checker.result"
    repeat = replace(
        child,
        turn=fourth.at(40),
        request=dict(child.request, match_ref="observation-000011/public.json"),
    )
    matching._check_chain(fourth, repeat)
    with pytest.raises(ValueError):
        matching._check_chain(fourth, replace(repeat, budgets={}))


@pytest.mark.parametrize("slot", [1, 2, 3, 5, 6])
def test_unchanged_scope(root, slot):
    args = _args(timeline(root / f"slot-{slot:02}"))
    if slot == 5:
        assert not args[1]
    else:
        assert matching.session(*args) == packets.session(*args)


def test_boundary_matrix():
    root = Path(
        os.getenv(
            "P6_SCOPE_EXAMPLES", EVIDENCE / "v05-p6-boundary-offline-20261229/matrix01"
        )
    )
    if not root.is_dir():
        pytest.skip("set P6_SCOPE_EXAMPLES to the earlier scripted matrix")
    assert read(root, "result.json")["scope"] == "offline_script_only"
    rows = read(root, "terminal.json")
    assert len(rows) == 8
    for row in rows:
        assert row["status"] == "completed"
        args = _args(timeline(root / row["slot"] / "campaign"))
        assert matching.session(*args) == packets.session(*args)


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate",
        "swap",
        "failed",
        "cross_session",
        "missing",
        "partial",
        "wrong_text",
        "stale_page",
        "order",
        "limits",
        "old_draft",
        "source",
        "late",
        "unseen",
        "lost_receipt",
        "wrong_receipt",
        "missing_checker",
        "changed_role",
        "seed",
        "wrong_cost",
        "stale_source",
    ],
)
def test_cannot_upgrade(fourth, fault):
    log = deepcopy(fourth)
    pair = log.at(32).public_delta[0]["runs"]
    q = log.at(38)
    page = log.at(39).public_delta[1]
    if fault == "duplicate":
        log.at(33).public_delta.append({"action": "observe", "ref": pair[0]["ref"]})
    elif fault == "swap":
        pair.reverse()
    elif fault == "failed":
        log.at(32).ok = False
    elif fault == "cross_session":
        log.at(32).session = 1
    elif fault == "missing":
        pair.pop()
    elif fault == "partial":
        pair[1]["readback"]["complete"] = False
    elif fault == "wrong_text":
        pair[0]["readback"]["text"] = "different feedback"
    elif fault == "stale_page":
        log.at(31).index[pair[0]["readback"]["ref"]] = {}
    elif fault == "order":
        log.at(31).response["input_ref"] = "materials/000004.input"
    elif fault == "limits":
        log.at(31).response["limits"]["cpu_seconds"] -= 1
    elif fault == "old_draft":
        q.state["draft_revision"] = 1
    elif fault == "source":
        q.response["match_ref"] = pair[1]["ref"]
    elif fault == "late":
        log.at(32).number = 39
    elif fault == "unseen":
        del q.index[q.response["match_ref"]]
    elif fault == "lost_receipt":
        log.delivered.clear()
    elif fault == "wrong_receipt":
        page.update(pair[1]["readback"])
    elif fault == "missing_checker":
        log.at(39).public_delta.pop()
    elif fault == "changed_role":
        q.response["source_role"] = "base"
    elif fault == "seed":
        log.at(31).response["seed"] += 1
    elif fault == "wrong_cost":
        log.at(32).remaining_actions += 1
    elif fault == "stale_source":
        ref = q.response["match_ref"]
        q.index[ref] = dict(q.index[ref], origin_scope="prior")
    with pytest.raises(MISSING):
        matching.measure(log, 38)


def test_ambiguous_projection(fourth):
    log = deepcopy(fourth)
    log.at(34).public_delta.append(
        {"action": "observe", "ref": log.at(38).response["match_ref"]}
    )
    _, body, audit = matching.session(*_args(log))
    assert audit["events"]["38"]["unresolved"]
    assert not any(x["draft"] == 38 for x in body["same_conditions"])
    assert not any(x["from"] == 38 for e in body["events"] for x in e["received"])
