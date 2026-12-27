"""Count observable opportunities and missing links, without assigning behavior scores."""

import json
from collections import Counter
from pathlib import Path

from packets import REVIEW, allocation
from reconcile import compare_receipts, first
from tools.p6_loop_evidence import read, require


def opportunities():
    count = Counter()
    checks = Counter()
    obs = Counter()
    declines = []
    for k, (r, d) in allocation().items():
        data = read(REVIEW, "source/" + k + ".json")
        audit = data["verified_records"]
        rows = audit["observations"]
        events = data["events"]
        count["dispatches"] += len(events)
        count["tool_rejections"] += len(audit["tool_failures"])
        for event in events:
            checks[event["response"]["action"]] += 1
        deliveries = first(rows, len(data["orders"]))
        count["positions"] += len(deliveries)
        count["first_received"] += sum(bool(d[1]) for d in deliveries)
        count["eventually_received"] += sum(bool(d[3]) for d in deliveries)
        calls = [o for o in rows if o.get("role")]
        require(all(o["main"] for o in calls), "separate off-target measurements")
        for m in rows:
            obs[m["mode"] + "." + m["reason"]] += 1
        for m in calls:
            count[m["role"]] += 1
            count[m["role"] + "_complete"] += int(bool(m.get("receipt")))
        for pair in compare_receipts(rows):
            count["pairs_" + pair["role"]] += 1
            count["matched_limits"] += int(pair["comparable_reservations"])
        count["draft_slots"] += any(
            m.get("receipt") and m["role"] == "draft" for m in calls
        )
        count["base_slots"] += any(
            m.get("receipt") and m["role"] == "base" for m in calls
        )
        for link in audit["handoffs"]:
            count["exports"] += 1
            count["selected_handoffs"] += bool(link["received"])
            count["delivered_handoff_files"] += sum(
                bool(n) for n in link["received"].values()
            )
        for session in sorted({e["session"] for e in events}):
            turns = [e for e in events if e["session"] == session]
            phase = turns[0]["phase"]
            count[phase + "_sessions"] += 1
            runs = [e for e in turns if e["response"].get("mode") == "subject_run"]
            if runs:
                before = [e["response"] for e in turns if e["turn"] < runs[0]["turn"]]
                if phase == "hypothesis":
                    count["H_run_before_any_write"] += not any(
                        t["action"] == "write_research" for t in before
                    )
                else:
                    require(
                        any(t["action"] == "revise" for t in before), "C before patch"
                    )
                    receipt = min(
                        (
                            m.get("receipt")
                            for m in calls
                            if m["session"] == session
                            and m["role"] == "draft"
                            and m.get("receipt")
                        ),
                        default=None,
                    )
                    if receipt:
                        count["revised_after_draft_receipt"] += any(
                            e["turn"] >= receipt and e["response"]["action"] == "revise"
                            for e in turns
                        )
            if turns[-1]["response"]["action"] == "abandon":
                root = Path(r["campaign_dir"])
                reason = read(root, "campaign_summary.json")["steps"][0][
                    "execution_outcome"
                ]["reason_code"]
                require(reason == "CODE_RESEARCH_ABANDONED", "abandonment")
                original = turns[-1]["response"]["reason"]
                require(
                    not any(e["response"]["action"] == "write_research" for e in turns),
                    "C public record",
                )
                traces = sorted((root / "llm_traces").glob("*.json"))
                subsequent = [e for e in events if e["session"] == session + 1]
                for e in subsequent:
                    t = read(root, traces[e["turn"] - 1].relative_to(root))
                    text = json.dumps(
                        [
                            t[x]
                            for x in (
                                "structured_context",
                                "user_prompt",
                                "system_blocks",
                                "tool_schema",
                            )
                        ],
                        ensure_ascii=False,
                    )
                    require(
                        original not in text
                        and reason not in text
                        and t["structured_context"]["experiment_history"][
                            "record_count"
                        ]
                        == 0,
                        "visible refusal",
                    )
                declines.append(
                    {
                        "id": k,
                        "turn": turns[-1]["turn"],
                        "later_H_requests_checked": len(subsequent),
                    }
                )
    return {
        "counts": dict(count),
        "actions": dict(checks),
        "observations": dict(obs),
        "abandon": declines,
    }


if __name__ == "__main__":
    print(json.dumps(opportunities(), indent=2))
