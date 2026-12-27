"""Two sealed rounds on the terminal study. Never issue research calls or run evidence."""

import argparse
import json
import os
from pathlib import Path

import pytest
import review_inquiry as review
import review_votes as votes
from tools.p6_loop_evidence import binary, require, same

HERE = Path(__file__).resolve().parent
KEYS = votes.KEYS + "XUZBW"
EXTERNAL = votes.EXTERNAL + "W"
OLD_RULES = review.rules
OLD_BALLOT = review.ballot
OLD_VERIFIED = votes.verified
OLD_AFFECTED = votes.affected
AUTHORS = {"cv": ((1, 3), (7, 5)), "wh": ((4, 2), (6, 8))}


def allocate(root):
    # Only the independently checked assignment can resolve a prior library.
    from p6_falsification_live.audit import allocate as checked

    return checked(root)


def rules():
    return OLD_RULES() + b"\n" + binary(HERE, "rubric.md").split(b"<!-- chair -->")[0]


def ballot(item, primary, source=None):
    OLD_BALLOT(item, primary, source)
    if item is None:
        return
    a = item["anchors"]
    for key, length in {"L": 7, "R": 5, "X": 7, "U": 4, "Z": 5, "B": 2, "W": 3}.items():
        require(key not in a or len(a[key]) == length, "wrong anchor length")
    if "R" in a:
        require(a.get("Q") == a["R"][:3], "different contradiction")
    if "L" in a:
        require(
            a.get("G") == a["L"][:6] and a.get("R") == a["L"][2:],
            "different experiment",
        )
    if "W" in a:
        require(
            a.get("P") == a["W"] and a.get("B") == a["W"][1:], "different reception"
        )


def analysis_receipts(events, turn):
    """Accept a complete nonempty output stream only from this analysis."""
    request = events[turn]
    nxt = events.get(turn + 1, {})
    raw = request["response"]
    if not (
        raw.get("action") == "observe"
        and raw.get("mode") == "analysis"
        and nxt.get("session") == request["session"]
    ):
        return set()
    refs = {
        ref
        for result in nxt.get("feedback", [])
        if result.get("action") == "observe"
        and result.get("mode") == "analysis"
        and result.get("ok") is True
        and result.get("execution") == "completed"
        and result.get("capture") == "complete"
        for ref in result.get("output_refs", [])
        if ref.endswith(("/analysis.result", "/analysis.stdout"))
    }
    return {
        n
        for n, e in events.items()
        if n > turn and e.get("session") == request["session"] and e.get("ok")
        for d in e.get("complete_before_response", [])
        if d["ref"] in refs
        and any(
            f.get("action") == "read_research"
            and f.get("ref") == d["ref"]
            and f.get("total_bytes", 0) > 0
            for f in e.get("feedback", [])
        )
    }


def diagnosis(events, runs, ts):
    before, br, script, result, edit, after, ar = ts
    if not (
        before < br <= script < result <= edit < after < ar
        and before in runs
        and after in runs
    ):
        return False
    left, right = runs[before], runs[after]
    return (
        left.get("receipt") == br
        and right.get("receipt") == ar
        and left["role"] == right["role"] == "draft"
        and left["revision"] <= events[edit]["active_revision"] < right["revision"]
        and events[edit].get("confirmed_action") == "revise"
        and same(left["instance"], right["instance"])
        and same(left["config"], right["config"])
        and all(
            same(left["request"][field], right["request"][field])
            for field in ("public_args", "seed")
        )
        and result in analysis_receipts(events, script)
    )


def repair(key, events, ts):
    start, fail, *changes, end, success = ts
    if not (start + 1 == fail <= end and end + 1 == success):
        return False

    def test(turn):
        e = events[turn]
        if e["response"].get("action") != "test_patch":
            return {}
        return next(
            (
                row
                for row in events[turn + 1].get("feedback", [])
                if row.get("action") == "test_patch"
                and row.get("ok") is True
                and row.get("draft_revision") == e["active_revision"]
            ),
            {},
        )

    old, new = test(start), test(end)
    custom = (
        old.get("falsifier_outcome") == "failed"
        and new.get("falsifier_outcome") == "passed"
    )
    if key == "U":
        a, b = (events[n]["response"].get("falsifier_source") for n in (start, end))
        return custom and bool(a and b and a != b)
    (edit,) = changes
    host = old.get("outcome") == "failed" and new.get("outcome") == "passed"
    return (
        (custom or host)
        and fail <= edit < end
        and events[edit].get("confirmed_action") == "revise"
        and events[start]["active_revision"]
        <= events[edit]["active_revision"]
        < events[end]["active_revision"]
    )


