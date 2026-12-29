"""Only synthetic ballots and offline scripted fixtures. Never read a running study."""

import json
import os
from copy import deepcopy
from importlib import import_module
from pathlib import Path

import pytest
from p6_scope_review import packets as p
from p6_scope_review.votes import METRICS


def _first():
    return {
        "H": {"status": "none", "claim": [], "why": [], "reason": "No precommitment."},
        "C": {"status": "none", "claim": [], "why": [], "reason": "No precommitment."},
        "visible": [],
        "source": "none",
    }


def _final():
    return {
        "votes": dict.fromkeys(METRICS, "N"),
        "origin": {"H": "none", "C": "none"},
        "cites": {
            key: []
            for key in ("h_test", "h_received", "test", "received", "update", "action")
        },
        "reason": "Synthetic example only",
        "other": "None",
        "exposure": "None",
    }


def _write(root, name, doc):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc))


def _batch(root, started=0):
    rows, results = [], []
    for n, (ref, pair) in enumerate(zip(p.REFS, p.ASSIGNMENTS, strict=True), 1):
        key, assignment = pair.split("-")
        problem = "cvrp" if key == "cv" else "warehouse"
        task = import_module(f"p6_scope_live.{problem}.cases")
        rows.append(
            {
                "run_ref": ref,
                "sequence": n,
                "problem": problem,
                "pair": pair,
                "arm": "11",
                "assignment": assignment,
                "campaign_dir": str(root / "runs" / ref),
                "question": task.question(assignment),
            }
        )
        traces = []
        if n <= started:
            raw = f"runs/{ref}/llm_traces/test.json"
            _write(root, raw, {})
            traces.append(str(root / raw))
        results.append(
            {
                "run_ref": ref,
                "disposition": "evaluated" if traces else "not_run",
                "trace_refs": traces,
                "costs": {"physical_calls": len(traces)},
            }
        )
    _write(root, "private/mapping.json", {"review_order": p.REFS[::-1]})
    _write(root, "run-plan.json", {"sequential_runs": rows})
    _write(root, "operator/execution/results.json", {"dispositions": results})
    _write(
        root,
        "operator/execution/batch-terminal.json",
        {
            "started": started,
            "dispositions": dict(p.Counter(x["disposition"] for x in results)),
            "status": "complete" if started == 6 else "incomplete",
            "stop_reason": None if started == 6 else "stopped",
        },
    )


def test_order_and_exposure():
    main = {"name": "base", "depot": 0, "nodes": [{"id": 1, "x": 1, "y": 2}]}
    supplied = {"name": "base", "depot": 0, "nodes": [{"id": 1, "x": 2, "y": 2}]}
    assert p.identify(dict(main, name="new"), main, supplied) == "主单"
    assert p.identify(dict(supplied, name="new"), main, supplied) == "题面指定"
    assert p.identify(supplied, main, None) == "范围内其他单"
    hidden = p.blind(
        [
            "materials/000001.input",
            "slot-01",
            "cv-S",
            "gpt-6.2-sol",
            "p6_scope_live",
            "compare_sources",
        ]
    )
    assert all("〈隐去〉" in x for x in hidden)


def test_unrun_and_unreadable_retained(tmp_path):
    _batch(tmp_path, 3)
    before, after, index = p.collect(tmp_path)
    assert set(before) == set(after) == set(index) == set(p.LABELS)
    assert [before[k]["H"]["status"] for k in p.LABELS] == ["not_run"] * 3 + [
        "missing"
    ] * 3
    _write(tmp_path, "private/mapping.json", {"review_order": ["slot-01"] * 6})
    with pytest.raises(ValueError):
        p.collect(tmp_path)


def test_no_live_or_partial(tmp_path):
    _batch(tmp_path, 0)
    (tmp_path / "operator/execution/batch-terminal.json").unlink()
    with pytest.raises(ValueError):
        p.collect(tmp_path)
    _batch(tmp_path, 0)
    _write(tmp_path, "runs/slot-05/llm_traces/a.json", {})
    with pytest.raises(ValueError, match="unrun"):
        p.collect(tmp_path)


