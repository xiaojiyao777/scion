"""L09 read-only calibration. No new scores, assignment or execution."""

import argparse
import json
from pathlib import Path

from tools.p6_loop_evidence import measure, read, require, timeline
from tools.p6_research_loop import (
    _opportunities,
    _origin,
    acted,
    compare,
    followup_evidence,
    handoff_evidence,
)


def replay(experiments):
    previous = experiments / "v05-p5-e2-role-completion-20261203/runs/open-warehouse"
    execution = experiments / "v05-p6-segment-review-20261226/operator/execution"
    dispositions = read(execution, "results.json")["dispositions"]

    def slot(number):
        root = Path(dispositions[number - 1]["terminal_ref"]).parent
        require(root.is_relative_to(experiments) and root.name.startswith(f"{number:03}-"), "wrong campaign")
        return timeline(root)

    report = {}
    for number in (28, 64, 117, 125, 174):
        log = slot(number)
        row = report[str(number)] = {"turns": len(log.turns), "subject_runs": _opportunities(log)}
        if number == 28:
            require(row["subject_runs"][0]["missing"] == "incomplete observation", "lost truncated result")
        if number == 64:
            ms = [measure(log, n) for n in (35, 37)]
            compare(ms, [ms[0].condition])
            require(
                all(m.receipt is None for m in ms) and log.at(38).response["action"] == "ready",
                "unexpected delivery",
            )
            row["paired_objectives"] = [m.objective for m in ms]
        if number == 125:
            a, b = (measure(log, n) for n in (8, 19))
            require(
                a.subject == b.subject and (a.receipt, b.receipt) == (16, 22), "different solver or delivery"
            )
            row["subject_wall_seconds"] = [m.budgets["subject"]["wall_seconds"] for m in (a, b)]
            row["objectives"] = [a.objective, b.objective]
            require(row["subject_wall_seconds"] == [5, 3], "lost budget difference")
        if number in (117, 174):
            turn = log.at(52 if number == 117 else 33)
            ref = turn.public_delta[-1]["ref"]
            require(log.receipt(turn, ref) == turn.number, "prior delivery")
            row["origin"] = _origin(log, turn, ref, {})
            row["kind"] = turn.index[ref]["kind"]
            if number == 174:
                row["same_turn_handoff"] = handoff_evidence(
                    log,
                    34,
                    ref,
                    "The prior continuity note describes a proposal that did not stage because it required a direct oracle call",
                )
                row["other_actions"] = [acted(log, log.at(n)) for n in (28, 34)]

    # This is a known positive from the original E2 review. Reconstruct the
    # exposed conditions only for replay. They are not a prospective freeze.
    log = timeline(previous)
    measurements = [41, 43]
    slot_data = {
        "question": log.at(37).question,
        "conditions": [measure(log, n).condition for n in measurements],
    }
    witness = {
        "prior": {
            "turn": 37,
            "field": "content",
            "quote": "compare complete current-solver returns across seeds",
        },
        "measurements": measurements,
        "update": {"turn": 51, "field": "content", "quote": "Next test a public input-order permutation"},
        "action": 55,
    }
    follow = measure(log, 55)
    facts = followup_evidence(log, slot_data, witness, follow.condition)
    original = slot_data["conditions"][0]
    variant = dict(original["instance"])
    orders = variant["orders"]
    variant["orders"] = [orders[i] for i in (0, 2, 1, 3)]
    require(dict(original, instance=variant) == follow.condition, "different experiment beyond permutation")
    require(
        facts["received"] == [50, 51]
        and [x["total_cost"] for x in facts["objectives"]] == [9900, 9900]
        and follow.objective["total_cost"] == 6600
        and follow.receipt == 58,
        "E2 calibration",
    )
    report["prior_E2"] = dict(facts, stop=acted(log, log.at(60)))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiments", type=Path)
    print(json.dumps(replay(parser.parse_args().experiments), indent=2))