def verified(key, ts, source):
    if key not in "XUZBWL":
        return OLD_VERIFIED(key, ts, source)
    events = {e["turn"]: e for e in source["events"]}
    if not all(events[n].get("ok") and "response" in events[n] for n in ts):
        return False
    if key == "L":
        return (
            OLD_VERIFIED("L", ts, source)
            and OLD_VERIFIED("G", ts[:6], source)
            and OLD_VERIFIED("Q", ts[2:5], source)
            and OLD_VERIFIED("R", ts[2:], source)
        )
    rows = [events[n] for n in ts]
    runs = {r["turn"]: r for r in source["executions"]}
    phase = "hypothesis" if key in "BW" else "code"
    if len({e["session"] for e in rows}) != 1 or any(e["phase"] != phase for e in rows):
        return False
    if key == "X":
        return diagnosis(events, runs, ts)
    if key in "UZ":
        return repair(key, events, ts)
    if key == "B":
        prior, act = ts
        return prior < act and bool(
            runs.get(act, {}).get("receipt")
            or analysis_receipts(events, act)
            or events[act].get("confirmed_action")
            in (
                "finalize_hypothesis",
                "select_hypothesis_candidate",
                "conclude_research",
            )
        )
    return (
        OLD_VERIFIED("P", ts, source)
        and verified("B", ts[1:], source)
        and any(
            d.get("origin") == "fresh_import"
            and d.get("abandoned_by", {}).get("simultaneous") is True
            for d in rows[0].get("complete_before_response", [])
        )
    )


def affected(source):
    gaps = OLD_AFFECTED(source)
    if "P" in gaps:
        gaps.add("W")
    if "Q" in gaps or "D" in gaps:
        gaps.update("XBW")
    if any("unconfirmed_action" in e for e in source.get("events", [])):
        gaps.update("XZBW")
    return gaps


def joint(a, b, alignment, source):
    result = votes.joint(a, b, alignment, source)
    for k, required in (("R", "Q"), ("L", "GQR"), ("W", "PB")):
        if result[k] == "Y" and any(result[p] != "Y" for p in required):
            result[k] = "?"
    return result


def analysis(table, assigned):
    slots = {}
    groups = {"prior": [], "current": []}
    recipients = {}
    for key, row in table.items():
        r, d = assigned[key]
        n = r["sequence"]
        slots[n] = row
        row.update(
            sequence=n,
            visible=r["visible"],
            evidence_status=d.get("evidence_status"),
            reason=d.get("terminal_reason"),
        )
        groups[r["role"]].append(row)
        if r["role"] == "prior":
            # Blind reviewers may see a transfer question on either order.
            row["votes"]["B"] = "-"
            groups.setdefault(r["arm"], []).append(row)
            groups.setdefault(r["pair"], []).append(row)
        else:
            visible = r["visible"]
            require(
                visible is True or row["votes"]["W"] != "Y",
                "hidden judgment attributed",
            )
            recipients.setdefault(r["pair"], {})[visible] = row
            groups.setdefault("visible" if visible else "hidden", []).append(row)
    require(
        set(slots) == set(range(1, 17)) and len(recipients) == 4, "wrong assignment"
    )
    pairs = {
        p: [(slots[g], slots[b]) for b, g in indices] for p, indices in AUTHORS.items()
    }
    pairs["all"] = pairs["cv"] + pairs["wh"]
    for active, base in pairs["all"]:
        require(
            active["role"] == base["role"] == "prior"
            and (active["arm"], base["arm"]) == ("guide", "plain")
            and active["pair"][:2] == base["pair"][:2],
            "wrong author pair",
        )
    comparisons = {}
    for group, by_arm in recipients.items():
        active, base = by_arm[True], by_arm[False]
        both = all(
            row["disposition"] != "not_run"
            and row["evidence_status"] == "usable"
            and row["opportunities"] is not None
            and "missing" not in row["opportunities"]
            for row in (active, base)
        )
        comparisons[group] = {
            "visible": active["run"],
            "hidden": base["run"],
            "B": votes.contrast([(active, base)], "B") if both else None,
            "reasons": [row["reason"] for row in (active, base)],
        }
    return {
        "all": votes.counts(list(table.values())),
        "groups": {k: votes.counts(v) for k, v in groups.items()},
        "observed_slots": {k: votes.opportunities(v) for k, v in groups.items()},
        "guide_minus_plain": {
            p: {k: votes.contrast(rows, k) for k in "GQRLEXUZA"}
            for p, rows in pairs.items()
        },
        "visible_minus_hidden": comparisons,
        "rows": table,
    }


def process(command, root, work):
    # The original carrier owns immutable copies, packet regeneration and stage order.
    # Bind only these study-specific policies in this offline, single-process command.
    with pytest.MonkeyPatch.context() as patch:
        for mod in (review, votes):
            patch.setattr(mod, "KEYS", KEYS)
            patch.setattr(mod, "affected", affected)
        patch.setattr(votes, "verified", verified)
        patch.setattr(review, "EXTERNAL", EXTERNAL)
        patch.setattr(review, "allocation", allocate)
        patch.setattr(review, "rules", rules)
        patch.setattr(review, "ballot", ballot)
        patch.setattr(review, "joint", joint)

        def report(work, terminal, assigned, ballots, views):
            patch.setattr(review, "analysis", lambda table: analysis(table, assigned))
            result = old_report(work, terminal, assigned, ballots, views)
            for name in (
                "execution_stop",
                "conditional_schedule_complete",
                "no_eligible_publication",
            ):
                result[name] = terminal[name]
            return result

        old_report = review.report
        patch.setattr(review, "report", report)
        return review.process(command, root, work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("initial", "seal-initial", "source", "seal-final", "report")
    )
    parser.add_argument("study", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    out = process(args.command, args.study.absolute(), args.review.absolute())
    if out is not None:
        print(json.dumps(out, ensure_ascii=False, indent=2))