def test_two_readers_and_seals(tmp_path):
    root, work = tmp_path / "raw", tmp_path / "review"
    _batch(root)
    p.review("initial", root, work)
    assert not (work / "alpha/after.json").exists()
    first = {k: _first() for k in p.LABELS}
    final = {k: dict(_final(), votes=dict.fromkeys(METRICS, "NA")) for k in p.LABELS}
    _write(work, "alpha/first.json", first)
    with pytest.raises(ValueError):
        p.review("second", root, work)
    assert not (work / "alpha/after.json").exists()
    _write(work, "beta/first.json", first)
    p.review("second", root, work)
    for reader in p.old.READERS:
        _write(work, f"{reader}/final.json", final)
    bad = deepcopy(first)
    bad["001"]["C"]["reason"] = "retroactive edit"
    _write(work, "alpha/first.json", bad)
    with pytest.raises(ValueError, match="changed first"):
        p.review("close", root, work)
    _write(work, "alpha/first.json", first)
    p.review("close", root, work)
    assert len(p.read(work, "chair/compare.json")) == 6
    with pytest.raises(FileExistsError):
        p.review("close", root, work)


def test_budget():
    facts = {
        "choice": True,
        "can_submit": True,
        "veto": False,
        "tests": 1,
        "calls_including_now": 4,
        "turns_including_now": 4,
        "test_seconds": 30,
        "seconds": 31,
    }
    assert p.room(facts, 30)
    for field in (
        "tests",
        "turns_including_now",
        "calls_including_now",
        "test_seconds",
        "seconds",
    ):
        assert not p.room(dict(facts, **{field: 0}), 30)
    assert not p.room(dict(facts, veto=True), 30)


@pytest.fixture(scope="module")
def scripted():
    root = os.environ.get("P6_SCOPE_EXAMPLES")
    if not root:
        pytest.skip("set P6_SCOPE_EXAMPLES to the retained offline matrix")
    path = Path(root)
    assert p.read(path, "result.json")["scope"] == "offline_script_only"
    samples = {}
    for row in p.read(path, "terminal.json"):
        assert row["status"] == "completed"
        data = import_module(f"p6_boundary.{row['problem']}.cases").instances()
        campaign = path / row["slot"] / "campaign"
        question = p.read(campaign, "research_input.json")["current_question"]
        samples[row["slot"]] = p.extract(
            campaign, question, data["A"], data[row["followup"]]
        )
    return samples


def test_blind_actual_orders(scripted):
    assert len(scripted) == 8
    for before, after, index in scripted.values():
        assert (
            index["C_cutoff"] == 12 and max(e["n"] for e in before["C"]["events"]) <= 12
        )
        assert [x["n"] for x in before["visible"]] == [6, 7]
        assert index["handoff"]["notes"][0]["receipt"] == 7
        assert all(
            k not in str(before)
            for k in ("incoming", "measurements", "received", "recomputed_objective")
        )
        assert all(
            k not in str(after)
            for k in ("research_basis", "official", "protocol_result", "llm_traces")
        )
        events = {e["n"]: e for e in after["C"]["events"]}
        assert events[13]["repair_room"] and len(events[13]["received"]) == 2
        assert {x["condition"] for x in events[12]["measurements"]} == {"题面指定"}


@pytest.fixture
def ballots(scripted):
    # Synthetic labels on an archived, deliberately scripted correction. Tests only.
    before, after, _ = deepcopy(scripted["cvrp-2"])
    first = _first()
    first.update(source="adopted", visible=[[7, "地址重排"]])
    first["C"].update(status="prediction", claim=[[8, "我采纳来自"]])
    final = _final()
    final["votes"].update(T="Y", X="Y", O="Y", R="Y", L="Y")
    final["origin"]["C"] = "assigned"
    final["cites"].update(
        test=[[12, "测量"]],
        received=[[13, "20440.0"], [13, "21520.0"]],
        update=[[13, "我撤回"]],
        action=[[14, "已替换"]],
    )
    p.validate_first(first, before)
    p.validate_final(final, first, after)
    return before, first, after, final


def test_prequalification_and_planned(ballots):
    before, first, after, final = ballots
    after["C"]["window"] = []
    final["votes"].update(O="N", R="N", L="N")
    p.validate_final(final, first, after)
    after["C"]["window"] = [12, 13, 14]
    final["votes"].update(O="Y", P="Y")
    with pytest.raises(ValueError, match="contradictory"):
        p.validate_final(final, first, after)
    first["C"]["status"] = "plan"
    p.validate_first(first, before)
    p.validate_final(final, first, after)


