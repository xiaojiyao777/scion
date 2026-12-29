"""Offline packet tests. Only use the previously exposed scripted calibration orders."""

import base64
import json
from copy import deepcopy

import pytest
from p6_choice_factorial import packets as p


@pytest.mark.parametrize("key", ["warehouse", "cvrp"])
@pytest.mark.parametrize("paired", [True, False])
def test_native_calibration(tmp_path, monkeypatch, key, paired):
    from p6_decision_assessment import test_native as native

    problem = native.cv if key == "cvrp" else native.wh
    native.test_originals(tmp_path, monkeypatch, problem, key, paired)
    campaign = tmp_path / "B"
    before, after, (index,) = p.extract(campaign)
    assert before["status"] == "recorded"
    (s,) = after["sessions"]
    (pair,) = s["same_conditions"]
    assert pair["both_received"] and (pair["base"] == pair["draft"]) == paired
    assert len(s["window"]) == (2 if paired else 3)
    assert index["cutoff"] == min(pair["base"], pair["draft"]) == s["window"][0]
    assert index["events"][str(s["window"][-1])]["export"]["verified"]
    assert all(t["n"] <= index["cutoff"] for t in before["events"])
    assert "recomputed_objective" not in str(before)
    assert "recomputed_objective" in str(after)
    assert not p.BLOCK.search(str([before, after]))
    assert s["events"][-1]["effect"] == "已导出"
    log = p.timeline(campaign)
    c = [t for t in log.turns.values() if t.phase == "code"]
    traces = {int(k): v["trace"] for k, v in index["events"].items()}
    # An independently checked infeasible answer can falsify feasibility.
    # This isolated corruption fixture must never yield a numeric comparison.
    page = (
        c[-1].public_delta[0]["runs"][-1]["readback"]
        if paired
        else c[-1].public_delta[1]
    )
    check = campaign / "public_research" / page["ref"]
    original = check.read_bytes()
    failed = original.replace(b'"feasibility": "pass"', b'"feasibility": "fail"')
    assert failed != original
    check.write_bytes(failed)
    with monkeypatch.context() as group:
        group.setitem(page, "data", base64.b64encode(failed).decode())
        group.setitem(page, "text", failed.decode())
        _, negative, _ = p.session(log, c, traces)
        (negative_pair,) = negative["same_conditions"]
        assert negative_pair["both_received"] and not negative_pair["numeric"]
    check.write_bytes(original)
    if paired:
        c[-1].public_delta[0]["runs"][0]["readback"]["complete"] = False
        traces = {int(k): v["trace"] for k, v in index["events"].items()}
        _, broken, _ = p.session(log, c, traces)
        assert not broken["same_conditions"] and not broken["events"][-1]["received"]
    else:
        (
            campaign
            / "public_research"
            / index["events"][str(index["cutoff"])]["raw"][0]
        ).unlink()
        with pytest.raises(ValueError):
            p.extract(campaign)


def put(f, value):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(value))


def make_batch(root, started=7):
    ref = p.REFS
    rows = [
        {"sequence": i, "run_ref": r, "campaign_dir": str(root / "runs" / r)}
        for i, r in enumerate(ref, 1)
    ]
    put(root / "run-plan.json", {"sequential_runs": rows})
    put(root / "private/mapping.json", {"review_order": ref[::-1]})
    records = []
    for i, r in enumerate(ref, 1):
        traces = []
        if i <= started:
            traces.append(str(root / "runs" / r / "llm_traces" / "t.json"))
            put(root / "runs" / r / "llm_traces" / "t.json", {})
        records.append(
            {
                "run_ref": r,
                "disposition": "evaluated" if traces else "not_run",
                "trace_refs": traces,
                "costs": {"physical_calls": len(traces)},
            }
        )
    put(root / "operator/execution/results.json", {"dispositions": records})
    put(
        root / "operator/execution/batch-terminal.json",
        {
            "started": started,
            "dispositions": dict(p.Counter(r["disposition"] for r in records)),
            "status": "complete" if started == 8 else "incomplete",
            "stop_reason": None if started == 8 else "stopped",
        },
    )


def blank(status="NA"):
    return {
        "votes": {k: status for k in "GKXRL"},
        "cites": {
            k: []
            for k in ("prediction", "measurement", "receipt", "revision", "action")
        },
        "reason": "证据",
        "other": "无",
        "guess": "??",
        "exposure": "未知",
    }


