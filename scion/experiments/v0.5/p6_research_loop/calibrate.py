"""L11. Two separate, minimized views of four historical sessions for rubric calibration."""

import argparse
import json
from pathlib import Path

from tools.p6_loop_evidence import binary, measure, read, require, timeline
from tools.p6_research_loop import _origin, acted


def view(log, start, end, *, details):
    first = log.at(start)
    require(first.state["turn_index"] == 0, "not session start")
    result = {"question": first.question, "role": first.phase, "events": []}
    if first.approved:
        result["approved"] = first.approved
    for n in range(start, end + 1):
        turn = log.at(n)
        require(first.session == turn.session, "session change")
        event = {"turn": n, "response": turn.response}
        result["events"].append(event)
        for (session, ref), when in log.delivered.items():
            if session != turn.session or when != n:
                continue
            received = {"ref": ref, "kind": turn.index[ref]["kind"]}
            if received["kind"] in ("note", "input") or ref.endswith("checker.result"):
                received["body"] = binary(log.public, ref).decode()
            if details and ref.startswith("continuity/") and received["kind"] == "note":
                received["source"] = _origin(log, turn, ref, {})
                received["origin"] = turn.index[ref]["origin_scope"]
            event.setdefault("complete_before_response", []).append(received)
        action = turn.response["action"]
        if details and action == "observe":
            item = measure(log, n)
            event["audit_only"] = {
                "objective": item.objective,
                "effective": item.budgets,
                "condition": item.condition,
                "version": item.role,
                "received": item.receipt,
            }
        if details and action in ("finalize_hypothesis", "conclude_research"):
            event["confirmed_action"] = acted(log, turn)
    if details and first.phase == "code":
        event["disposition"] = read(log.root, "campaign_summary.json")["steps"][-1]["decision"]
    return result


def extract(base, details):
    execution = base / "v05-p6-segment-review-20261226/operator/execution"
    rows = read(execution, "results.json")["dispositions"]

    def slot(number):
        p = Path(rows[number - 1]["terminal_ref"]).parent
        require(p.is_relative_to(base) and p.name.startswith(f"{number:03}-"), "campaign mismatch")
        return timeline(p)

    return {
        "K": view(slot(125), 1, 23, details=details),
        "L": view(slot(174), 29, 34, details=details),
        "M": view(
            timeline(base / "v05-p5-e2-role-completion-20261203/runs/open-warehouse"), 7, 60, details=details
        ),
        "N": view(slot(64), 32, 38, details=details),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    print(json.dumps(extract(args.base, args.details), ensure_ascii=False, indent=2))
