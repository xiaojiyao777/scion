"""Compare P5d-shaped independent reviews and verify excerpts against original bytes.

Run with the frozen form, two completed copies, and the review-to-original path
mapping. A finding may add an opportunity (available, none, unknown) and a
witness containing an attempt label and a trace citation. The attempt and
the exact original trace byte range must match to count as a shared reference.
Rubric semantics and independence remain the reviewers' responsibility.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

if __package__:
    from .p5_assessment import (
        DIMENSIONS,
        RATINGS,
        check_citation,
        fields,
        load,
        nonempty,
        require,
    )
else:
    from p5_assessment import (
        DIMENSIONS,
        RATINGS,
        check_citation,
        fields,
        load,
        nonempty,
        require,
    )


CITATION_KEYS = {"path", "start", "end", "quote"}
OPPORTUNITIES = {"available", "none", "unknown"}


def citation_objects(value):
    """Find ordinary citations even in optional descriptive parts of the form."""
    if isinstance(value, dict):
        if CITATION_KEYS <= value.keys():
            yield value
        else:
            for child in value.values():
                yield from citation_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from citation_objects(child)


def mapping_by_path(mapping):
    require(type(mapping) is list, "evidence mapping must be a list")
    result = {}
    for row in mapping:
        require(isinstance(row, dict), "invalid evidence mapping entry")
        path, origin = row.get("path"), row.get("origin")
        nonempty(path)
        nonempty(origin)
        require(path not in result, "duplicate evidence mapping")
        require(type(row.get("byte_offsets_preserved")) is bool, "missing offset mapping")
        if not row["byte_offsets_preserved"]:
            segments = row.get("unmodified_segments")
            require(type(segments) is list and bool(segments), "missing offset segments")
            last_end = 0
            for segment in segments:
                fields(segment, ("start", "end", "original_start"))
                start, end, original_start = (
                    segment[key] for key in ("start", "end", "original_start")
                )
                require(all(type(v) is int for v in (start, end, original_start))
                        and 0 <= last_end <= start < end and original_start >= 0,
                        "invalid offset segment")
                last_end = end
        result[path] = row
    return result


def check_original(citation, mapping, evidence_root, original_root):
    check_citation(citation, evidence_root)
    entry = mapping.get(citation["path"])
    require(entry is not None, "unmapped citation")
    start, end = citation["start"], citation["end"]
    if not entry["byte_offsets_preserved"]:
        segment = next((part for part in entry["unmodified_segments"]
                        if part["start"] <= start < end <= part["end"]), None)
        require(segment is not None, "citation is outside an unchanged offset segment")
        offset = segment["original_start"] - segment["start"]
        start, end = start + offset, end + offset
    original = dict(citation, path=entry["origin"], start=start, end=end)
    check_citation(original, original_root)
    return entry["origin"], start, end


def run_rows(form, slot_count):
    require(isinstance(form, dict), "invalid form")
    rows = form.get("runs")
    require(type(rows) is list and len(rows) == slot_count, f"expected all {slot_count} slots")
    by_id = {}
    for row in rows:
        require(isinstance(row, dict), "invalid slot")
        run_id = row.get("run_id")
        nonempty(run_id)
        require(run_id not in by_id, "duplicate slot")
        by_id[run_id] = row
    return by_id


def read_review(review, study, declared, validate_citation):
    rows = run_rows(review, len(declared))
    require(review.get("study") == study and rows.keys() == declared.keys(),
            "review must cover the frozen study and slots")
    nonempty(review.get("reviewer"))
    nonempty(review.get("independence_and_blinding"))
    for run_id, row in rows.items():
        terminal = row.get("terminal")
        nonempty(terminal)
        status_match = re.match(r"not_run(?=$|[\s:：;；,，(（—-])", terminal.strip())
        not_run = status_match is not None
        if not_run and terminal.strip() == "not_run":
            nonempty(row.get("disposition_reason"))
        findings = row.get("dimensions", {})
        require(isinstance(findings, dict) and set(findings) <= set(DIMENSIONS),
                "invalid dimensions")
        all_citations = list(citation_objects(row))
        for citation in all_citations:
            validate_citation(citation)
        summarized = {}
        for name in DIMENSIONS:
            finding = findings.get(name, {})
            require(isinstance(finding, dict), "invalid dimension finding")
            rating = finding.get("rating")
            reason = finding.get("reason")
            citations = finding.get("citations", [])
            witness = finding.get("witness")
            opportunity = finding.get("opportunity", "unknown")
            require(type(citations) is list
                    and all(isinstance(c, dict) and set(c) == CITATION_KEYS for c in citations),
                    "invalid dimension citations")
            require(type(opportunity) is str and opportunity in OPPORTUNITIES,
                    "invalid opportunity")
            if not_run:
                require(rating is None and reason is None and not citations
                        and witness is None and opportunity == "unknown",
                        "not_run cannot contain a dimension assessment")
            if rating is not None:
                require(type(rating) is str and rating in RATINGS, "invalid dimension rating")
                nonempty(reason)
            if rating in ("supported", "contradicted"):
                require(bool(citations), "rating needs a citation")
            if rating == "not_applicable":
                require(name == "continuity" and not run_id.startswith("open-")
                        and not run_id.endswith("-03"), "required dimension cannot be N/A")
            anchor = None
            if witness is not None:
                fields(witness, ("attempt", "trace"))
                attempt, trace = witness["attempt"], witness["trace"]
                nonempty(attempt)
                origin, start, end = validate_citation(trace)
                require(rating == "supported" and origin.startswith(f"runs/{run_id}/llm_traces/")
                        and origin.endswith(".json"), "witness must cite this slot's trace")
                anchor = {"attempt": attempt.strip(), "trace": origin, "start": start, "end": end}
            summarized[name] = {"rating": rating, "anchor": anchor, "opportunity": opportunity}
        rows[run_id] = {"not_run": not_run, "terminal": terminal,
                        "dimensions": summarized, "checked_citations": len(all_citations)}
    return rows


def compare(form, first, second, mapping, evidence_root, original_root):
    require(isinstance(form, dict), "invalid form")
    study = form.get("study")
    nonempty(study)
    slot_count = 4 if study == "p5-e2-open-diagnosis" else 8
    declared = run_rows(form, slot_count)
    for row in declared.values():
        fields(row.get("dimensions"), DIMENSIONS)
    paths = mapping_by_path(mapping)

    def validate_citation(citation):
        return check_original(citation, paths, evidence_root, original_root)

    studies = [read_review(review, study, declared, validate_citation)
               for review in (first, second)]
    reviewer_names = [review["reviewer"] for review in (first, second)]
    require(reviewer_names[0].strip().casefold() != reviewer_names[1].strip().casefold(),
            "two different reviewers required")
    outcomes = ("not_run", "missing", "both_na", "one_na", "agree", "disagree")
    counts = {name: dict.fromkeys(outcomes, 0) for name in DIMENSIONS}
    rows = []
    for run_id in declared:
        a, b = (review[run_id] for review in studies)
        require(a["not_run"] == b["not_run"], f"reviewers disagree on whether {run_id} ran")
        row = {"run_id": run_id, "not_run": a["not_run"], "terminals": [a["terminal"], b["terminal"]],
               "checked_citations": [a["checked_citations"], b["checked_citations"]],
               "dimensions": {}}
        for name in DIMENSIONS:
            fa, fb = a["dimensions"][name], b["dimensions"][name]
            ra, rb = fa["rating"], fb["rating"]
            if row["not_run"]:
                outcome = "not_run"
            elif ra is None or rb is None:
                outcome = "missing"
            elif ra == rb == "not_applicable":
                outcome = "both_na"
            elif "not_applicable" in (ra, rb):
                outcome = "one_na"
            else:
                outcome = "agree" if ra == rb else "disagree"
            counts[name][outcome] += 1
            row["dimensions"][name] = {
                "ratings": [ra, rb],
                "comparison": outcome,
                "opportunities": [fa["opportunity"], fb["opportunity"]],
                "common_witness_anchor": fa["anchor"] if fa["anchor"] == fb["anchor"] else None,
            }
        rows.append(row)
    for name, totals in counts.items():
        denominator = totals["agree"] + totals["disagree"]
        totals["denominator"] = denominator
        totals["agreement_rate"] = totals["agree"] / denominator if denominator else None
        totals["disagreement_rate"] = totals["disagree"] / denominator if denominator else None
        ratings = [row["dimensions"][name] for row in rows if not row["not_run"]]
        totals["both_no_opportunity"] = sum(r["opportunities"] == ["none", "none"] for r in ratings)
        totals["one_no_opportunity"] = sum(r["opportunities"].count("none") == 1 for r in ratings)
        totals["common_witness_anchors"] = sum(r["common_witness_anchor"] is not None for r in ratings)
    return {"scope": "Offline coverage, byte citations and paired ratings only",
            "study": study, "reviewers": reviewer_names, "dimensions": counts, "runs": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("form", "review_a", "review_b", "mapping"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--original-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = compare(load(args.form), load(args.review_a), load(args.review_b),
                         load(args.mapping), args.evidence_root, args.original_root)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
