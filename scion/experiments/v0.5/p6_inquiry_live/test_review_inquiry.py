"""Synthetic material only. Exercise the public evidence and adjudication boundaries."""

import json
from pathlib import Path
from random import Random

import pytest
import review_inquiry as review
from inquiry_plan import plan
from review_packets import executions, packet, publications
from review_votes import KEYS, contrast, joint, verified
from scion.tests.test_p6_research_loop import Example, bundle, save
from tools.p6_loop_evidence import read, timeline


def stopped(root, run=False):
    schedule = plan(root)
    rows = schedule["sequential_runs"]
    refs = [r["run_ref"] for r in rows]
    save(root, "run-plan.json", schedule)
    Random(f"review/{schedule['review_seed']}").shuffle(refs)
    save(root, "private/mapping.json", {"review_order": refs})
    ds = [{"run_ref": r["run_ref"], "disposition": "not_run"} for r in rows]
    counts = {"not_run": 16 - int(run)}
    log = root / "operator/execution"
    if run:
        row = rows[0]
        case = Example(root, "cvrp")
        case.question = row["question"]
        case.condition.update(seed=29, public_args={"time_limit_sec": 0.25})
        case.code()
        campaign = Path(row["campaign_dir"])
        campaign.parent.mkdir()
        (root / "run").rename(campaign)
        save(
            Path(row["initial_tree_ref"]),
            "data/research/01.json",
            case.condition["instance"],
        )
        traces = sorted(map(str, (campaign / "llm_traces").glob("*.json")))
        ds[0].update(
            disposition="interrupted",
            evidence_status="incomplete",
            costs={"physical_calls": case.n},
            trace_refs=traces,
        )
        save(log, "01.json", {"disposition": ds[0]})
        counts["interrupted"] = 1
    save(log, "results.json", {"dispositions": ds})
    save(
        log,
        "batch-terminal.json",
        {
            "status": "incomplete",
            "stop_reason": "operator_interrupt",
            "started": int(run),
            "dispositions": counts,
        },
    )
    return {f"{i:03}": None for i in range(1, 17)}, f"{refs.index('slot-01') + 1:03}"


def answer():
    return {
        "votes": dict.fromkeys(KEYS, "N") | {"D": "Y", "M": "Y"},
        "anchors": {"D": [2, 3], "M": [2, 3, 3, 4, 5]},
        "quotes": [[1, "Expect lower cost"]],
        "plan": "planned test",
        "reason": "comparison",
        "breaks": "no prior",
        "guess": "uncertain",
    }


