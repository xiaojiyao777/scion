"""Read-only reconciliation of the 2026-12-28 score ceiling. Never revises votes."""

import json
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from tools.p6_loop_evidence import binary, read, require, same
from tools.p6_mechanism_study import _planning_value


def indexed(rows, key):
    out = {r[key]: r for r in rows}
    require(len(rows) == len(out), f"duplicate {key}")
    return out


def reconcile(assignment, work, study):
    runs = indexed(assignment["runs"], "run_ref")
    manifest = read(work, "manifest.json")
    names = indexed(manifest["slots"], "run_ref")
    mapping = indexed(manifest["mapping"], "path")
    original = read(work, "pilot.json")
    scored = indexed(original["runs"], "run_ref")
    extra = indexed(read(work, "decisions.json"), "run_ref")
    require(
        runs.keys() == names.keys() == scored.keys() == extra.keys()
        and assignment["study_ref"] == original["study_ref"]
        and {r["slot_index"] for r in runs.values()} == {1, 2, 3}
        and len(runs) == 24,
        "incomplete frozen cohort",
    )
    labels = indexed(manifest["slots"], "blind_ref")
    sealed = {}
    for reviewer in ("first", "second"):
        for sheet in ("initial", "decision"):
            rows = read(work, f"sealed/{reviewer}-{sheet}.json")["slots"]
            index = indexed(rows, "blind_ref")
            require(labels.keys() == index.keys(), "incomplete votes")
            sealed[reviewer, sheet] = index
    by_block, correct, support, unknown, strict = (
        {},
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    cells = Counter()
    first_h = 0
    for ref, expected in runs.items():
        row, append, name = scored[ref], extra[ref], names[ref]
        arm, blind = expected["arm"], name["blind_ref"]
        block = expected["block_ref"]
        group = by_block.setdefault(block, {})
        require(
            same(expected, {k: row[k] for k in expected})
            and all(name[k] == append[k] for k in name)
            and arm in ("A", "B", "C")
            and arm not in group
            and all(r["stratum"] == expected["stratum"] for r in group.values()),
            "arm, allocation or label mismatch",
        )
        group[arm] = row
        cells[expected["stratum"], arm] += 1
        claims = []
        for i, reviewer in enumerate(("first", "second")):
            vote = sealed[reviewer, "initial"][blind]
            chain = sealed[reviewer, "decision"][blind]
            formal = row["reviews"][i]
            claim = vote["claim"]
            origin = mapping[claim["path"]]
            trace_bytes = binary(study, origin["origin"])
            trace = json.loads(trace_bytes)
            require(
                trace_bytes[claim["start"] : claim["end"]] == claim["quote"].encode()
                and claim["path"].startswith(blind + "/traces/")
                and trace["request_kind"].startswith("hypothesis_research_"),
                "invalid primary citation",
            )
            cite = f"{origin['origin']}#{claim['start']}:{claim['end']}"
            require(
                chain == append["votes"][i]
                and vote["reviewer_ref"]
                == formal["reviewer_ref"]
                == chain["reviewer_ref"]
                and formal["judgment"] == vote["judgment"] == "supported"
                and formal["run_ref"] == ref
                and formal["claim_ref"] == cite
                and origin["byte_offsets_preserved"] is True
                and origin["origin"].startswith(name["original_run_path"] + "/")
                and chain["strict"] == "not_supported",
                "sealed vote mismatch",
            )
            claims.append(cite)
            correct[reviewer] += int(vote["inferred_arm"] == arm)
        aligned = row["semantic_reconciliation"]
        require(
            len({v["reviewer_ref"] for v in row["reviews"]}) == 2
            and append["outcome"] == "jointly_not_supported"
            and (
                (
                    claims[0] == claims[1]
                    and aligned
                    and aligned["judgment"] == "same"
                    and aligned["claim_ref"] == claims[0]
                    and _planning_value(row) == row["Y"] == 1
                )
                or (
                    claims[0] != claims[1]
                    and aligned is None
                    and _planning_value(row) is None
                    and row["Y_reason"] == "different_supported_claims"
                    and row["Y"] == 0
                )
            ),
            "unexpected frozen endpoint",
        )
        if row["Y"]:
            # The blind trace number is 1-based across sessions. The native H
            # turn index is 0-based and restarts with each new H.
            ordinal = int(Path(claim["path"]).stem)
            state = trace["structured_context"]["hypothesis_research"]
            first_h += int(ordinal == state["turn_index"] + 1)
        support[arm] += row["Y"]
        unknown[arm] += int(_planning_value(row) is None)
        strict[append["outcome"]] += 1
    require(
        len(cells) == 12
        and set(cells.values()) == {2}
        and len(by_block) == 8
        and all(
            set(g) == set("ABC") and {r["slot_index"] for r in g.values()} == {1, 2, 3}
            for g in by_block.values()
        ),
        "incomplete triads",
    )
    contrasts = {}
    for treatment, control in ("BA", "CB"):
        pairs = [
            (_planning_value(g[treatment]), _planning_value(g[control]))
            for g in by_block.values()
        ]
        contrasts[f"{treatment}-{control}"] = {
            "paired_ones": pairs.count((1, 1)),
            "unknown": sum(None in p for p in pairs),
            "headroom_on_observed_scale": 1 - support[control] / len(pairs),
        }
    return {
        "primary": support,
        "joint_primary_in_first_h": first_h,
        "unknown": unknown,
        "strict": strict,
        "correct_arm_guesses": correct,
        "contrasts": contrasts,
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("study", type=Path)
    cli.add_argument("review", type=Path)
    args = cli.parse_args()
    print(
        json.dumps(
            reconcile(read(args.study, "assignment.json"), args.review, args.study),
            indent=2,
        )
    )
