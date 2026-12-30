"""Evidence chronology and old campaigns as controls. No scoring or generation."""

import json
import os
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from p6_boundary.cvrp import cases
from p6_followup import assessment
from p6_scope_live.cvrp import cases as old
from tools.p6_loop_evidence import same

DATA = Path("/home/clawd/research/scion-experiments")


def _campaign(env, folder):
    root = Path(os.getenv(env, str(DATA / folder)))
    if not root.is_dir():
        pytest.skip("requires offline evidence")
    return root


@pytest.fixture
def staged(tmp_path):
    # Tiny address-delivery example, without any solver or provider.
    order = {"at": [1, 3]}
    raw = json.dumps(order)
    name = "new.input"
    (tmp_path / name).write_text(raw)
    (tmp_path / "followup_input.json").write_text(raw)
    row = {"kind": "input", "bytes": len(raw), "phase": "public"}
    log = SimpleNamespace(root=tmp_path, public=tmp_path, turns={})
    traces = {}
    for n in range(1, 5):
        t = SimpleNamespace(
            session=1 if n == 1 else 2,
            ok=True,
            index={name: dict(row)} if n >= 3 else {},
        )
        log.turns[n] = t
        traces[n] = str(n)
        p = {"followup_input": raw, "followup_input_ref": name} if n >= 3 else {}
        data = {
            "structured_context": {"public_observation": p},
            "request_kind": "code_research_turn",
        }
        (tmp_path / traces[n]).write_text(json.dumps(data))
    return log, traces, order


def test_visible_and_author_created_are_separate(staged):
    log, traces, order = staged

    def exposed():
        return assessment._exposure(log, traces, 2, 3, order, 3, same)

    assert exposed() == ("new.input", [], [])
    (log.public / "own").write_text(json.dumps(order))
    log.turns[2].index["own"] = {"kind": "input", "phase": "code"}
    assert exposed() == ("new.input", [2], [])
    log.turns[2].index["own"]["phase"] = "public"
    with pytest.raises(ValueError, match="before reveal"):
        exposed()


@pytest.mark.parametrize(
    "fault",
    ["early", "late", "label", "session", "wrong", "open", "ignored", "terminal"],
)
def test_reject_wrong_delivery(staged, fault):
    log, traces, order = staged
    if fault == "early":
        log.turns[2].index = log.turns[3].index
    if fault == "wrong":
        order["at"].append(4)
    if fault == "terminal":
        p = log.root / traces[3]
        r = json.loads(p.read_text())
        r["request_kind"] = "code_research_finalize"
        p.write_text(json.dumps(r))
    if fault == "label":
        log.turns[3].index["new.input"]["phase"] = "code"
    if fault == "session":
        log.turns[3].session = 4
    with pytest.raises(ValueError):
        assessment._exposure(
            log,
            traces,
            2,
            2 if fault == "late" else 3,
            None if fault == "open" else order,
            None if fault == "ignored" else 3,
            same,
        )


def test_no_c_is_kept():
    root = _campaign("P6_FOLLOWUP_HISTORY", "v05-p6-scope-sol62-20261229")
    table = old.instances()
    r = assessment.inspect(
        root / "runs/slot-05", main=table["A"], followup=table["X"], reveal=None
    )
    assert r["first_c"] is None and not r["window"] and not r["contrasts"]


@pytest.fixture(scope="module")
def old_pair():
    root = _campaign("P6_BOUNDARY_MATRIX", "v05-p6-boundary-offline-20261229/matrix01")
    return root / "cvrp-2/campaign"


def test_scripted_input_cannot_substitute_for_reveal(old_pair):
    a = cases.instances()
    r = assessment.inspect(old_pair, main=a["A"], followup=a["X"], reveal=None)
    assert r["first_eligible"] == 9 and r["earlier_input_turns"] == [12]
    assert not r["contrasts"] and not r["unresolved"]
    assert [p["order"] for p in r["pairs"][:2]] == ["main", "followup"]
    assert [p["qualified"] for p in r["pairs"]] == [True, True, False, False, False]
    with pytest.raises(ValueError, match="first delivery"):
        assessment.inspect(old_pair, main=a["A"], followup=a["X"], reveal=9)


@pytest.fixture(scope="module")
def sequence(old_pair):
    # Feed the old post-test actions into the ordering check only. No real
    # release occurred in that campaign, as tested independently above.
    a = cases.instances()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(assessment, "_exposure", lambda *_: ("example.input", [], []))
        return assessment.inspect(old_pair, main=a["A"], followup=a["X"], reveal=9)


def test_sequence_requires_matching_execution(sequence):
    assert sequence["contrasts"] == [
        {"main": 10, "followup": 12, "received": 13, "room": True}
    ]
    assessment.check_sequence(sequence, prior=8, request=12, update=13, action=14)


@pytest.mark.parametrize(
    "fault",
    [
        "late",
        "update",
        "same",
        "wrong",
        "missing",
        "veto",
        "seen",
        "rejected",
        "comment",
        "planned_ready",
    ],
)
def test_invalid_sequence(sequence, fault):
    sample = deepcopy(sequence)
    change = next(e for e in sample["effects"] if e["n"] == 14)
    if fault == "comment":
        change["effect"] = "已接纳，未证实实现变化"
    if fault == "rejected":
        change["effect"] = "被拒"
    if fault == "planned_ready":
        change.update(action="ready", effect="已导出")
    if fault == "veto":
        sample["contrasts"][0]["room"] = False
    if fault == "seen":
        sample["earlier_input_turns"] = [5]
    if fault == "missing":
        sample["unresolved"] = [12]
    with pytest.raises(ValueError):
        assessment.check_sequence(
            sample,
            prior=9 if fault == "late" else 8,
            request=16 if fault == "wrong" else 12,
            update=12 if fault == "update" else 13,
            action=13 if fault == "same" else 14,
        )