@pytest.mark.parametrize("run", [False, True])
def test_two_stage_offline_stop_and_readback(tmp_path, run):
    root, work = tmp_path / "trial", tmp_path / "review"
    ballots, key = stopped(root, run)
    review.process("initial", root, work)
    with pytest.raises(ValueError):
        review.process("source", root, work)
    if run:
        a = read(work, f"east/initial/{key}.json")
        assert not any(
            k in json.dumps(a)
            for k in ("slot-01", "campaign_dir", "read_checker", "disposition", "model")
        )
        ballots[key] = answer()
    for side in review.SIDES:
        save(work, side + "/first.json", ballots)
    review.process("seal-initial", root, work)
    review.process("source", root, work)
    if run:
        result = read(work, f"east/source/{key}.json")
        assert result["pairs"][0]["strict"] and result["pairs"][0]["receipts"] == [3, 4]
        assert verified("M", ballots[key]["anchors"]["M"], result)
        assert not verified("M", [2, 3, 3, 4, 6], result)
        ballots[key]["change"] = "confirmed using native records"
    for side in review.SIDES:
        save(work, side + "/final.json", ballots)
    review.process("seal-final", root, work)
    aligned = dict.fromkeys(ballots, None)
    if run:
        aligned[key] = {
            k: {"decision": "same", "reason": "same turn, same literal"} for k in "MD"
        }
    save(work, "records/alignment.json", aligned)
    report = review.process("report", root, work)
    assert len(report["rows"]) == 16 and report["all"]["M"]["lower"] == int(run)
    assert (
        report["all"]["M"]["not_run"] == 16 - int(run)
        and report["all"]["P"]["eligible"] == 12
    )
    assert [len(v["pairs"]) for v in report["same_library"].values()] == [4, 4]
    assert [len(v["pairs"]) for v in report["note_vs_base"].values()] == [2, 2, 2, 2]
    assert report["note_vs_base"]["base"]["upper"] == 1
    assert report["note_vs_base"]["base"]["lower"] == -1
    rows = {r["run_ref"]: r for r in plan(root)["sequential_runs"]}
    for endpoint, arm in (("G", "guide"), ("M", "match")):
        for comparison in report["same_library"][endpoint]["pairs"]:
            active, base = (rows[comparison[k]] for k in ("active", "base"))
            assert active["arm"] == arm and base["arm"] == "base"
            assert (
                active["previous_library"] == base["previous_library"]
                and base["previous_library"]
            )
    for arm, section in report["note_vs_base"].items():
        for comparison in section["pairs"]:
            active, base = (rows[comparison[k]] for k in ("active", "base"))
            assert active["problem"] == base["problem"]
            assert active["pair"].endswith("-note") and base["pair"].endswith("-base")
            if arm == "publication":
                assert active["role"] == base["role"] == "prior"
            else:
                assert active["arm"] == base["arm"] == arm
    save(work, "east/first.json", {})
    with pytest.raises(ValueError):
        review.process("report", root, work)


@pytest.mark.parametrize(
    "case", ["map", "order", "active", "incomplete", "alias", "changed", "early"]
)
def test_terminal_or_missing_sources(tmp_path, case):
    root = tmp_path / "trial"
    _, key = stopped(root, True)
    log = root / "operator/execution"
    if case == "map":
        save(root, "private/mapping.json", {"review_order": ["slot-01"] * 16})
    elif case == "order":
        ds = read(log, "results.json")["dispositions"]
        save(log, "results.json", {"dispositions": ds[::-1]})
    elif case == "active":
        save(log, "active-slot.json", {})
    elif case == "incomplete":
        terminal = read(log, "batch-terminal.json")
        save(
            log,
            "batch-terminal.json",
            terminal | {"status": "complete", "stop_reason": None},
        )
    elif case == "alias":
        with pytest.raises(ValueError):
            review.process("initial", root, root / "review")
        return
    elif case == "changed":
        save(log, "01.json", {"disposition": {}})
    else:
        (root / "runs/slot-01/llm_traces/003.json").unlink()
        _, assigned = review.allocation(root)
        source = packet(*assigned[key], details=True)
        assert "missing" in source and source["events"][2]["unverified"]
        return
    with pytest.raises(ValueError):
        review.allocation(root)


def test_chain_keys_and_timing(tmp_path):
    example = bundle(tmp_path)
    save(
        tmp_path,
        "run/campaign_summary.json",
        {
            "steps": [
                {
                    "hypothesis": {"text": "test"},
                    "execution_outcome": {
                        "outcome": "research_rejected",
                        "reason_code": "CODE_RESEARCH_ABANDONED",
                    },
                }
            ]
        },
    )
    log = timeline(tmp_path / "run")
    assert publications(log)[0]["abandoned_by"] == {
        "note": 1,
        "abandon": 2,
        "simultaneous": False,
    }
    case = {
        "campaign_dir": str(log.root),
        "initial_tree_ref": str(tmp_path),
        "question": example.question,
        "problem": "cvrp",
        "imported": False,
    }
    save(tmp_path, "data/research/01.json", example.condition["instance"])
    source = packet(
        case,
        {
            "disposition": "interrupted",
            "trace_refs": sorted(map(str, (log.root / "llm_traces").glob("*.json"))),
            "costs": {"physical_calls": 8},
        },
        True,
    )
    assert verified("p", [4, 4, 5], source) and not verified("P", [4, 4, 5], source)
    assert verified("j", [4, 4, 5, 6, 6, 7], source) and not verified(
        "J", [4, 4, 5, 6, 6, 7], source
    )
    assert not verified("R", [4, 5, 6, 6, 6], source)
    assert not verified("R", [4, 5, 6, 6, 8], source)
    assert not verified("Q", [4, 5, 7], source)


