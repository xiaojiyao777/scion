"""Recheck the old H response shapes with the current direct declaration. No resubmission."""

import json
from collections import Counter

from loop_study import ROOT
from scion.proposal.engine.parsing import _parse_hypothesis
from scion.proposal.schemas import HYPOTHESIS_PROPOSAL_SCHEMA
from tools.p6_loop_evidence import read, require, timeline


def replay():
    schema = HYPOTHESIS_PROPOSAL_SCHEMA
    require(
        "target_file" in schema["required"]
        and schema["properties"]["target_file"]["type"] == "string",
        "missing direct requirement",
    )
    counts = Counter()
    report = []
    for row in read(ROOT, "run-plan.json")["sequential_runs"]:
        log = timeline(ROOT / "runs" / row["run_ref"])
        for t in log.turns.values():
            if t.response.get("action") != "finalize_hypothesis":
                continue
            raw = t.response["hypothesis"]
            refs = t.response.get("handoff_refs", [])
            fixtures = {
                ref
                for ref, e in t.index.items()
                if e["phase"] == "public" and not e.get("origin_scope")
            }
            require(fixtures == {"materials/000001.input"}, "unexpected current inputs")
            shared = fixtures.intersection(refs)
            # All other selections in this specific cohort were born in the same H.
            require(
                len(refs) == len(set(refs))
                and all(
                    t.index[ref]["phase"] == "hypothesis"
                    and not t.index[ref].get("origin_scope")
                    and t.index[ref]["kind"] != "source"
                    for ref in refs
                    if ref not in shared
                ),
                "other selection",
            )
            nxt = log.at(t.number + 1)
            if "target_file" not in raw:
                observed = "hypothesis_invalid"
            else:
                _parse_hypothesis(raw)
                observed = "REF_NOT_VISIBLE" if shared else "export"
            if observed == "export":
                require(nxt.phase == "code" and nxt.approved == raw, "missing export")
                require(
                    {ref for ref, e in nxt.index.items() if e["phase"] == "public"}
                    == fixtures
                    and not any(e.get("origin_scope") for e in nxt.index.values()),
                    "shared input not already visible",
                )
            else:
                require(
                    nxt.phase == "hypothesis" and nxt.session == t.session,
                    "wrong session",
                )
                feedback = nxt.state_delta[-1]
                require(
                    feedback["action"] == "finalize_hypothesis"
                    and not feedback["ok"]
                    and (feedback.get("reason") or feedback.get("reason_code"))
                    == observed,
                    "different failure",
                )
            counts[observed] += 1
            report.append([row["run_ref"], t.number, observed, len(shared)])
    return {"counts": counts, "positions": report}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
