"""Post-hoc visibility of the author's own notes, without inferring cognition."""

import argparse
import base64
import json
import os
from pathlib import Path

from focus import (
    HOME,
    PRIOR,
    delivered,
    file_bytes,
    question,
    read,
    require,
    verify_question,
)
from pursuit import save


def complete(ranges, size):
    end = 0
    for lo, hi in sorted(ranges):
        if lo > end:
            return False
        end = max(end, hi)
    return size > 0 and end == size


def inspect(row, disp):
    name = row["run_ref"]
    campaign = PRIOR / "runs" / name
    require(name == disp["run_ref"] and campaign == Path(row["campaign_dir"]), "assignment")
    paths = [Path(p) for p in disp["trace_refs"]]
    require(
        paths == sorted((campaign / "llm_traces").glob("*.json"))
        and len(paths) == disp["costs"]["physical_calls"],
        "missing traces",
    )
    public = campaign / "public_research"
    written, observed = [], []
    history = []
    previous = {}
    session = 0
    current_step = 0
    for turn, path in enumerate(paths, 1):
        t = read(path)
        require(t["ok"] and t["request_kind"] == "hypothesis_research_turn", "unknown turn")
        ctx = t["structured_context"]
        verify_question(
            ctx,
            t["user_prompt"],
            t["system_blocks"],
            question(row["pair"], False),
            row["role"] == "group",
        )
        index = ctx["hypothesis_research"]["turn_index"]
        if index == 0:
            session += 1
            history, previous, current_step = [], {}, 0
        require(index == current_step, "missing deliberation")
        current_step += 1
        results = ctx["public_observation"]["tool_results"]
        require(results[: len(history)] == history, "changed feedback")
        if previous.get("action") in {
            "observe",
            "write_research",
            "read_research",
            "search_research",
        }:
            require(len(results) == len(history) + 1, "missing feedback")
        else:
            require(len(results) == len(history), "unexpected feedback")
        for item in results[len(history) :]:
            require(previous.get("action") == item["action"], "unmatched feedback")
            if not item["ok"]:
                continue
            if item["action"] == "write_research" and item["kind"] == "note":
                raw = file_bytes(public, item["ref"])
                text = previous["content"]
                require(raw == text.encode() and raw, "note changed")
                payload = "\n".join([*(b["text"] for b in t["system_blocks"]), t["user_prompt"]])
                written.append(
                    {
                        "session": session,
                        "ref": item["ref"],
                        "authored": turn - 1,
                        "size": len(raw),
                        "next_has_body": any(
                            x in payload
                            for x in (
                                text,
                                json.dumps(text)[1:-1],
                                base64.b64encode(raw).decode(),
                            )
                        ),
                        "reads": [],
                        "arrived": None,
                    }
                )
            elif item["action"] == "read_research":
                require(
                    previous["ref"] == item["ref"]
                    and previous["offset"] == item["offset"]
                    and item["next_offset"] <= previous["offset"] + previous["length"],
                    "wrong read request or range",
                )
                for note in written:
                    if note["session"] == session and note["ref"] == item["ref"]:
                        ref = item["ref"]
                        span = delivered(item, ref, file_bytes(public, ref))
                        note["reads"].append([turn, *span])
                        if note["arrived"] is None and complete(
                            [r[1:] for r in note["reads"]], note["size"]
                        ):
                            note["arrived"] = turn
            elif item["action"] == "observe":
                request = json.loads(file_bytes(public, item["request_ref"]))
                require(request == previous, "different observation")
                stage = "subject" if request["mode"] == "subject_run" else "analysis"
                actual = read((public / item["request_ref"]).parent / "record.json")
                if actual["usage"][stage]["started"]:
                    observed.append((session, turn - 1))
        previous = t["response"]
        history = results
    require(previous["action"] == "conclude_research", "unexpected termination")
    for note in written:
        steps = [i for s, i in observed if s == note["session"] and i > note["authored"]]
        note["after_writing"] = steps
        note["after_reading"] = [i for i in steps if note["arrived"] and i >= note["arrived"]]
    return {"requests": len(paths), "sessions": session, "notes": written}


def audit():
    ex = PRIOR / "operator/execution"
    terminal = read(ex / "batch-terminal.json")
    plan = read(PRIOR / "run-plan.json")["sequential_runs"]
    disp = read(ex / "results.json")["dispositions"]
    slots = {r["run_ref"]: inspect(r, d) for r, d in zip(plan, disp, strict=True)}
    require(
        len(slots) == terminal["started"] == 6
        and not terminal["stop_reason"]
        and sum(s["requests"] for s in slots.values())
        == terminal["admitted_dispatch_accounting_upper_bound"]
        == 272,
        "incomplete study",
    )
    return slots


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    out = HOME / "note-visibility.json"
    report = audit()
    if args.check:
        require(read(out) == report, "changed visibility data")
    else:
        save(out, report)
    for key, info in report.items():
        print(key, info)
    # Input for calls used to request a read, not the marginal cost of a note.
    metrics = read(PRIOR / "private/metrics.json")["slots"]
    tokens = []
    for key, info in report.items():
        for note in info["notes"]:
            for arrival, _, _ in note["reads"]:
                turn = metrics[key]["turns"][arrival - 2]
                require(
                    turn["tag"] == f"T{arrival - 1:03}" and turn["action"] == "read_research",
                    "wrong usage row",
                )
                tokens.append(turn["usage"]["input_tokens"])
    print("Input tokens on calls requesting the author's note", tokens, sum(tokens))