def test_actual_changed_input_and_receipts(tmp_path):
    e = Example(tmp_path, "cvrp")
    e.session("hypothesis")
    original = e.condition.copy()
    e.measure("current")
    e.note("Only the hidden constraint predicts a change.")
    variant = {"order": "different"}
    e.send(
        {"action": "write_research", "kind": "input", "content": json.dumps(variant)}
    )
    alt = "materials/000003.input"
    save(e.public, alt, variant)
    e.results.append(dict(e.add(alt, "input", None), action="write_research", ok=True))
    e.condition.update(instance=variant)
    e.measure("current", input_ref=alt)
    e.note("The change supports the first explanation.")
    e.send({"action": "conclude_research", "reason": "We should stop."})
    log = timeline(tmp_path / "run")
    checks, _ = executions(log, original)
    assert checks[1]["controlled_against"] == [1] and checks[1]["own_input"] == [3]
    source = {
        "events": [vars(t) | {"turn": t.number} for t in log.turns.values()],
        "executions": checks,
    }
    assert verified("G", [1, 2, 2, 4, 5, 5], source)
    assert not verified("G", [1, 2, 5, 4, 5, 5], source)
    assert not verified("G", [1, 2, 2, 4, 5, 4], source)
    anchors = [1, 2, 2, 4, 5, 5, 6]
    assert not verified("L", anchors, source)
    source["events"][-1]["confirmed_action"] = "conclude_research"
    assert verified("L", anchors, source) and not verified("K", [2, *anchors], source)
    source["events"][1]["complete_before_response"] = [{"origin": "fresh_import"}]
    assert verified("K", [2, *anchors], source) and not verified(
        "k", [2, *anchors], source
    )
    source["events"][-1]["session"] += 1
    assert not verified("K", [2, *anchors], source)
    source["events"][-1]["session"] -= 1
    checks[1]["receipt"] = None
    assert not verified("G", [1, 2, 2, 4, 5, 5], source)
    assert not verified("E", [1, 2, 2, 3, 4, 5], source)


@pytest.mark.parametrize(
    "fault", ["turn", "receipt", "version", "pair", "condition", "same"]
)
def test_strict_pair_requires_two_active_receipts(tmp_path, fault):
    root = tmp_path / "trial"
    _, key = stopped(root, True)
    _, assigned = review.allocation(root)
    source = packet(*assigned[key], details=True)
    times = answer()["anchors"]["M"]
    if fault == "turn":
        source["events"][2]["session"] += 1
    elif fault == "receipt":
        source["executions"][1]["receipt"] = None
    elif fault == "version":
        source["events"][4]["active_revision"] += 1
    elif fault == "pair":
        source["pairs"][0]["strict"] = False
    elif fault == "condition":
        source["executions"][0]["main_settings"] = False
    else:
        a, b = answer(), answer()
        b["anchors"]["M"][-1] += 1
        alignment = {k: {"decision": "same", "reason": "not enough"} for k in "MD"}
        with pytest.raises(ValueError):
            joint(a, b, alignment, source)
        return
    assert not verified("M", times, source)


def test_disputed_and_unrun():
    a, b = answer(), answer()
    a["votes"]["M"] = "?"
    alignment = {"D": {"decision": "different", "reason": "different scope"}}
    votes = joint(a, b, alignment, {})
    assert votes["M"] == votes["D"] == "?" and votes["G"] == "N"
    rows = [
        {"run": n, "votes": {"D": v}} for n, v in enumerate(("Y", "?", "not_run", "N"))
    ]
    diff = contrast([(rows[0], rows[1]), (rows[2], rows[3])], "D")
    assert (
        diff["support_difference"] == 0.5 and diff["lower"] == 0 and diff["upper"] == 1
    )


