"""Offline diagnostic for the reviewed 2026-12-08 formal P6 replication.

This reader assumes its task strata, protocol lengths, trace schema and step
order. Run the original review audit first. No other studies are pooled.

No scoring, proposal generation or execution. Slots without a single successful
response remain in the denominator. Their archived failures need only the sealed
chronology. Every successful H turn requires its original trace.
"""

import argparse
import json
from base64 import b64decode
from collections import Counter
from pathlib import Path
from statistics import median


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def load(path):
    return json.loads(path.read_bytes())


def encode(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def category(row):
    """Distinguish development-test artifacts from authored notes and observations."""
    origin = row["origin_ref"]
    if row["kind"] == "source":
        if origin.startswith("development-tests/"):
            return "test_source"
        if origin.startswith("observation-"):
            return "observation_source"
        return "workspace_source"
    if origin.startswith("development-tests/"):
        return "test_" + row["kind"]
    if origin.startswith("observation-"):
        return (
            "observation_record" if row["kind"] == "observation" else "observation_" + row["kind"]
        )
    return row["kind"]


def previous(index):
    return {
        r["ref"]: r
        for r in index
        if r["ref"].startswith("continuity/")
        and r["availability"] == "available"
        and r["bytes"] > 0
    }


def file_bytes(public, name):
    target = public / name
    require(
        not Path(name).is_absolute()
        and target.is_relative_to(public)
        and target.resolve(strict=True) == target
        and target.is_file(),
        "unsafe material path",
    )
    return target.read_bytes()


def load_test_outcome(public, row):
    ref = row["ref"]
    if not row["origin_ref"].endswith("/result.json"):
        return "other"
    return json.loads(file_bytes(public, ref))["feedback"].get("outcome", "unknown")


def column_size(index):
    """Offline size experiment, preserving order, fields, nulls and provenance."""
    fields, layouts, rows = [], {}, []
    for row in index:
        key = tuple(row)
        if key not in layouts:
            layouts[key] = len(fields)
            fields.append(key)
        rows.append([layouts[key], *row.values()])
    packed = encode({"fields": fields, "rows": rows})
    decoded = json.loads(packed)
    recovered = [
        dict(zip(decoded["fields"][i], values, strict=True)) for i, *values in decoded["rows"]
    ]
    require(encode(recovered) == encode(index), "lossy column projection")
    return len(packed)


def opportunity(turn, step, history, index, public, run, minimum):
    old = previous(index)
    other = [r for r in old.values() if r["kind"] not in {"source", "input"}]
    content = [
        r
        for r in other
        if r["kind"] in {"note", "observation"} or category(r) == "observation_output"
    ]
    sources = [r for r in old.values() if r["kind"] == "source"]
    unique_sources = {file_bytes(public, r["ref"]) for r in sources}
    outcomes = [load_test_outcome(public, r) for r in other if category(r) == "test_output"]
    remaining = run["formal_cap"] - run["formal_stages_used"]
    return {
        "trace": turn,
        "branch": step["branch_id"],
        "base": step.get("base_source_ref"),
        "history_items": len(history["history_index"]),
        "remaining_calls": run["provider_calls"]["remaining"],
        "remaining_stages": remaining,
        "promotion_reachable_by_stage_count": remaining >= minimum,
        "index_rows": len(index),
        "index_bytes": len(encode(index)),
        "source_rows": len(sources),
        "distinct_source_bodies": len(unique_sources),
        "source_row_bytes": sum(len(encode(r)) for r in sources),
        "old_items": dict(Counter(category(r) for r in old.values())),
        "test_outcomes": outcomes,
        "only_passing_tests": bool(outcomes) and set(outcomes) == {"passed"},
        "other": bool(other),
        "content": bool(content),
        "same_branch_other": any(r.get("branch") == step["branch_id"] for r in other),
        "same_branch_content": any(r.get("branch") == step["branch_id"] for r in content),
        "missing_dependencies": sum(bool(r.get("missing_dependencies")) for r in other),
        "actions": Counter(),
        "requested_categories": Counter(),
        "reads": [],
        "search_hits": Counter(),
        "handoffs_requested": 0,
        "system_bytes_over_turns": 0,
        "column_bytes_over_turns": 0,
        "observations": {},
        "index_bytes_over_turns": 0,
        "prompt_bytes_over_turns": 0,
    }


def received(result, entry, public, history, turn):
    ref = result["ref"]
    start, end = result["offset"], result["next_offset"]
    body = file_bytes(public, ref)
    require(
        len(body) == entry["bytes"]
        and result["encoding"] == "base64"
        and 0 <= start <= end <= len(body)
        and b64decode(result["data"], validate=True) == body[start:end],
        "delivered bytes differ from archive",
    )
    visible = [
        s["content"].encode()
        for s in history["visible_sources"]
        if entry["kind"] == "source" and s["path"] == entry["source_path"]
    ]
    return {
        "trace": turn,
        "ref": ref,
        "kind": entry["kind"],
        "category": category(entry),
        "origin": entry["origin_ref"],
        "start": start,
        "end": end,
        "full": start == 0 and end == len(body) and result["complete"],
        "same_as_visible_source": body in visible,
        "visible_with_extra_lf": body + b"\n" in visible,
    }


def sessions(campaign, trace_paths, chronology, plan):
    """Align fresh H starts with proposal steps, not validation or expansion rounds."""
    public = campaign / "public_research"
    steps = [
        s
        for s in load(campaign / "campaign_summary.json")["steps"]
        if s.get("verification_passed") is not None or not s.get("protocol_result")
    ]
    minimum = {"cvrp": 4, "warehouse": 3}[plan["stratum"].split("/")[0]]
    out = []
    seen = set()
    pending = None
    for turn, (path, meta) in enumerate(zip(trace_paths, chronology, strict=True), 1):
        if meta["request_kind"] != "hypothesis_research_turn":
            continue
        trace = json.loads(file_bytes(campaign / "llm_traces", path.name))
        context = trace["structured_context"]
        history = context["hypothesis_research"]
        index = context["research_material_index"]
        pub = context["public_observation"]
        response = trace.get("response") or {}
        require(
            trace["ok"] == meta["ok"] and response.get("action") == meta["action"],
            "chronology mismatch",
        )
        require(
            pub["phase"] == "hypothesis"
            and pub["materials_enabled"]
            and '"public_observation":' + encode(pub) in trace["user_prompt"]
            and '"research_material_index":' + encode(index) in trace["user_prompt"],
            "material index not delivered verbatim",
        )
        if history["turn_index"] == 0:
            require(len(out) < len(steps), "extra H session")
            step = steps[len(out)]
            run = dict(
                pub["research_run"],
                formal_cap=plan["budget"]["formal_evaluated_rounds"],
            )
            out.append(opportunity(turn, step, history, index, public, run, minimum))
            delivered = []
            pending = None
        require(out, "missing initial H turn")
        session = out[-1]
        if not trace["ok"]:
            continue
        session["system_bytes_over_turns"] += sum(
            len(b["text"].encode()) for b in trace["system_blocks"]
        )
        session["column_bytes_over_turns"] += column_size(index)
        session["index_bytes_over_turns"] += len(encode(index))
        session["prompt_bytes_over_turns"] += len(trace["user_prompt"].encode())
        session["actions"][response.get("action", "none")] += 1
        if response.get("action") == "finalize_hypothesis":
            session["handoffs_requested"] += bool(response.get("handoff_refs"))
            text = (response.get("hypothesis") or {}).get("hypothesis_text")
            if text and text == (step.get("hypothesis") or {}).get("text"):
                session["matched_hypothesis"] = True
        old = previous(index)
        if response.get("action") == "read_research" and response.get("ref") in old:
            session["requested_categories"][category(old[response["ref"]])] += 1
        # Tool results accumulate over turns. Count a new delivery once, including
        # repeated requests, and separately mark the first such range in the slot.
        results = pub["tool_results"]
        require(results[: len(delivered)] == delivered, "non-monotone H tool results")
        for item in results[len(delivered) :]:
            if not item.get("ok"):
                continue
            if item["action"] == "observe":
                for ref in item.get("output_refs", []):
                    session["observations"][ref] = turn
            if item["action"] == "search_research":
                session["search_hits"].update(
                    category(old[m["ref"]]) for m in item["matches"] if m["ref"] in old
                )
            if item["action"] == "read_research" and item["ref"] in old:
                require(pending and pending[0] == item["ref"], "unmatched material delivery")
                read = received(item, old[item["ref"]], public, pending[1], turn)
                pending = None
                key = (read["ref"], read["start"], read["end"])
                read["new_range"] = key not in seen
                seen.add(key)
                session["reads"].append(read)
        delivered = results
        if response.get("action") == "read_research":
            pending = (response["ref"], history)
    # A terminal allocation failure can occur before the last H dispatch.
    rest = steps[len(out) :]
    require(
        not rest
        or (
            len(rest) == 1
            and rest[0].get("failure_stage") == "proposal_hypothesis"
            and rest[0]["execution_outcome"]["reason_code"] == "PROVIDER_CALL_CAP_EXHAUSTED"
        ),
        f"cannot align H steps in {campaign.name}",
    )
    for step, session in zip(steps, out):
        require(
            not (step.get("hypothesis") or {}).get("text") or session.get("matched_hypothesis"),
            f"wrong hypothesis step in {campaign.name} at {session['trace']}",
        )
    return out


def citation_times(actual, rating, chronology):
    """Timing audit only. Do not assume a public file was produced at claim time."""
    paths = {m["path"]: i for i, m in enumerate(chronology, 1)}
    require(len(paths) == len(chronology), "ambiguous citation order")
    cited_files, turns = set(), set()
    for a in rating["assessments"]:
        assessment = json.loads(file_bytes(actual / "assessments", a["assessment_ref"]))
        for finding in assessment["findings"].values():
            for c in finding["citations"]:
                path = c["path"]
                if path in paths:
                    turns.add(paths[path])
                else:
                    require("/public_research/" in path, "unknown cited file")
                    cited_files.add(path.split("/public_research/", 1)[1])
    require(turns, "missing trace citations")
    return max(turns), sorted(cited_files)


def audit(root):
    actual = root / "private/reviews/actual"
    slots = {r["run_ref"]: r for r in load(actual / "manifest.json")["slots"]}
    blinded = {r["blind_ref"]: r for r in load(actual / "packet/inventory.json")}
    ratings = {r["run_ref"]: r for r in load(actual / "native-review-audit.json")["runs"]}
    plan = load(root / "run-plan.json")["sequential_runs"]
    results = load(root / "operator/execution/results.json")["dispositions"]
    rows = []
    for p, d in zip(plan, results, strict=True):
        ref = p["run_ref"]
        require(ref == d["run_ref"], "allocation mismatch")
        if p["arm"] != "C":
            continue
        slot, rating = slots[ref], ratings[ref]
        inv = blinded[slot["blind_ref"]]
        chronology = inv["chronology"]
        paths = [Path(t) for t in d.get("trace_refs", [])]
        campaign = root / slot["original_run_path"]
        require(
            campaign.is_relative_to(root) and campaign.resolve() == campaign, "unsafe campaign path"
        )
        require(
            inv["disposition"] == rating["disposition"] == d["disposition"]
            and len(paths)
            == len(chronology)
            == (0 if d["disposition"] == "not_run" else d["costs"]["physical_calls"])
            and paths == sorted(paths)
            and len(set(paths)) == len(paths)
            and all(t.parent == campaign / "llm_traces" for t in paths),
            "invalid inventory",
        )
        require(all(type(t["ok"]) is bool for t in chronology), "unknown reply status")
        claim_turn = last_citation = None
        public_files = []
        if rating["Y"]:
            claims = [review["claim_ref"] for review in rating["reviews"]]
            require(len(claims) == 2 and claims[0] == claims[1], "unmatched review pair")
            claim = claims[0].partition("#")[0]
            claim_turn = paths.index(root / claim) + 1
            last_citation, public_files = citation_times(actual, rating, chronology)
        replies = sum(t["ok"] is True for t in chronology)
        rows.append(
            {
                "slot": p["sequence"],
                "stratum": p["stratum"],
                "disposition": d["disposition"],
                "replies": replies,
                "trace_count": len(paths),
                "claim_turn": claim_turn,
                "last_trace_citation": last_citation,
                "public_citations": public_files,
                "sessions": sessions(campaign, paths, chronology, p) if replies else [],
            }
        )
    return rows


def summary(rows):
    later = [h for r in rows for h in r["sessions"][1:]]
    counts = {}
    for name in (
        "other",
        "content",
        "same_branch_other",
        "same_branch_content",
        "promotion_reachable_by_stage_count",
        "history_items",
        "missing_dependencies",
    ):
        counts[name] = {
            "sessions": sum(bool(h[name]) for h in later),
            "slots": sum(any(h[name] for h in r["sessions"][1:]) for r in rows),
        }
    reads = [v for h in later for v in h["reads"]]
    continuing = [r for r in rows if len(r["sessions"]) > 1]
    supported = [r for r in continuing if r["claim_turn"]]

    def with_content(r):
        return any(h["content"] for h in r["sessions"][1:])

    return {
        "assigned": len(rows),
        "dispositions": dict(Counter(r["disposition"] for r in rows)),
        "started_without_reply": sum(
            not r["replies"] and r["disposition"] != "not_run" for r in rows
        ),
        "with_reply": sum(bool(r["replies"]) for r in rows),
        "initial_h_with_source": sum(
            bool(r["sessions"] and r["sessions"][0]["source_rows"]) for r in rows
        ),
        "later_slots_with_reads": sum(any(h["reads"] for h in r["sessions"][1:]) for r in rows),
        "later_slots_with_non_source_reads": sum(
            any(v["kind"] != "source" for h in r["sessions"][1:] for v in h["reads"]) for r in rows
        ),
        "with_later_h": sum(len(r["sessions"]) > 1 for r in rows),
        "later_h": len(later),
        "opportunities": counts,
        "remaining_stages": dict(Counter(h["remaining_stages"] for h in later)),
        "remaining_calls_median": median([h["remaining_calls"] for h in later]) if later else None,
        "without_content_passing_tests_only": sum(
            not h["content"] and h["only_passing_tests"] for h in later
        ),
        "later_test_outcomes": dict(Counter(o for h in later for o in h["test_outcomes"])),
        "later_h_actions": sum((h["actions"] for h in later), Counter()),
        "later_read_requests": sum((h["requested_categories"] for h in later), Counter()),
        "later_received": dict(Counter(v["category"] for v in reads)),
        "later_new_ranges": dict(Counter(v["category"] for v in reads if v["new_range"])),
        "later_search_hits": sum((h["search_hits"] for h in later), Counter()),
        "later_source_match": sum(v["same_as_visible_source"] for v in reads),
        "later_source_match_extra_lf": sum(v["visible_with_extra_lf"] for v in reads),
        "later_handoff_requests": sum(h["handoffs_requested"] for h in later),
        "with_later_h_and_joint_claim": len(supported),
        "with_content_and_joint_claim": sum(with_content(r) for r in supported),
        "with_content_without_joint_claim": sum(
            with_content(r) and not r["claim_turn"] for r in continuing
        ),
        "trace_cited_at_or_after_second": sum(
            r["last_trace_citation"] >= r["sessions"][1]["trace"] for r in supported
        ),
        "citing_later_observation": [
            r["slot"]
            for r in supported
            if any(f in h["observations"] for h in r["sessions"][1:] for f in r["public_citations"])
        ],
        "also_citing_public_files": sum(bool(r["public_citations"]) for r in supported),
        "later_index_totals": {
            key: sum(h[key] for h in later)
            for key in (
                "index_rows",
                "source_rows",
                "distinct_source_bodies",
                "source_row_bytes",
                "index_bytes",
                "column_bytes_over_turns",
                "index_bytes_over_turns",
                "prompt_bytes_over_turns",
                "system_bytes_over_turns",
            )
        },
        "joint_claims": sum(bool(r["claim_turn"]) for r in rows),
        "claim_before_second_or_no_second": sum(
            bool(r["claim_turn"])
            and (len(r["sessions"]) < 2 or r["claim_turn"] < r["sessions"][1]["trace"])
            for r in rows
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = audit(args.study.resolve(strict=True))
    report = {
        "scope": "Post-hoc C arm diagnostic. Delivery and timing only. No inference of relevance, "
        "actual use, opportunity to improve or campaign effect.",
        "summary": summary(rows),
        "strata": {
            s: summary([r for r in rows if r["stratum"] == s])
            for s in sorted({r["stratum"] for r in rows})
        },
        "rows": rows,
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
