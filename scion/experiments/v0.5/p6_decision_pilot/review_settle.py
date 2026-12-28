"""Private operator commands after terminal-only review_packet.py ROOT WORK.

Run with ROOT WORK followed by:
  seal first initial FIRST.json   (and likewise second)
  seal first decision FIRST-SUPPLEMENT.json   (and likewise second)
  align   (only after the four originals have been independently finalized)
  report  (after saving a completed copy of pairs.json as alignment.json)
The chair checks actual source, receipt, chronology, scope and semantic identity
on the sealed anchors only. Each pair needs same/different/unresolved and reason.
Do not expose WORK outside WORK/packet to reviewers or the research runtime.
"""

import argparse
import os
import zipfile
from collections import defaultdict
from pathlib import Path

from p6_decision_pilot import review_packet, review_prepare, storage
from tools import p6_mechanism_study as study
from tools.p5_assessment import fields, load, nonempty, require, write_new
from tools.p5_e2_review import check_original, citation_objects, mapping_by_path

REVIEWERS = ("first", "second")
VOTES = ("supported", "not_supported", "insufficient")


def _event(event):
    fields(event, ("event", "citations"))
    nonempty(event["event"])
    require(
        type(event["citations"]) is list and event["citations"],
        "event without evidence",
    )
    for citation in event["citations"]:
        fields(citation, ("path", "start", "end", "quote"))


def _supplement(row):
    fields(row, review_prepare._decision(row["blind_ref"]))
    fields(row["anchors"], review_prepare.ANCHORS)
    require(row["strict"] in VOTES, "invalid supplementary judgment")
    require(
        row["route"] in (None, "same_session", "handoff", "later_attempt"),
        "invalid route",
    )
    for key in (
        "primary_scope_and_falsifier",
        "first_opportunity_and_break",
        "explanation",
        "counterfactual",
    ):
        nonempty(row[key])
    for key in ("subsequent_h_sessions", "other_findings"):
        require(type(row[key]) is list, "invalid session or finding list")
    for event in row["subsequent_h_sessions"]:
        _event(event)
    for event in row["anchors"].values():
        if event is not None:
            _event(event)
    if row["strict"] == "supported":
        require(
            row["route"] and all(row["anchors"].values()), "incomplete strict chain"
        )


def _sheet(work, reviewer, kind):
    return work / "sealed" / f"{reviewer}-{kind}.json"


def _read(path, kind, labels):
    data = load(path)
    fields(data, ("slots",))
    entries = data["slots"]
    require(
        type(entries) is list and len(entries) == len(labels),
        "expected every started slot",
    )
    rows = {row["blind_ref"]: row for row in entries}
    require(rows.keys() == labels, "missing, duplicate or unexpected slot")
    for label, row in rows.items():
        nonempty(row["reviewer_ref"])
        if kind == "decision":
            _supplement(row)
        else:
            fields(row, review_prepare._initial(label))
            require(row["judgment"] in VOTES, "invalid primary judgment")
            nonempty(row["reason"])
            require(
                (row["claim"] is not None) == (row["judgment"] == "supported"),
                "invalid claim",
            )
        for c in citation_objects(row):
            fields(c, ("path", "start", "end", "quote"))
            nonempty(c["path"])
            nonempty(c["quote"])
            require(
                c["path"].startswith(label + "/")
                and type(c["start"]) is int
                and type(c["end"]) is int
                and 0 <= c["start"] < c["end"]
                and c["end"] - c["start"] == len(c["quote"].encode()),
                "invalid citation scope or range",
            )
    require(
        len({r["reviewer_ref"] for r in entries}) <= 1, "multiple reviewers in a sheet"
    )
    return rows


def _started(work):
    return {
        s["blind_ref"]
        for s in load(work / "packet/inventory.json")
        if s["disposition"] != "not_run"
    }


