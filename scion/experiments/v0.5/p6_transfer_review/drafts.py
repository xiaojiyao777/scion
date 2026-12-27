"""Corroborate revise transitions without inferring a prior patch at revision zero."""

import json

from packets import allocation
from tools.p6_loop_evidence import require, same, timeline
from tools.p6_research_loop import _edits


def revisions(log):
    answer = []
    for t in log.turns.values():
        if t.response.get("action") != "revise":
            continue
        nxt = log.after(t)
        require(t.phase == "code" and t.session == nxt.session, "not C")
        before = t.state["draft_revision"]
        record = {
            "turn": t.number,
            "feedback": nxt.number,
            "before": before,
            "after": nxt.state["draft_revision"],
        }
        old = t.state.get("latest_draft_patch")
        require(before == 0 or old, "no older patch")
        current = nxt.state.get("latest_draft_patch")
        if record["after"] == before:
            require(
                same(current, old) and nxt.state_delta[0]["ok"] is False,
                "invalid rejection",
            )
            record["accepted"] = False
        else:
            require(
                record["after"] == before + 1
                and same(current, t.response["patch"])
                and same(
                    nxt.state_delta,
                    [{"action": "revise", "ok": True, "draft_revision": before + 1}],
                ),
                "invalid transition",
            )
            edits = _edits(t, current)
            record.update(
                accepted=True, changed=edits != _edits(t, old), files=sorted(edits)
            )
        answer.append(record)
    return answer


if __name__ == "__main__":
    print(
        json.dumps(
            {
                k: revisions(timeline(row["campaign_dir"]))
                for k, (row, d) in allocation().items()
            },
            indent=2,
        )
    )
