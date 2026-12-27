"""Post-run C calibration. Do not execute any of the evidence or inspect previous votes."""

import argparse
import json
from collections import Counter
from difflib import unified_diff
from pathlib import Path
from random import Random

from p6_inquiry_review.delivery import execution, version
from p6_loop_live.packet_loop import clean, feedback
from tools.p6_loop_evidence import binary, read, require, same, timeline
from tools.p6_research_loop import acted

SIDES = ("north", "south")
RULES = Path(__file__).with_name("rules.md")
ITEMS = ("diagnosis", "repair", "conflict", "revision", "isolated")


def revisions(log):
    """All consecutive measured revisions within a C. No outcome or direction filter."""
    previous = {}
    pairs = []
    for turn in log.turns.values():
        if turn.phase != "code" or turn.response.get("source_role") != "draft":
            continue
        if turn.response.get("mode") != "subject_run":
            continue
        draft = execution(log, turn)
        older = previous.get(turn.session)
        if older and older.turn.state["draft_revision"] < turn.state["draft_revision"]:
            changes = [
                t.number
                for t in log.turns.values()
                if older.receipt
                and older.receipt <= t.number < turn.number
                and turn.session == t.session
                and t.response.get("action") == "revise"
                and log.after(t).state_delta[0].get("ok") is True
                and acted(log, t) == "revise"
            ]
            if changes and draft.receipt:
                pairs.append((older, changes, draft))
        previous[turn.session] = draft
    return pairs


def panel(log, before, changes, after):
    runs = [before, after]
    start = next(
        t
        for t in log.turns.values()
        if t.phase == "hypothesis" and t.response.get("mode") == "subject_run"
    )
    original = execution(log, start)
    require(all(version(original, m) for m in runs), "unverified draft source")
    require(before.subject.keys() == after.subject.keys(), "unexpected file set")
    patch = {}
    for key in sorted(before.subject):
        a, b = (m.subject[key] for m in runs)
        if a != b:
            patch[key] = "\n".join(
                unified_diff(
                    a.decode().splitlines(), b.decode().splitlines(), lineterm=""
                )
            )
    require(patch, "identical implementation")
    events = []
    for t in log.turns.values():
        if t.session != before.turn.session:
            continue
        require(t.ok and t.phase == "code", "incomplete C")
        e = {
            "turn": t.number,
            "session": t.session,
            "active": t.state["draft_revision"],
            "feedback": list(feedback(t, True)),
            "response": t.response,
        }
        if t.state["turn_index"] == 0:
            e["approved_hypothesis"] = t.approved
        if t.response.get("action") == "revise":
            e["accepted"] = log.after(t).state_delta[0]["ok"]
            if e["accepted"]:
                acted(log, t)
        if t.response.get("mode") == "analysis":
            result = log.after(t).public_delta[0]
            if (
                result.get("execution") == "completed"
                and result.get("capture") == "complete"
            ):
                (ref,) = [
                    s for s in result["output_refs"] if s.endswith("/analysis.result")
                ]
                e["analysis_received"] = log.receipt(t, ref)
        events.append(e)

    def shared(m):
        return {k: v for k, v in m.condition.items() if k != "limits"}

    require(
        same(shared(before), shared(after)) and before.source == after.source,
        "not the same solver assignment",
    )
    result = {
        "events": events,
        "measurements": [
            {
                "turn": m.turn.number,
                "receipt": m.receipt,
                "revision": m.turn.state["draft_revision"],
                "limits": m.budgets,
                "objective": m.objective,
            }
            for m in runs
        ],
        "condition": shared(before),
        "same_limits": same(before.budgets, after.budgets),
        "accepted_between": changes,
        "diff": patch,
    }
    return clean(result)


def packets(study):
    terminal = read(study, "operator/execution/batch-terminal.json")
    require(
        terminal["status"] == "complete" and terminal["started"] == 16, "unclosed batch"
    )
    cases = {}
    for i in range(1, 17):
        log = timeline(study / f"runs/slot-{i:02d}")
        for pair in revisions(log):
            require(i not in cases, "multiple interventions per slot")
            cases[i] = panel(log, *pair)
    require(sorted(cases) == [1, 6, 8, 10, 16], "different sample")
    order = list(cases)
    Random("revision-calibration-01").shuffle(order)
    return {f"case-{j}": (slot, cases[slot]) for j, slot in enumerate(order, 1)}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(
            value
            if isinstance(value, bytes)
            else json.dumps(
                value, ensure_ascii=False, indent=2, allow_nan=False
            ).encode()
        )
    path.chmod(0o400)


def publish(root, cases):
    root.mkdir(mode=0o700)
    write(root / "map.json", {k: s for k, (s, _) in cases.items()})
    for side in SIDES:
        write(root / side / "rules.md", RULES.read_bytes())
        for key, (_, data) in cases.items():
            write(root / side / "cases" / (key + ".json"), data)


def contains(value, quote):
    if isinstance(value, dict):
        return any(contains(v, quote) for v in value.values())
    if isinstance(value, list):
        return any(contains(v, quote) for v in value)
    return isinstance(value, str) and quote in value