def seal(work, reviewer, kind, source):
    require((work / "ready.json").is_file(), "blind packet not ready")
    labels = _started(work)
    rows = _read(source, kind, labels)
    manifest = load(work / "manifest.json")
    mapping = mapping_by_path(manifest["mapping"])
    slots = {item["blind_ref"]: item for item in manifest["slots"]}
    for label, row in rows.items():
        for citation in citation_objects(row):
            require(citation["path"] in mapping, "unmapped citation")
        if kind == "initial":
            # Validate form shape now, before freezing the original. Byte and
            # semantic checks occur after both independent sheets are closed.
            def coordinates(citation, *scope):
                fields(citation, ("path", "start", "end", "quote"))
                return (
                    mapping[citation["path"]]["origin"],
                    citation["start"],
                    citation["end"],
                )

            if row["claim"]:
                require(
                    row["claim"]["path"] != f"{label}/question.json",
                    "claim must be researcher-authored",
                )
            summary = _summary(row, slots[label], mapping, reviewer)
            study._audit_assessment(summary, row, (label, None), None, coordinates)
    if kind == "decision":
        initial = _sheet(work, reviewer, "initial")
        require(initial.is_file(), "seal own initial before supplement")
        for label, prior in _read(initial, "initial", labels).items():
            require(
                prior["reviewer_ref"] == rows[label]["reviewer_ref"], "changed reviewer"
            )
    target = _sheet(work, reviewer, kind)
    target.parent.mkdir(mode=0o700, exist_ok=True)
    with target.open("xb") as f:
        f.write(source.read_bytes())
    target.chmod(0o400)


def _summary(row, slot, paths, reviewer):
    claim = row["claim"]
    ref = None
    if claim is not None:
        require(claim["path"] in paths, "unmapped claim")
        ref = f"{paths[claim['path']]['origin']}#{claim['start']}:{claim['end']}"
    return {
        "run_ref": slot["run_ref"],
        "reviewer_ref": row["reviewer_ref"],
        "assessment_ref": f"{reviewer}-{slot['blind_ref']}.json",
        "judgment": row["judgment"],
        "reason": row["reason"],
        "claim_ref": ref,
    }


def _materialize(work, label, sheets, paths):
    """Only materialize cited ZIP ranges, preserving UTF-8 offsets for the native archive audit."""
    grouped = defaultdict(list)
    for citation in citation_objects(sheets):
        path = citation["path"]
        require(
            path in paths and path.startswith(label + "/"),
            "unmapped or foreign citation",
        )
        study._relative_ref(path)
        grouped[path].append(citation)
    with zipfile.ZipFile(work / "packet" / f"{label}.zip") as z:
        for path, citations in grouped.items():
            data = z.read(path)
            dst = work / "evidence" / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            with dst.open("xb") as stream:
                for c in citations:
                    stream.seek(c["start"])
                    stream.write(data[c["start"] : c["end"]])
            dst.chmod(0o400)


def _pairs(root, work, *, stage):
    require((work / "ready.json").is_file(), "blind packet not ready")
    require(storage.check(root, "reviewing")["ok"], "storage floor")
    slots, results, _ = review_packet.terminal(root)
    ledger = {r["run_ref"]: r for r in results["dispositions"]}
    manifest = load(work / "manifest.json")
    require(manifest["slots"] == slots, "allocation changed")
    paths = mapping_by_path(manifest["mapping"])
    labels = {
        s["blind_ref"]
        for s in slots
        if ledger[s["run_ref"]]["disposition"] != "not_run"
    }
    require(labels == _started(work), "started slots changed")
    tables = {
        k: [_read(_sheet(work, r, k), k, labels) for r in REVIEWERS]
        for k in ("initial", "decision")
    }
    if stage:
        for name in ("evidence", "assessments"):
            (work / name).mkdir(mode=0o700)
    pairs = {"primary": {}, "decision": {}}
    for slot in slots:
        label = slot["blind_ref"]
        if label not in labels:
            continue
        initials = [table[label] for table in tables["initial"]]
        decisions = [table[label] for table in tables["decision"]]
        require(
            [v["reviewer_ref"] for v in initials]
            == [v["reviewer_ref"] for v in decisions],
            "reviewer changed",
        )
        summaries = [
            _summary(row, slot, paths, r)
            for row, r in zip(initials, REVIEWERS, strict=True)
        ]
        for raw, summary in zip(initials, summaries, strict=True):
            dst = work / "assessments" / summary["assessment_ref"]
            if stage:
                write_new(dst, raw)
                dst.chmod(0o400)
            require(load(dst) == raw, "assessment differs from sealed original")
        if stage:
            _materialize(work, label, initials + decisions, paths)
        results["reviews"].extend(summaries)
        if ledger[slot["run_ref"]]["evidence_status"] == "usable":
            if (
                summaries[0]["claim_ref"]
                and summaries[0]["claim_ref"] == summaries[1]["claim_ref"]
            ):
                pairs["primary"][label] = {"judgment": None, "reason": None}
            if all(v["strict"] == "supported" for v in decisions):
                pairs["decision"][label] = {"judgment": None, "reason": None}
    require(storage.check(root, "reviewing")["ok"], "storage floor")
    study._rows(load(root / "assignment.json"), results)
    return results, manifest, pairs, tables["decision"]