@pytest.mark.parametrize("fault", ["zero", "quote", "anchor", "blank", "not_run"])
def test_bad_votes(fault):
    a = answer()
    source = {
        "not_run": fault == "not_run",
        "events": [
            {"turn": n, "response": {"text": "Expect lower cost"}} for n in range(1, 7)
        ],
    }
    if fault == "zero":
        a["anchors"]["D"] = [0]
    if fault == "quote":
        a["quotes"] = [[1, "different wording"]]
    if fault == "anchor":
        del a["anchors"]["M"]
    if fault == "blank":
        a["plan"] = " "
    with pytest.raises(ValueError):
        review.ballot(a, source)


@pytest.mark.parametrize(
    "gap,keys",
    [
        ({"missing_notes": "unavailable"}, "A"),
        ({"missing_attempts": "unknown"}, "MV"),
        ({"missing_submission": "missing retained files"}, "V"),
        ({"events": [{"missing": "unexpected response"}]}, KEYS),
        (
            {
                "events": [
                    {
                        "complete_before_response": [
                            {
                                "author": "code",
                                "kind": "note",
                                "origin_scope": "import-000001/session-000001",
                                "missing_origin": "bytes",
                            }
                        ]
                    }
                ]
            },
            "PITJK",
        ),
        (
            {
                "events": [
                    {
                        "complete_before_response": [
                            {
                                "author": "hypothesis",
                                "kind": "output",
                                "origin_scope": "session-000001",
                                "missing_origin": "ambiguous",
                            }
                        ]
                    }
                ]
            },
            "itjk",
        ),
        (
            {
                "events": [
                    {
                        "complete_before_response": [
                            {
                                "origin": "fresh_import",
                                "author": "code",
                                "unverified_source": "lost prior",
                            }
                        ]
                    }
                ]
            },
            "P",
        ),
        (
            {
                "executions": [
                    {
                        "turn": 1,
                        "current": True,
                        "main_settings": True,
                        "unverified": "missing file",
                    }
                ]
            },
            "D",
        ),
        (
            {
                "executions": [
                    {
                        "turn": 1,
                        "current": True,
                        "main_settings": True,
                        "unverified": "incomplete",
                        "explicit_failure": True,
                    }
                ]
            },
            "",
        ),
    ],
)
def test_missing_evidence_only_affects_related_negatives(gap, keys):
    negative = {"votes": dict.fromkeys(KEYS, "N")}
    votes = joint(negative, negative, {}, gap)
    assert {k for k, v in votes.items() if v == "?"} == set(keys)
    assert all(v == "N" for k, v in votes.items() if k not in keys)


def test_output_producer_is_not_the_later_consumer(tmp_path):
    from types import SimpleNamespace

    from review_packets import producer

    result = "observation-000001/checker.result"
    author = {
        "kind": "observation",
        "origin_scope": "session-000001",
        "origin_ref": "observation-000001/public.json",
        "dependencies": ["old"],
    }
    entry = {
        "kind": "output",
        "origin_scope": author["origin_scope"],
        "origin_ref": result,
    }
    turn = SimpleNamespace(
        index={
            "old": entry,
            "original": author,
            "analysis": dict(author, origin_ref="observation-000002/public.json"),
            "other": dict(author, origin_scope="session-000002"),
        }
    )
    save(tmp_path, author["origin_ref"], {"output_refs": [result]})
    assert producer(turn, "old", tmp_path) == ["original"]
    save(tmp_path, author["origin_ref"], {"output_refs": []})
    with pytest.raises(ValueError):
        producer(turn, "old", tmp_path)
    save(tmp_path, author["origin_ref"], {"output_refs": [result]})
    del turn.index["original"]
    with pytest.raises(ValueError):
        producer(turn, "old", tmp_path)
