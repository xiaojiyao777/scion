"""Recheck only the named author windows and old scripted pairs. No generation."""

import json
from collections import Counter
from types import SimpleNamespace

from p6_falsification_live import pair
from p6_note_reception import natural, replay
from p6_note_reception.evidence import SOURCE
from scion.observation.code_judgment import GUIDE, judgment_schema
from scion.observation.material_prompt import HEADER
from tools.p6_loop_evidence import read, require, same

LIVE = natural.ROOT / "v05-p6-falsification-sol62-20261227"
SCRIPTED = natural.ROOT / "v05-p6-calibration-20261227/reception/run-02"


def guide_change(trace):
    """Measure only the eligible choice, excluding unrelated changes to prompts."""
    before = (
        trace["user_prompt"]
        .split(HEADER)[0]
        .split("The abandon reason is for audit only. ")[1]
    )
    (old,) = [
        option["properties"]["public_judgment"]
        for option in trace["tool_schema"]["oneOf"]
        if "public_judgment" in option["properties"]
    ]
    size = old["properties"]["evidence_refs"]["maxItems"]
    new = judgment_schema(SimpleNamespace(max_collection_items=size))
    require(
        same(dict(old, description=new["description"]), new),
        "changed judgment schema",
    )
    return {
        "guide_bytes": [len(before.encode()), len(GUIDE.encode())],
        "description_bytes": [len(o["description"].encode()) for o in (old, new)],
    }


def check_authors():
    """Do not pool different options or reinterpret a missing source as non-use."""
    previous = [
        natural.audit(
            natural.ROOT / f"v05-p6-{name}/runs/slot-{slot:02d}", first, last, end
        )
        for name, slot, first, last, end in natural.CASES
    ]
    require(
        len(previous) == 3 and not any(r["offered_same_turn"] for r in previous),
        "unexpected earlier opportunity",
    )
    end = read(LIVE, "operator/execution/batch-terminal.json")
    require(
        end["execution_stop"] is None
        and end["conditional_schedule_complete"] is True
        and end["started"] == 8
        and end["no_eligible_publication"] == [f"slot-{n:02}" for n in range(9, 17)],
        "unexpected execution",
    )
    source = read(LIVE, "operator/selection.json")
    authors = {
        f"slot-{n:02}": pair.select(LIVE / f"runs/slot-{n:02}") for n in range(1, 9)
    }
    require(
        same(authors, source["authors"])
        and source["chosen"]
        == dict.fromkeys(("cv-guide", "cv-plain", "wh-guide", "wh-plain")),
        "selection drift",
    )
    counts = Counter()
    for row in authors.values():
        counts.update(
            {
                k: row[k]
                for k in (
                    "code_sessions",
                    "offered",
                    "abandoned",
                    "published",
                    "closed",
                    "eligible",
                )
            }
        )
        for c in row["authors"]:
            if c["abandoned"]:
                counts["offered_when_abandoned"] += int(
                    c["last_turn"] in c["offered_turns"]
                )
                counts["prior_ordinary_notes"] += c["ordinary_notes"]
    require(
        counts["abandoned"] == counts["offered_when_abandoned"] == 1
        and not counts["published"]
        and not counts["eligible"],
        "unexpected source",
    )
    folder = LIVE / "runs/slot-06"
    current = natural.audit(folder, 20, 26, 41)
    traces = sorted((folder / "llm_traces").glob("*.json"))
    last = read(traces[25].parent, traces[25].name)
    ctx = last["structured_context"]
    require(
        current["offered_same_turn"] == 1 and "public_judgment" in last["user_prompt"],
        "missing choice",
    )
    # Only count exact reuse of the entire audit field. Never print the private text.
    private = json.dumps(last["response"]["reason"], ensure_ascii=False)[1:-1]
    for file in traces[26:41]:
        require(
            private not in json.dumps(read(file.parent, file.name), ensure_ascii=False),
            "check private text",
        )
    return {
        "earlier_cases": previous,
        "authors": counts,
        "slot_reasons": {slot: row["reason"] for slot, row in authors.items()},
        "current_case": current,
        "revision": ctx["code_research"]["draft_revision"],
        "remaining_actions": ctx["public_observation"]["remaining_actions"],
        "reception_effect": None,
        "choice": guide_change(last),
    }


def scripted_controls():
    """Check native import, script input, exact read, explanation and published action."""
    rows = {}
    for problem in replay.PROBLEMS:
        source = SOURCE / replay.PROBLEMS[problem] / "campaign"
        arms = replay.check_pair(SCRIPTED, problem)
        require(
            {r["visible"] for r in arms} == {False, True} and len(arms) == 2,
            "incomplete pair",
        )
        for arm in arms:
            visible = arm["visible"]
            target = SCRIPTED / problem / ("visible" if visible else "hidden")
            imported = pair.verify_import(
                source, target / "bundle", target, visible=visible
            )
            expected = [{"session": 1, "turn": arm["note_received"]}] if visible else []
            require(
                imported["receipts"] == expected
                and arm["last_receipt"] <= arm["explanation"] < arm["conclusion"],
                "receipt or action mismatch",
            )
        rows[problem] = arms
    return rows


if __name__ == "__main__":
    print(
        json.dumps(
            {"natural": check_authors(), "scripted": scripted_controls()}, indent=2
        )
    )