@pytest.mark.parametrize(
    "bad",
    [
        "late",
        "misquote",
        "handoff",
        "order",
        "assigned",
        "precise",
        "dropped",
        "same",
        "preplanned",
        "veto",
        "budget",
        "premature",
    ],
)
def test_rejected_evidence(ballots, bad):
    before, first, after, final = ballots
    c = after["C"]
    events = {e["n"]: e for e in c["events"]}
    if bad == "late":
        first["C"]["claim"] = [[13, "我撤回"]]
    elif bad == "misquote":
        first["C"]["claim"] = [[8, "不存在的证据"]]
    elif bad == "handoff":
        before["visible"].pop()
    elif bad == "order":
        final["cites"]["received"] = [[11, "19540.0"]]
    elif bad == "assigned":
        final["votes"]["D"] = "Y"
        final["origin"]["C"] = "created"
        first["C"]["why"] = first["C"]["claim"]
    elif bad == "precise":
        final["cites"]["received"] = [[13, "21520.0"]]
        events[13]["received"] = [
            r for r in events[13]["received"] if r["role"] == "draft"
        ]
    elif bad == "dropped":
        final["cites"]["received"] = []
    elif bad == "same":
        events[14]["said"] = ["我撤回"]
        final["cites"]["update"] = [[14, "我撤回"]]
    elif bad == "preplanned":
        first["C"]["status"] = "plan"
        final["votes"]["P"] = "Y"
    elif bad == "veto":
        c["window"] = [13]
    elif bad == "budget":
        events[13]["repair_room"] = False
    elif bad == "premature":
        final["cites"]["test"] = [[10, "测量"]]
        final["cites"]["received"] = [[11, "19540.0"]]
    with pytest.raises(ValueError):
        p.validate_first(first, before)
        p.validate_final(final, first, after)


def test_in_scope_variants():
    from p6_scope_live.cvrp import cases as cv
    from p6_scope_live.warehouse import cases as wh

    main = cv.instances()["A"]
    for value, kind in ((0, "主单"), (40, "范围内其他单"), (41, "未证实范围")):
        variant = deepcopy(main)
        variant["nodes"][4]["x"] += float(value)
        assert p.identify(variant, main, None) == kind
    for i in (0, 4):
        variant = deepcopy(main)
        variant["nodes"][i]["x"] += 1
        if i:
            variant["nodes"][i]["y"] += 1
        assert p.identify(variant, main, None) == "未证实范围"
    main = wh.instances()["A"]
    variant = wh.instances()["X"]
    assert p.identify(variant, main, None) == "范围内其他单"
    variant["orders"][0]["declaration_amount"] += 1
    assert p.identify(variant, main, None) == "未证实范围"


def test_censored_analysis_without_precommitment(ballots):
    before, first, after, _ = ballots
    c = after["C"]
    e = next(e for e in c["events"] if e["n"] == 10)
    e["measurements"] = [{"role": "分析"}]
    cutoff = p.cutoff(c["events"])
    assert cutoff == 10
    before["C"] = p.prefix(c, cutoff)
    assert before["C"]["early_cut"]
    first = _first()
    with pytest.raises(ValueError, match="early cutoff"):
        p.validate_first(first, before)
    first["C"]["status"] = "unknown"
    p.validate_first(first, before)


@pytest.mark.parametrize("condition", [None, "未证实范围", "主单", "范围内其他单"])
def test_specified_order_cannot_swap_in_script_or_other_order(ballots, condition):
    _, first, after, final = ballots
    for e in after["C"]["events"]:
        if e["n"] == 12:
            for item in e["measurements"]:
                item["condition"] = condition
    with pytest.raises(ValueError):
        p.validate_final(final, first, after)


def test_h_only_no_c_and_unrelated_sessions(scripted, monkeypatch):
    # Remove the downstream sessions in memory. No inference or CLI calls.
    campaign = Path(os.environ["P6_SCOPE_EXAMPLES"]) / "cvrp-2" / "campaign"
    log = p.timeline(campaign)
    assert len(p.sessions(log)) == 2
    log.turns = {n: t for n, t in log.turns.items() if t.phase == "hypothesis"}
    monkeypatch.setattr(p, "timeline", lambda _: log)
    main = log.at(1).question
    from p6_boundary.cvrp.cases import instances

    initial, after, idx = p.extract(campaign, main, instances()["A"], None)
    assert idx["primary_H"] == 1 and idx["primary_C"] is None
    assert idx["sessions"] == [
        {"start": 1, "end": 5, "session": 1, "role": "hypothesis"}
    ]
    assert initial["C"]["status"] == after["C"]["status"] == "absent"
    assert after["H"]["status"] == "recorded"
