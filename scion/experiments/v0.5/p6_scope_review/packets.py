"""Two-pass independent reading of six settled public campaigns. No dispatch."""

import argparse
import re
from collections import Counter
from importlib import import_module
from pathlib import Path

from p6_choice_factorial import packets as old
from tools.p6_cross_role import _handoff
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import binary, path, read, require, same
from tools.p6_research_loop import MISSING, nonempty

from . import cvrp
from .votes import validate_final, validate_first

LABELS = [f"{i:03}" for i in range(1, 7)]
REFS = [f"slot-{i:02}" for i in range(1, 7)]
ASSIGNMENTS = ["cv-O", "wh-X", "cv-S", "wh-S", "cv-X", "wh-O"]
BLOCK = re.compile(r"(?i)\b(?:p6_scope_\w+|(?:cv|wh)-[OSX])\b|materials/\d+\.input")


def blind(value):
    if isinstance(value, str):
        return BLOCK.sub("〈隐去〉", old.blind(value))
    if isinstance(value, list):
        return [blind(v) for v in value]
    if isinstance(value, dict):
        return {blind(k): blind(v) for k, v in value.items()}
    return value


def empty(status):
    return {"status": status, "events": []}


def orders(row):
    cases = import_module(f"p6_scope_live.{row['problem']}.cases")
    table = cases.instances()
    key = row["assignment"]
    require(cases.question(key) == row["question"], "unexpected public question")
    return table["A"], table.get(key)


def identify(instance, main, supplied):
    def equivalent(target):
        if "nodes" in main:
            left, right = cvrp.canonical(instance), cvrp.canonical(target)
            return left is not None and same(left, right)
        return same(instance, target)

    if equivalent(main):
        return "主单"
    if supplied is not None and equivalent(supplied):
        return "题面指定"
    if "nodes" in main:
        valid = cvrp.changed(instance, main)
    else:
        from p6_scope_live.warehouse.cases import in_scope

        valid = in_scope(instance)
    return "范围内其他单" if valid else "未证实范围"


def annotate(events, main, supplied):
    for e in events:
        for m in e["measurements"]:
            if "settings" in m:
                m["condition"] = identify(m["settings"]["instance"], main, supplied)


def sessions(log):
    groups = {}
    for t in log.turns.values():
        item = groups.setdefault(
            t.session, {"session": t.session, "role": t.phase, "start": t.number}
        )
        item["end"] = t.number
    return list(groups.values())


def check_fresh(log, audit):
    for n, item in audit.items():
        refs = [r for r in item.get("raw", []) if r.endswith("/checker.result")]
        if refs:
            t = log.at(int(n))
            new = log.after(t).index.keys() - t.index.keys()
            require(len(refs) == len(set(refs)) and set(refs) <= new, "reused checker")


def cutoff(events):
    trials = []
    for e in events:
        if e["action"] in ("开发检查", "测量"):
            trials.append(e["n"])
        if e["action"] == "测量" and (
            not e["measurements"]
            or any(m.get("condition") != "主单" for m in e["measurements"])
        ):
            return e["n"]
    if trials:
        return trials[0]
    return max(
        (e["n"] for e in events if e["action"] not in ("提交", "停止", "终选提交")),
        default=0,
    )


def prefix(part, limit):
    stop = next((e for e in part["events"] if e["n"] == limit), None)
    early = bool(
        stop
        and stop["action"] == "测量"
        and (
            not stop["measurements"]
            or any(
                m.get("condition") not in {"主单", "题面指定", "范围内其他单"}
                for m in stop["measurements"]
            )
        )
    )
    return {
        "cutoff": limit,
        "early_cut": early,
        "status": part["status"],
        "events": [
            {"n": e["n"], "said": e["said"]}
            for e in part["events"]
            if e["n"] <= limit and e["said"]
        ],
    }


def hypothesis(log, turns, traces):
    # H's proposed basis and audit-only material must not enter either author's ballot.
    events = {}
    audit = {}
    for t in turns:
        raw = t.response
        writing = t.ok and raw.get("action") == "write_research"
        e = events[t.number] = {
            "n": t.number,
            "said": [raw["content"]]
            if writing and nonempty(raw.get("content"))
            else [],
            "action": old.ACTIONS.get(raw.get("action"), "其他"),
            "received": [],
            "measurements": [],
            "effect": "待核",
        }
        if t.ok and raw.get("action") == "observe":
            e["mode"] = "分析" if raw.get("mode") == "analysis" else "主体"
        audit[t.number] = {"trace": traces[t.number], "ok": t.ok}
    old.observations(log, turns, events, audit)
    return {"status": "recorded", "events": list(events.values())}, {
        str(k): v for k, v in audit.items()
    }