def check_witness(key, ts, case):
    """Physical prerequisites only. No attempt to infer semantics from a keyword."""
    ev = {t["turn"]: t for t in case["events"]}
    require(
        all(type(n) is int and n in ev for n in ts)
        and len({ev[n]["session"] for n in ts}) == 1,
        "unknown turn or mixed session",
    )
    a, b = case["measurements"]
    head, tail = [a["turn"], a["receipt"]], [b["turn"], b["receipt"]]
    require(
        all(type(n) is int and n in ev for n in head + tail)
        and head[0] < head[1] < tail[0] < tail[1],
        "missing result",
    )
    for m in (a, b):
        turn = ev[m["turn"]]
        require(
            turn["active"] == m["revision"]
            and turn["response"].get("mode") == "subject_run"
            and turn["response"].get("source_role") == "draft",
            "wrong measured version",
        )
    if key in {"conflict", "revision"}:
        require(ts[1:3] == head and ts[0] < head[0], "no prior prediction")
        if key == "conflict":
            require(len(ts) == 3, "bad conflict")
        else:
            require(
                len(ts) == 5
                and head[1] <= ts[3] < ts[4]
                and ts[4] in (case["accepted_between"] + [b["turn"]]),
                "no later action",
            )
        return
    require(
        ts[:2] == head and ts[-2:] == tail and ts[-3] in case["accepted_between"],
        "wrong intervention",
    )
    change = ts[-3]
    require(
        ev[change]["response"]["action"] == "revise"
        and ev[change].get("accepted") is True
        and head[1] <= change < tail[0]
        and ev[change]["active"] == a["revision"]
        and b["revision"] == a["revision"] + 1
        and ev[tail[0]]["active"] == b["revision"],
        "wrong draft",
    )
    if key == "isolated":
        require(len(ts) == 5 and case["same_limits"], "budget changed")
        return
    require(len(ts) == 7 and head[1] <= ts[2] < ts[3] <= change, "wrong evidence order")
    act, receipt = ev[ts[2]], ev[ts[3]]
    if key == "diagnosis":
        require(
            act["response"].get("mode") == "analysis"
            and act.get("analysis_received") == ts[3],
            "analysis not received",
        )
    elif key == "repair":
        require(
            act["response"]["action"] == "test_patch"
            and ts[3] == ts[2] + 1
            and any(
                f.get("action") == "test_patch"
                and f.get("draft_revision") == a["revision"]
                and "failed" in (f.get("outcome"), f.get("falsifier_outcome"))
                for f in receipt["feedback"]
            ),
            "missing failure",
        )
    else:
        raise ValueError("unknown criterion")


def check_vote(item, case):
    ev = {t["turn"]: t for t in case["events"]}
    for field in ["plan", "limits"]:
        require(isinstance(item[field], str) and item[field].strip(), "review context")
    require(len({t for t, _ in item["quotes"]}) >= 2, "missing citations")
    for t, q in item["quotes"]:
        require(
            type(t) is int
            and t in ev
            and isinstance(q, str)
            and len(q.strip()) >= 2
            and contains(ev[t], q),
            "incorrect citation",
        )
    for key in ITEMS:
        row = item[key]
        require(
            row["vote"] in ("Y", "N", "?")
            and isinstance(row["why"], str)
            and row["why"].strip()
            and isinstance(row["turns"], list),
            "invalid review",
        )
        if row["vote"] == "Y":
            check_witness(key, row["turns"], case)
        else:
            require(row["turns"] == [], "unexpected anchors")
    if item["revision"]["vote"] == "Y":
        require(
            item["conflict"]["turns"] == item["revision"]["turns"][:3],
            "different prediction",
        )


def verify(root, cases):
    require(
        read(root, "map.json") == {k: s for k, (s, _) in cases.items()}, "wrong sample"
    )
    votes = {}
    for side in SIDES:
        require(binary(root, side + "/rules.md") == RULES.read_bytes(), "rule drift")
        rows = read(root, side + "/ballot.json")
        require(rows.keys() == cases.keys(), "missing ballot")
        for k, (_, data) in cases.items():
            require(
                same(read(root, side + "/cases/" + k + ".json"), data), "packet drift"
            )
            check_vote(rows[k], data)
        votes[side] = rows
    return votes


def combine(a, b, alignment):
    result = {}
    positive = {k for k in ITEMS if a[k]["vote"] == b[k]["vote"] == "Y"}
    require(positive == alignment.keys(), "wrong comparisons")
    for k in ITEMS:
        result[k] = "?"
        if k in positive:
            comparison = alignment[k]
            require(
                comparison["state"] in ("same", "different", "unknown")
                and comparison["reason"].strip(),
                "missing comparison",
            )
            if comparison["state"] == "same":
                require(a[k]["turns"] == b[k]["turns"], "witnesses differ")
                result[k] = "Y"
        elif a[k]["vote"] == b[k]["vote"] == "N":
            result[k] = "N"
    if result["revision"] == "Y" and result["conflict"] != "Y":
        result["revision"] = "?"
    return result


def report(cases, votes, alignment):
    require(set(alignment) == set(cases), "alignment coverage")
    a, b = (votes[side] for side in SIDES)
    results = {
        slot: combine(a[k], b[k], alignment[k]) for k, (slot, _) in cases.items()
    }
    return {
        "rows": dict(sorted(results.items())),
        "counts": {key: Counter(v[key] for v in results.values()) for key in ITEMS},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["publish", "check", "report"])
    parser.add_argument("study", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    study, folder = args.study.resolve(), args.folder.resolve()
    require(not folder.is_relative_to(study), "separate calibration folder")
    cases = packets(study)
    if args.stage == "publish":
        publish(folder, cases)
    else:
        votes = verify(folder, cases)
        if args.stage == "report":
            print(
                json.dumps(
                    report(cases, votes, read(folder, "alignment.json")), indent=2
                )
            )