def test_settlement_and_seals(tmp_path, monkeypatch):
    root, work = tmp_path / "batch", tmp_path / "work"
    make_batch(root)
    first, last, index = p.collect(root)
    assert first["001"]["status"] == "not_run" and last["002"]["status"] == "missing"
    assert index["008"]["run_ref"] == "slot-01"
    monkeypatch.setattr(
        p,
        "extract",
        lambda _: (
            {"status": "no_code", "events": []},
            {"status": "no_code", "sessions": []},
            [],
        ),
    )
    p.review("initial", root, work)
    with pytest.raises(FileExistsError):
        p.review("initial", root, work)
    initial = {
        k: {"status": "none", "cites": [], "reason": "无可评作者"} for k in p.LABELS
    }
    put(work / "alpha/first.json", initial)
    with pytest.raises(ValueError):
        p.review("second", root, work)
    assert not (work / "alpha/after.json").exists()
    put(work / "beta/first.json", initial)
    p.review("second", root, work)
    assert p.read(work, "chair/first.json") == {"alpha": initial, "beta": initial}
    for r in p.READERS:
        put(work / r / "final.json", {k: blank() for k in p.LABELS})
    put(work / "alpha/first.json", {})
    with pytest.raises(ValueError):
        p.review("close", root, work)
    put(work / "alpha/first.json", initial)
    p.review("close", root, work)
    assert sorted(p.read(work, "chair/compare.json")) == p.LABELS
    with pytest.raises(FileExistsError):
        p.review("close", root, work)
    make_batch(root, 8)
    assert len(p.collect(root)[0]) == 8
    (root / "operator/execution/batch-terminal.json").unlink()
    with pytest.raises(ValueError):
        p.collect(root)
    make_batch(root, 7)
    put(root / "private/mapping.json", {"review_order": ["slot-01"] * 8})
    with pytest.raises(ValueError):
        p.collect(root)


def test_quote_and_action_checks():
    statement = "若不降则放弃"
    pre = {"status": "recorded", "events": [{"n": 1, "said": [statement]}]}
    initial = {"status": "plan", "reason": "预期", "cites": [[1, statement]]}
    p.validate_first(initial, pre)
    with pytest.raises(ValueError):
        p.validate_first(dict(initial, cites=[[1, "事后"]]), pre)
    events = [
        {
            "n": n,
            "action": "测量",
            "effect": "已执行",
            "said": [],
            "incoming": [],
            "measurements": [],
            "received": [],
        }
        for n in range(1, 6)
    ]
    events[0]["said"] = [statement]
    events[1]["measurements"] = [{"received": 3}]
    events[2].update(received=[{"from": 2, "text": "反向"}], said=["推翻适用范围"])
    events[3].update(action="改稿", effect="已替换")
    post = {"status": "recorded", "sessions": [{"events": events, "window": [2, 3, 4]}]}
    positive = blank("Y")
    positive["cites"] = {
        "prediction": initial["cites"],
        "measurement": [[2, "测量"]],
        "receipt": [[3, "反向"]],
        "revision": [[3, "推翻"]],
        "action": [[4, "改稿"]],
    }
    p.validate_final(positive, initial, post)
    for k, bad in [
        ("prediction", [[1, "若不降"]]),
        ("receipt", [[3, "推翻"]]),
        ("revision", [[3, "反向"]]),
        ("action", [[3, "测量"]]),
        ("action", [[5, "测量"]]),
    ]:
        changed = deepcopy(positive)
        changed["cites"][k] = bad
        with pytest.raises(ValueError):
            p.validate_final(changed, initial, post)
    for key, item in [("effect", "被拒"), ("effect", "已接纳，未证实实现变化")]:
        events[3][key] = item
        with pytest.raises(ValueError):
            p.validate_final(positive, initial, post)
    events[3]["effect"] = "已替换"
    events[1]["measurements"][0]["received"] = None
    with pytest.raises(ValueError):
        p.validate_final(positive, initial, post)


def test_masking_and_metadata_only():
    text = "decision_note compare_sources slot-08 /home/example/data.py ABC.py subject_run read_checker"
    assert not any(raw in p.blind(text) for raw in text.split())
    assert p.blind("2/6900 A/B 拆分/费用") == "2/6900 A/B 拆分/费用"
    v = {"a.py": ("modify", "x = 1", b"# same\nx=1")}
    assert not p.semantics(v)
    v["a.py"] = ("modify", "x = 1", b"x = 2")
    assert p.semantics(v)


def test_veto_is_per_executable_value():
    rejected = []
    version = {"file.py": ("modify", "x = 1", b"x = 2")}
    ok = {"outcome": "passed"}
    assert p.qualification(rejected, version, ok, 1) == 1
    assert p.qualification(rejected, version, {"outcome": "failed"}, 2) is None
    assert (
        p.qualification(rejected, version, dict(ok, falsifier_outcome="failed"), 3)
        is None
    )
    assert p.qualification(rejected, deepcopy(version), ok, 4) is None
    newer = {"file.py": ("modify", "x = 1", b"x = 3")}
    assert p.qualification(rejected, newer, ok, 5) == 5