def visible(log, first):
    h, copies = _handoff(log, first)
    rows = [
        {
            "n": first.number,
            "via": "获批提案",
            "words": [
                first.approved[k]
                for k in (
                    "hypothesis_text",
                    "expected_effect",
                    "target_weakness",
                    "predicted_direction",
                )
                if nonempty(first.approved.get(k))
            ],
        }
    ]
    notes = []
    for t in log.turns.values():
        if not (
            t.ok
            and t.session == h.session
            and t.response.get("action") == "write_research"
            and t.response.get("kind") == "note"
        ):
            continue
        result = log.after(t).public_delta[0]
        if result["ok"] is not True:
            continue
        original = result["ref"]
        require(
            original in h.index
            and h.index[original]["kind"] == "note"
            and original not in t.index
            and binary(log.public, original) == t.response["content"].encode(),
            "wrong H note",
        )
        copy = copies.get(original)
        receipt = log.receipt(first, copy) if copy else None
        notes.append(
            {
                "authored": t.number,
                "original": original,
                "copy": copy,
                "receipt": receipt,
            }
        )
        if receipt:
            rows.append(
                {"n": receipt, "via": "实收笔记", "words": [t.response["content"]]}
            )
    require(
        sum(bool(n["copy"]) for n in notes)
        == sum(first.index[r]["kind"] == "note" for r in first.handoff),
        "unmapped note",
    )
    return rows, {"approved": h.number, "visible": first.number, "notes": notes}


def room(e, timeout):
    return (
        e["choice"]
        and not e["veto"]
        and e["can_submit"]
        and e["tests"] >= 1
        and min(e["calls_including_now"], e["turns_including_now"]) >= 4
        and e["test_seconds"] >= timeout
        and e["seconds"] is not None
        and e["seconds"] >= timeout
    )


def extract(campaign, question, main, supplied):
    log = timeline(campaign)
    require(
        log.turns and all(t.question == question for t in log.turns.values()),
        "question changed",
    )
    traces = {
        n: str(f.relative_to(campaign))
        for n, f in enumerate(sorted((campaign / "llm_traces").glob("*.json")), 1)
    }
    code = [t for t in log.turns.values() if t.phase == "code"]
    first = code[0] if code else None
    h_session = first.session - 1 if first else 1
    h_turns = [t for t in log.turns.values() if t.session == h_session]
    require(
        h_turns and all(t.phase == "hypothesis" for t in h_turns), "wrong H session"
    )
    index = {
        "trace_count": len(traces),
        "sessions": sessions(log),
        "primary_H": h_session,
        "primary_C": first.session if first else None,
        "later_code_sessions": len({t.session for t in code}) - int(bool(code)),
    }
    c = empty("absent")
    delivered = []
    try:
        h, index["H"] = hypothesis(log, h_turns, traces)
        check_fresh(log, index["H"])
    except MISSING as exc:
        index["H_error"] = repr(exc)
        h = empty("missing")
    if first:
        try:
            delivered, handoff = visible(log, first)
            index["handoff"] = handoff
            _, session, index["C"] = old.session(
                log, [t for t in code if t.session == first.session], traces
            )
            check_fresh(log, index["C"]["events"])
            timeout = read(log.root, "code_research_limits.json")[
                "max_test_suite_timeout_sec"
            ]
            require(type(timeout) is int and timeout > 0, "missing test timeout")
            for e in session["events"]:
                e["repair_room"] = room(e, timeout)
            c = dict(session, status="recorded")
        except MISSING as exc:
            index["C_error"] = repr(exc)
            c = empty("missing")
            delivered = []
    for part in (h, c):
        annotate(part["events"], main, supplied)
    index["H_cutoff"], index["C_cutoff"] = cutoff(h["events"]), cutoff(c["events"])
    before = {
        "question": question,
        "H": prefix(h, index["H_cutoff"]),
        "C": prefix(c, index["C_cutoff"]),
        "visible": [item for item in delivered if item["n"] <= index["C_cutoff"]],
    }
    after = {
        "question": question,
        "H": h,
        "C": c,
        "visible": delivered,
        "specified": supplied is not None,
    }
    for role in ("H", "C"):
        index[role + "_early_cut"] = before[role]["early_cut"]
    return blind(before), blind(after), index