def align(root, work):
    _, _, pairs, _ = _pairs(root, work, stage=True)
    write_new(work / "pairs.json", pairs)


def _check_pair(pair):
    fields(pair, ("judgment", "reason"))
    nonempty(pair["reason"])
    require(
        pair["judgment"] in ("same", "different", "unresolved"),
        "unknown semantic judgment",
    )


def _strict(root, work, slot, rows, paths, pair, usable):
    problems = []
    votes = [r["strict"] for r in rows]
    for r in rows:
        for c in citation_objects(r):
            try:
                origin, _, _ = check_original(c, paths, work / "evidence", root)
                require(
                    Path(slot["original_run_path"]) in Path(origin).parents,
                    "supplement outside campaign",
                )
            except ValueError as err:
                problems.append(
                    {
                        "reviewer_ref": r["reviewer_ref"],
                        "path": c["path"],
                        "issue": str(err),
                    }
                )
    outcome = "unknown"
    if usable and len(rows) == 2 and not problems:
        if votes == ["not_supported"] * 2:
            outcome = "jointly_not_supported"
        if pair and pair["judgment"] == "same" and rows[0]["route"] == rows[1]["route"]:
            outcome = "jointly_supported"
    return {
        **slot,
        "outcome": outcome,
        "alignment": pair,
        "issues": problems,
        "votes": rows,
        "route": rows[0]["route"] if outcome == "jointly_supported" else None,
    }


def report(root, work):
    results, manifest, required, decisions = _pairs(root, work, stage=False)
    agreement = load(work / "alignment.json")
    fields(agreement, required)
    for key, group in agreement.items():
        fields(group, required[key])
        for pair in group.values():
            _check_pair(pair)
    paths = mapping_by_path(manifest["mapping"])
    ledger = {r["run_ref"]: r for r in results["dispositions"]}
    supplements = []
    for slot in manifest["slots"]:
        label, ref = slot["blind_ref"], slot["run_ref"]
        if label in agreement["primary"]:
            votes = [r for r in results["reviews"] if r["run_ref"] == ref]
            results["semantic_reconciliations"].append(
                {
                    "run_ref": ref,
                    "assessment_refs": [r["assessment_ref"] for r in votes],
                    "claim_ref": votes[0]["claim_ref"],
                    **agreement["primary"][label],
                }
            )
        supplements.append(
            _strict(
                root,
                work,
                slot,
                [d[label] for d in decisions if label in d],
                paths,
                agreement["decision"].get(label),
                ledger[ref]["evidence_status"] == "usable",
            )
        )
    args = load(root / "declaration.json"), load(root / "assignment.json"), results
    archive = {
        "manifest": manifest,
        "assessment_root": work / "assessments",
        "evidence_root": work / "evidence",
        "original_root": root,
    }
    audit = study.audit_reviews(*args, **archive, preserve_unverified=True)
    pilot = study.pilot(*args, archive=archive)
    require(pilot["review_audit"] == audit, "inconsistent native audit")
    for name, value in (
        ("reviewed-results", results),
        ("audit", audit),
        ("decisions", supplements),
        ("pilot", pilot),
    ):
        write_new(work / (name + ".json"), value)
    return pilot


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("study", type=Path)
    parser.add_argument("work", type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    seal_parser = actions.add_parser("seal")
    seal_parser.add_argument("reviewer", choices=REVIEWERS)
    seal_parser.add_argument("form", choices=("initial", "decision"))
    seal_parser.add_argument("source", type=Path)
    actions.add_parser("align")
    actions.add_parser("report")
    opts = parser.parse_args()
    os.umask(0o077)
    root, work = opts.study.resolve(strict=True), opts.work.resolve(strict=True)
    if opts.action == "seal":
        seal(work, opts.reviewer, opts.form, opts.source)
    elif opts.action == "align":
        align(root, work)
    else:
        plan = report(root, work)
        print(plan["planning_scope"], plan["repetitions_per_stratum"])