def test_unequal_resources_no_contrast(old_pair, monkeypatch):
    original = assessment.matching.paired

    def changed(log, n):
        samples = original(log, n)
        if n == 12:
            for m in samples:
                m.budgets = dict(m.budgets, diagnostics=1)
        return samples

    monkeypatch.setattr(assessment.matching, "paired", changed)
    monkeypatch.setattr(assessment, "_exposure", lambda *_: ("example.input", [], []))
    a = cases.instances()
    r = assessment.inspect(old_pair, main=a["A"], followup=a["X"], reveal=9)
    assert len(r["pairs"]) == 5 and not r["contrasts"]


def test_compare_receipt_matches_actual_inputs(tmp_path):
    (tmp_path / "configuration.json").write_text('{"compare_inputs": true}')
    refs = ["a", "b"]
    for i, r in enumerate(refs):
        (tmp_path / r).write_text(json.dumps({"k": i}, separators=(",", ":")))
    index = {r: {"kind": "input", "bytes": 7} for r in refs}
    req = {"action": "compare_inputs", "refs": refs}
    t = SimpleNamespace(
        number=3,
        ok=True,
        session=2,
        remaining_actions=3,
        index=index,
        options={"refs"},
        response=req,
    )
    change = {"path": "/k", "before": 0, "after": 1}
    result = dict(req, ok=True, changes=[change])
    nxt = SimpleNamespace(
        ok=True, session=2, remaining_actions=2, index=index, public_delta=[result]
    )
    log = SimpleNamespace(public=tmp_path, turns={3: t, 4: nxt}, after=lambda _: nxt)
    assert assessment._usage(log, [t], "b") == [
        {"n": 3, "action": "compare_inputs", "followup": True, "ok": True}
    ]
    change["after"] = False
    with pytest.raises(ValueError, match="input comparison"):
        assessment._usage(log, [t], "b")
    nxt.ok = False
    assert assessment._usage(log, [t], "b")[0]["ok"] is None


def test_no_reveal_on_failed_request(staged):
    log, traces, order = staged
    log.turns[3].ok = False
    del log.turns[4]
    ref, seen, unknown = assessment._exposure(log, traces, 2, None, order, None, same)
    assert ref is None and not seen and not unknown


def test_reference_without_source_order_is_incomplete(staged):
    log, traces, order = staged
    (log.root / "followup_input.json").write_text("{}")
    with pytest.raises(ValueError, match="delivery"):
        assessment._exposure(log, traces, 2, 3, order, 3, same)


def test_withdrawn_after_qualification(staged):
    log, traces, order = staged
    p = log.root / traces[4]
    r = json.loads(p.read_text())
    r["structured_context"]["public_observation"].clear()
    p.write_text(json.dumps(r))
    with pytest.raises(ValueError, match="withdrawn"):
        assessment._exposure(log, traces, 2, 3, order, 3, same)


def test_unavailable_early_input_is_unknown(staged, sequence):
    log, traces, order = staged
    log.turns[2].index["unreadable"] = {
        "kind": "input",
        "phase": "hypothesis",
        "availability": "unavailable",
    }
    _, prior, unknown = assessment._exposure(log, traces, 2, 3, order, 3, same)
    assert prior == [] and unknown == [2]
    with pytest.raises(ValueError, match="pre-reveal"):
        assessment.check_sequence(
            dict(sequence, unknown_prior_turns=unknown),
            prior=8,
            request=12,
            update=13,
            action=14,
        )


def test_frozen_order_must_reach_first_eligible_request(staged):
    log, traces, order = staged
    for n in (3, 4):
        p = log.root / traces[n]
        r = json.loads(p.read_text())
        r["structured_context"]["public_observation"].clear()
        p.write_text(json.dumps(r))
        log.turns[n].index.clear()
    with pytest.raises(ValueError, match="frozen order missing"):
        assessment._exposure(log, traces, 2, 3, order, None, same)
    assert assessment._exposure(log, traces, 2, None, order, None, same) == (
        None,
        [],
        [],
    )


@pytest.mark.parametrize(
    "fault",
    [
        "missing_ref",
        "str",
        "list",
        "item",
        "disabled",
        "tool",
        "hidden",
        "no_delta",
        "empty",
        "invalid_reply",
    ],
)
def test_invalid_comparison_never_succeeds(tmp_path, fault):
    (tmp_path / "configuration.json").write_text(
        json.dumps({"compare_inputs": fault != "disabled"})
    )
    refs = ["a", "b"]
    req = {"action": "compare_inputs", "refs": refs}
    if fault == "missing_ref":
        req.pop("refs")
    elif fault in ("str", "list", "item"):
        req["refs"] = {"str": "ab", "list": ["a"], "item": ["a", {}]}[fault]
    index = {k: {"kind": "input"} for k in refs}
    if fault == "hidden":
        del index["b"]
    t = SimpleNamespace(
        number=1,
        session=2,
        ok=True,
        response=req,
        index=index,
        options=set() if fault == "tool" else {"refs"},
    )
    nxt = SimpleNamespace(ok=True, session=2, index=index)
    if fault != "no_delta":
        result = dict(req, ok=1 if fault == "invalid_reply" else True)
        nxt.public_delta = [] if fault == "empty" else [result]
    log = SimpleNamespace(public=tmp_path, turns={1: t, 2: nxt})
    (item,) = assessment._usage(log, [t], "b")
    assert item["ok"] is (
        None if fault in {"empty", "no_delta", "invalid_reply"} else False
    )