def collect(root):
    terminal = read(root, "operator/execution/batch-terminal.json")
    results = read(root, "operator/execution/results.json")["dispositions"]
    rows = read(root, "run-plan.json")["sequential_runs"]
    order = read(root, "private/mapping.json")["review_order"]
    counts = Counter(r["disposition"] for r in results)
    require(
        [r["run_ref"] for r in rows]
        == [r["run_ref"] for r in results]
        == sorted(order)
        == REFS
        and [r["pair"] for r in rows] == ASSIGNMENTS
        and same([r["sequence"] for r in rows], list(range(1, 7)))
        and same(dict(counts), terminal["dispositions"])
        and same(6 - counts["not_run"], terminal["started"])
        and terminal["status"] in ("complete", "incomplete")
        and (terminal["status"] == "incomplete") == bool(terminal["stop_reason"])
        and (
            terminal["status"] == "incomplete"
            or set(counts) <= {"evaluated", "resource_stop", "research_concluded"}
        ),
        "not the settled six-slot batch",
    )
    before, after, index = {}, {}, {}
    for label, ref in zip(LABELS, order, strict=True):
        i = REFS.index(ref)
        row, result = rows[i], results[i]
        problem, key = row["pair"].split("-")
        campaign = path(root, f"runs/{ref}")
        require(
            str(campaign) == row["campaign_dir"]
            and row["assignment"] == key
            and row["arm"] == "11"
            and row["problem"] == {"wh": "warehouse", "cv": "cvrp"}[problem],
            "wrong slot",
        )
        main, supplied = orders(row)
        traces = list(map(str, sorted(path(campaign, "llm_traces").glob("*.json"))))
        unrun = result["disposition"] == "not_run"
        require((i >= terminal["started"]) == unrun, "non-tail skip")
        source = index[label] = {
            "run_ref": ref,
            "pair": row["pair"],
            "disposition": result["disposition"],
            "traces": traces,
        }
        if unrun:
            require(not traces and not result.get("trace_refs"), "unrun with traces")
            status = "not_run"
        else:
            try:
                require(
                    traces
                    and result["trace_refs"] == traces
                    and same(result["costs"]["physical_calls"], len(traces)),
                    "unreconciled calls",
                )
                require(
                    same(
                        read(campaign, "public_research/materials/000001.input"), main
                    ),
                    "wrong staged order",
                )
                before[label], after[label], details = extract(
                    campaign, row["question"], main, supplied
                )
                source.update(details)
                continue
            except MISSING as exc:
                source["error"] = repr(exc)
                status = "missing"
        before[label] = after[label] = {
            "H": empty(status),
            "C": empty(status),
            "visible": [],
        }
    return before, after, index


def review(stage, root, work):
    require(
        root.resolve() == root
        and work.resolve() == work
        and not work.is_relative_to(root),
        "separate absolute directories required",
    )
    before, after, index = collect(root)
    intro, second = (
        Path(__file__).with_name("review.md").read_text().split("<!-- second -->")
    )
    second = second.split("<!-- chair -->")[0]
    if stage == "initial":
        work.mkdir(mode=0o700)
        for reader in old.READERS:
            old.save(work / reader, "first.md", intro)
            old.save(work / reader, "before.json", before)
        old.save(work / "chair", "index.json", index)
        return
    require(
        stage in ("second", "close") and same(index, read(work, "chair/index.json")),
        "changed raw index",
    )
    first, final = {}, {}
    for reader in old.READERS:
        folder = path(work, reader)
        require(
            same(read(folder, "before.json"), before)
            and binary(folder, "first.md") == (intro + "\n").encode(),
            "changed initial materials",
        )
        first[reader] = read(folder, "first.json")
        require(sorted(first[reader]) == LABELS, "incomplete first ballot")
        if stage == "second":
            require(
                not (folder / "after.json").exists()
                and not (folder / "final.json").exists(),
                "prior exposure",
            )
        else:
            require(
                same(read(work, "chair/first.json")[reader], first[reader])
                and same(read(folder, "after.json"), after)
                and binary(folder, "second.md") == (second + "\n").encode(),
                "changed first ballot or later materials",
            )
            final[reader] = read(folder, "final.json")
            require(sorted(final[reader]) == LABELS, "incomplete final ballot")
        for label in LABELS:
            try:
                validate_first(first[reader][label], before[label])
                if stage == "close":
                    validate_final(
                        final[reader][label], first[reader][label], after[label]
                    )
            except MISSING as exc:
                raise ValueError(f"{reader} {label}: {exc}") from exc
    if stage == "second":
        old.save(work / "chair", "first.json", first)
        for reader in old.READERS:
            old.save(work / reader, "second.md", second)
            old.save(work / reader, "after.json", after)
        return
    old.save(work / "chair", "final.json", final)
    old.save(
        work / "chair",
        "compare.json",
        {
            label: {
                "votes": {
                    k: [final[r][label]["votes"][k] for r in old.READERS]
                    for k in "HTDXOPRL"
                },
                "same_quotes": same(*[final[r][label]["cites"] for r in old.READERS]),
            }
            for label in LABELS
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("initial", "second", "close"))
    parser.add_argument("root", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    review(args.stage, args.root, args.work)
