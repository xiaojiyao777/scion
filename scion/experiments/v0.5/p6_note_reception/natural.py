"""Audit the three specified abandonments. No material enters a replay from here."""

import json
from pathlib import Path

from scion.observation.material_prompt import HEADER
from tools.p6_loop_evidence import binary, path, read, require, same

ROOT = Path("/home/clawd/research/scion-experiments")
# Study, slot, first code request, abandonment, last request of the next H.
CASES = (
    ("loop-sol62-20261226", 6, 35, 38, 92),
    ("transfer-pilot-sol62-20261226", 4, 34, 41, 71),
    ("inquiry-sol62-20261227", 12, 63, 68, 89),
)


def audit(root, first, stop, end):
    traces = path(root, "llm_traces")
    names = sorted(traces.glob("*.json"))[first - 1 : end]
    require(len(names) == end - first + 1, "missing requests")
    outcome = read(root, "campaign_summary.json")["steps"][0]["execution_outcome"]
    require(
        outcome["outcome"] == "research_rejected"
        and outcome["reason_code"] == "CODE_RESEARCH_ABANDONED",
        "unconfirmed first disposition",
    )
    public = path(root, "public_research")
    c = read(public, "session-000002-index.json")
    require(c["phase"] == "code", "wrong session")
    # A handoff note is the preceding H's, even though it is physically in C's index.
    held = [e for e in c["entries"] if e["kind"] == "note"]
    require(
        all(
            e["phase"] == "hypothesis" and e["ref"].startswith("handoff-") for e in held
        ),
        "unexpected C note requires source review",
    )
    entries = read(public, "continuity/index.json")["entries"]
    for item in held:
        (prior,) = [
            e
            for e in entries
            if e["origin_scope"] == "session-000001"
            and e["origin_ref"] == item["origin_ref"]
            and e["phase"] == "hypothesis"
        ]
        require(
            prior["kind"] == "note"
            and prior["bytes"] == item["bytes"]
            and binary(public, item["ref"])
            == binary(public, item["origin_ref"])
            == binary(public / "continuity", prior["ref"]),
            "wrong handoff source",
        )
    require(
        not any(e["origin_scope"] == "session-000002" for e in entries),
        "unexpected C publication requires review",
    )
    offered = 0
    for n, file in enumerate(names, first):
        t = read(traces, file.name)
        phase = "code" if n <= stop else "hypothesis"
        ctx = t["structured_context"]
        require(
            t["ok"]
            and t["request_kind"] == phase + "_research_turn"
            and ctx[phase + "_research"]["turn_index"]
            == (n - first if n <= stop else n - stop - 1)
            and ctx["public_observation"]["phase"] == phase,
            "discontinuous C or H",
        )
        rows = ctx["research_material_index"]
        if phase == "code":
            require(
                all(e["ref"] in ctx.get("research_handoff", []) for e in held),
                "unselected handoff",
            )
            if n == stop:
                require(same(rows, c["entries"]), "C index mismatch")
                options = [o["properties"] for o in t["tool_schema"]["oneOf"]]
                (abandon,) = [p for p in options if p["action"]["enum"] == ["abandon"]]
                offered = int("public_judgment" in abandon)
                require(
                    any(
                        "kind" in p and "note" in p["kind"].get("enum", [])
                        for p in options
                    ),
                    "no ordinary note option",
                )
                require(
                    t["response"]["action"] == "abandon"
                    and set(t["response"]) == {"action", "reason"},
                    "unexpected public judgment or disposition",
                )
            require(
                t["response"].get("action") != "write_research",
                "unexpected write needs review",
            )
        else:
            data = json.loads(t["user_prompt"].rsplit(HEADER, 1)[1])
            require(
                data["public_observation"]["phase"] == "hypothesis"
                and "CODE_RESEARCH_ABANDONED" not in t["user_prompt"]
                and not any(
                    e.get("origin_scope") == "session-000002"
                    for e in rows + data["research_material_index"]
                ),
                "unexpected C publication in H",
            )
    return {
        "ordinary_note_available": True,
        "handoff_notes": len(held),
        "offered_same_turn": offered,
        "public_c_notes": 0,
        "successor_requests": end - stop,
        "conditional_use": None,
    }


def main():
    for study, slot, first, stop, end in CASES:
        row = {"study": study, "slot": slot, "abandoned_turn": stop}
        try:
            row.update(
                audit(ROOT / f"v05-p6-{study}/runs/slot-{slot:02d}", first, stop, end)
            )
        except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
            # Never echo a private payload or substitute a zero for an unverified record.
            row.update(unresolved=type(error).__name__)
        print(json.dumps(row))


if __name__ == "__main__":
    main()
