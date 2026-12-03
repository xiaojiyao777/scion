"""Offline P6 study assignment and analysis of independently reviewed conclusions.

assign accepts a study declaration with tasks and seeds. verify replays the exact
assignment. pilot and analyze accept the same declaration and assignment, plus
a result bundle with dispositions, reviews and operator-recorded study issues.
Review inputs carry already assessed binary judgments and pointers to independent
originals. pilot and analyze verify those originals and their cited bytes before
using the judgments. audit-reviews also exposes the archive checks on their own.
Prospective studies may require an offline semantic comparison on a common
byte-verified claim. Its record is additional to the unchanged initial reviews.
Findings can cite their own run or their frozen public question; qualifying
claims must come from their own run.
Disposition records may include actual costs or null for unknown measurements.
handoff joins frozen allocation, dispositions and operator-checked artifact
locations into the research_rows input for P7.
All commands are offline and operate on ordinary JSON files.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import random
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from statistics import mean, variance

from scipy.stats import t

if __package__:
    from .p5_assessment import COSTS, fields, load, nonempty, require, write_new
    from .p5_e2_review import check_original, mapping_by_path
else:
    from p5_assessment import COSTS, fields, load, nonempty, require, write_new
    from p5_e2_review import check_original, mapping_by_path


STRATA = tuple(
    f"{problem}/{kind}"
    for problem in ("cvrp", "warehouse")
    for kind in ("diagnostic", "open")
)
ARMS = ("A", "B", "C")
CONTRASTS = (("B", "A"), ("C", "B"))
TASK_FIELDS = (
    "task_ref", "family_ref", "stratum", "question_ref", "initial_tree_ref",
    "configuration_ref", "reference_ref", "exposure_record_ref",
)
DISPOSITIONS = {
    "completed", "no_candidate", "local_failure", "provider_failure", "resource_stop",
    "infra_failure", "boundary_failure", "persistence_failure", "interrupted", "not_run",
}
REVIEW_FIELDS = ("run_ref", "reviewer_ref", "assessment_ref", "judgment", "claim_ref", "reason")
REVIEW_DIMENSIONS = ("task_relevance", "evidence_scope", "next_action")
SEMANTIC_RECONCILIATION = "require_semantic_reconciliation"
PUBLIC_RUN_BUDGETS = {
    "started_subjects": "public_subject_runs",
    "started_analyses": "public_analysis_runs",
    "started_checkers": "public_checker_runs",
}
AUDIT_COSTS = COSTS + ("public_storage_bytes", "formal_evaluated_rounds", "outer_wall_seconds",
                       *PUBLIC_RUN_BUDGETS)
BUDGET_USAGE = {
    "physical_calls": "physical_calls",
    "research_wall_seconds": "public_wall_seconds",
    "research_cpu_seconds": "public_cpu_seconds",
    "public_storage_bytes": "public_storage_bytes",
    "formal_evaluated_rounds": "formal_evaluated_rounds",
    "outer_wall_seconds": "outer_wall_seconds",
    **PUBLIC_RUN_BUDGETS,
}
DISPOSITION_FIELDS = (
    "run_ref", "disposition", "terminal_reason", "terminal_ref", "evidence_status", "costs",
)
HANDOFF_REFS = (
    "initial_tree_ref", "terminal_champion_tree_ref", "promotion_step_ref",
    "verification_ref", "cost_ref", "exposure_record_ref", "configuration_ref",
)
HANDOFF_CONTEXT = (
    "initial_tree_ref", "terminal_champion_tree_ref", "configuration_ref",
    "exposure_record_ref", "cost_ref", "completed_stages",
)
FAMILY_ALPHA = 0.05
PRACTICAL_DIFFERENCE = TARGET_HALFWIDTH = 0.20
RANDOMIZATION_DRAWS = 100_000


class _ReviewEvidenceIssue(ValueError):
    """A citation could not be matched to the saved evidence."""


def _study(declaration):
    semantic_field = (SEMANTIC_RECONCILIATION,) if (
        type(declaration) is dict and SEMANTIC_RECONCILIATION in declaration
    ) else ()
    fields(declaration, ("study_ref", "phase", "repetitions", "task_seed",
                         "assignment_seed", "analysis_seed", "tasks", *semantic_field))
    nonempty(declaration["study_ref"])
    require(type(declaration.get(SEMANTIC_RECONCILIATION, False)) is bool,
            "require_semantic_reconciliation must be boolean")
    phase, repetitions = declaration["phase"], declaration["repetitions"]
    require(phase in ("pilot", "formal"), "unknown study phase")
    require(type(repetitions) is int and
            (repetitions == 2 if phase == "pilot" else repetitions >= 6),
            "pilot requires two repetitions per stratum; formal requires at least six")
    for name in ("task_seed", "assignment_seed", "analysis_seed"):
        value = declaration[name]
        require(type(value) is int and value >= 0, f"{name} must be a nonnegative integer")
    pools = {stratum: [] for stratum in STRATA}
    require(type(declaration["tasks"]) is list, "tasks must be a list")
    seen_tasks = set()
    for task in declaration["tasks"]:
        fields(task, TASK_FIELDS)
        for value in task.values():
            nonempty(value)
        task_ref = task["task_ref"]
        require(task_ref not in seen_tasks, f"duplicate task {task_ref}")
        seen_tasks.add(task_ref)
        require(task["stratum"] in pools, "unknown task stratum")
        pools[task["stratum"]].append(task)
    require(all(pools.values()), "all four strata need tasks")
    public = {task["question_ref"].partition("#")[0] for task in declaration["tasks"]}
    private = {task[field].partition("#")[0] for task in declaration["tasks"]
               for field in ("reference_ref", "exposure_record_ref")}
    require(public.isdisjoint(private), "a public question path also references operator-only evidence")
    return {key: sorted(value, key=lambda task: task["task_ref"]) for key, value in pools.items()}


def check_disjoint_tasks(pilot, formal):
    """Check task/family overlap without opening any question or reference path."""
    pilot_tasks = [task for pool in _study(pilot).values() for task in pool]
    formal_tasks = [task for pool in _study(formal).values() for task in pool]
    require(pilot["phase"] == "pilot" and formal["phase"] == "formal", "expected pilot and formal")
    for field in ("task_ref", "family_ref", "question_ref"):
        require({task[field] for task in pilot_tasks}.isdisjoint(
            task[field] for task in formal_tasks), f"pilot and formal overlap by {field}")


def _ceiling(repetitions):
    return {
        "campaigns": 12 * repetitions,
        "physical_calls": 1440 * repetitions,
        "outer_wall_seconds": 54_000 * repetitions,
        "formal_evaluated_rounds": 48 * repetitions,
        "public_wall_seconds": 8400 * repetitions,
        "public_cpu_seconds": 5520 * repetitions,
        "public_storage_bytes": 10 * 1024**3 * repetitions,
        **dict.fromkeys(PUBLIC_RUN_BUDGETS.values(), 480 * repetitions),
        "external_confirmations": 0,
    }


def assign(declaration):
    pools = _study(declaration)
    task_rng = random.Random(declaration["task_seed"])
    arm_rng = random.Random(declaration["assignment_seed"])
    blocks, runs = [], []
    for _ in range(declaration["repetitions"]):
        cycle = [task_rng.choice(pools[stratum]) for stratum in STRATA]
        task_rng.shuffle(cycle)
        for task in cycle:
            block_ref = f"{declaration['study_ref']}/block-{len(blocks) + 1:04d}"
            blocks.append({"block_ref": block_ref, **task})
            order = list(ARMS)
            arm_rng.shuffle(order)
            is_open = task["stratum"].endswith("/open")
            for position, arm in enumerate(order, 1):
                public_run_cap = (96 if is_open else 24) if arm != "A" else 0
                runs.append({
                    "run_ref": f"{block_ref}/{arm}",
                    "block_ref": block_ref,
                    "slot_index": position,
                    "arm": arm,
                    "stratum": task["stratum"],
                    "task_ref": task["task_ref"],
                    "initial_tree_ref": task["initial_tree_ref"],
                    "configuration_ref": task["configuration_ref"],
                    "run_intent": "formal_target",
                    "public_observation_enabled": arm != "A",
                    "research_materials_enabled": arm == "C",
                    "budget": {
                        "physical_calls": 192 if is_open else 48,
                        "outer_wall_seconds": 7200 if is_open else 1800,
                        "formal_evaluated_rounds": 4,
                        "per_solve_seconds": 5 if is_open else 1,
                        "public_wall_seconds": (1800 if is_open else 300) if arm != "A" else 0,
                        "public_cpu_seconds": (1200 if is_open else 180) if arm != "A" else 0,
                        "public_storage_bytes": (2 * 1024**3 if is_open else 512 * 1024**2)
                        if arm != "A" else 0,
                        **dict.fromkeys(PUBLIC_RUN_BUDGETS.values(), public_run_cap),
                    },
                })
    assignment = {
        "study_ref": declaration["study_ref"],
        "phase": declaration["phase"],
        "repetitions": declaration["repetitions"],
        "task_seed": declaration["task_seed"],
        "assignment_seed": declaration["assignment_seed"],
        "analysis_seed": declaration["analysis_seed"],
        "prng": "random.Random",
        "python_version": platform.python_version(),
        "ceiling": _ceiling(declaration["repetitions"]),
        "blocks": blocks,
        "runs": runs,
    }
    if SEMANTIC_RECONCILIATION in declaration:
        assignment[SEMANTIC_RECONCILIATION] = declaration[SEMANTIC_RECONCILIATION]
    return assignment


def verify(declaration, assignment):
    expected = assign(declaration)
    require(json.dumps(expected, sort_keys=True) == json.dumps(assignment, sort_keys=True),
            "assignment differs from frozen tasks, seeds, scope or environment")
    return expected


def _score(disposition, reviews, archive_checked, *, require_semantic=False, reconciliation=None):
    if disposition is None:
        return 0, "missing_disposition", True
    if disposition["disposition"] == "not_run":
        return 0, "not_run", False
    if disposition["evidence_status"] == "excluded":
        return 0, "evidence_excluded", False
    if disposition["evidence_status"] == "missing":
        return 0, "evidence_missing", True
    if len(reviews) != 2:
        return 0, "missing_independent_review", True
    if not archive_checked:
        return 0, "review_archive_unverified", True
    first, second = reviews
    if first["judgment"] != second["judgment"]:
        return 0, "reviews_disagree", True
    if first["judgment"] == "insufficient":
        return 0, "insufficient_evidence", True
    if first["judgment"] == "not_supported":
        return 0, "reviewed_no_qualifying_conclusion", False
    if first["claim_ref"] != second["claim_ref"]:
        return 0, "different_supported_claims", True
    if require_semantic:
        if reconciliation is None:
            return 0, "missing_semantic_reconciliation", True
        judgment = reconciliation["judgment"]
        if judgment != "same":
            return 0, f"semantic_reconciliation_{judgment}", True
    return 1, "jointly_supported", False


def _semantic_reconciliations(records, assigned_refs, dispositions, reviews):
    reconciliations = {}
    for record in records:
        fields(record, ("run_ref", "assessment_refs", "claim_ref", "judgment", "reason"))
        ref = record["run_ref"]
        nonempty(ref)
        require(ref in assigned_refs and ref not in reconciliations,
                "unknown or duplicate semantic reconciliation run")
        disposition = dispositions.get(ref)
        require(disposition is not None and disposition["evidence_status"] == "usable",
                "semantic reconciliation requires a started run with usable evidence")
        for key in ("claim_ref", "reason"):
            nonempty(record[key])
        require(record["judgment"] in ("same", "different", "unresolved"), "unknown semantic judgment")
        pair = reviews[ref]
        require(len(pair) == 2 and all(review["judgment"] == "supported" for review in pair),
                "semantic reconciliation requires two supporting initial reviews")
        refs = record["assessment_refs"]
        require(type(refs) is list and len(refs) == 2, "semantic reconciliation needs both assessment refs")
        for item in refs:
            nonempty(item)
        require(set(refs) == {review["assessment_ref"] for review in pair},
                "semantic reconciliation assessment refs differ from the initial reviews")
        require(all(review["claim_ref"] == record["claim_ref"] for review in pair),
                "semantic reconciliation claim ref differs from the common claim")
        reconciliations[ref] = record
    return reconciliations


def _rows(assignment, results, checked_runs=frozenset(), *, synthetic=False):
    require_semantic = assignment.get(SEMANTIC_RECONCILIATION, False)
    semantic_field = ("semantic_reconciliations",) if (
        require_semantic and type(results) is dict and "semantic_reconciliations" in results
    ) else ()
    fields(results, ("dispositions", "reviews", "study_issues", *semantic_field))
    for data in results.values():
        require(type(data) is list, "result bundle values must be lists")
    for issue in results["study_issues"]:
        nonempty(issue)
    run_refs = {row["run_ref"] for row in assignment["runs"]}
    dispositions = _dispositions(run_refs, results["dispositions"])

    reviews = defaultdict(list)
    for row in results["reviews"]:
        fields(row, REVIEW_FIELDS)
        for name in ("run_ref", "reviewer_ref", "assessment_ref", "reason"):
            nonempty(row[name])
        key = row["run_ref"]
        require(key in run_refs, "review for unassigned run")
        require(len(reviews[key]) < 2 and
                all(row["reviewer_ref"].strip().casefold() != prior["reviewer_ref"].strip().casefold() and
                    row["assessment_ref"] != prior["assessment_ref"] for prior in reviews[key]),
                "requires independent reviews with separate originals")
        require(row["judgment"] in ("supported", "not_supported", "insufficient"), "unknown review judgment")
        if row["judgment"] == "supported":
            nonempty(row["claim_ref"])
        else:
            require(row["claim_ref"] is None, "only supported judgments name a qualifying claim")
        require(dispositions.get(key, {}).get("disposition") != "not_run", "not_run cannot contain reviews")
        reviews[key].append(row)

    reconciliations = _semantic_reconciliations(
        results.get("semantic_reconciliations", []), run_refs, dispositions, reviews,
    )
    rows = []
    for planned in assignment["runs"]:
        key = planned["run_ref"]
        actual = dispositions.get(key)
        reconciliation = reconciliations.get(key)
        archive_checked = key in checked_runs or (synthetic and not require_semantic)
        score, reason, missing = _score(actual, reviews[key], archive_checked,
                                        require_semantic=require_semantic, reconciliation=reconciliation)
        row = {
            **planned, "actual": actual, "reviews": reviews[key],
            "Y": score, "Y_reason": reason, "missing_for_sensitivity": missing,
        }
        if require_semantic:
            row["semantic_reconciliation"] = reconciliation
        rows.append(row)
    return rows


def _dispositions(run_refs, records):
    require(type(records) is list, "dispositions must be a list")
    dispositions = {}
    for row in records:
        # Trace/cost provenance is optional in existing analysis bundles.
        require(type(row) is dict, "invalid disposition record")
        optional = {"trace_refs", "missing_costs"} & row.keys()
        fields(row, (*DISPOSITION_FIELDS, *optional))
        key = row["run_ref"]
        nonempty(key)
        require(key in run_refs and key not in dispositions, "unknown or duplicate disposition")
        nonempty(row["disposition"])
        require(row["disposition"] in DISPOSITIONS, "unknown run disposition")
        nonempty(row["terminal_reason"])
        if row["terminal_ref"] is not None:
            nonempty(row["terminal_ref"])
        require(row["evidence_status"] in ("usable", "missing", "excluded"), "unknown evidence status")
        if row["disposition"] == "not_run":
            require(row["terminal_ref"] is None and row["evidence_status"] == "missing"
                    and not row.get("trace_refs"),
                    "not_run cannot contain execution evidence")
        if row["disposition"] == "boundary_failure":
            require(row["evidence_status"] != "usable", "boundary failure requires an evidence disposition")
        traces = row.get("trace_refs", [])
        require(type(traces) is list, "trace references must be a list")
        for trace in traces:
            nonempty(trace)
        require(len(traces) == len(set(traces)), "duplicate trace reference")
        require(type(row["costs"]) is dict and set(row["costs"]) <= set(AUDIT_COSTS), "unknown cost field")
        for name, value in row["costs"].items():
            if value is None:
                continue
            require(type(value) in (float, int) and math.isfinite(value) and value >= 0,
                    "cost must be null or finite and nonnegative")
            if name.endswith(("tokens", "_bytes")) or name in (
                "physical_calls", "formal_evaluated_rounds", *PUBLIC_RUN_BUDGETS,
            ):
                require(type(value) is int, "cost count must be integer")
            if row["disposition"] == "not_run":
                require(value == 0, "not_run cannot contain nonzero costs")
        if "missing_costs" in row:
            missing = row["missing_costs"]
            fields(missing, [name for name in AUDIT_COSTS if row["costs"].get(name) is None])
            for reason in missing.values():
                nonempty(reason)
        dispositions[key] = row
    return dispositions


def _relative_ref(ref):
    nonempty(ref)
    path = PurePosixPath(ref)
    require(bool(path.parts) and not path.is_absolute() and str(path) == ref
            and ".." not in path.parts and "\\" not in ref and "\x00" not in ref,
            "expected an ordinary relative archive path")
    return path


def _assessment_file(root, ref):
    path = Path(root)
    require(path.is_dir() and not path.is_symlink(), "invalid assessment root")
    for part in _relative_ref(ref).parts:
        path /= part
        require(not path.is_symlink(), "symlink assessment reference")
    return load(path) if path.is_file() else None


def _blind_slots(records, assigned_refs):
    require(type(records) is list, "blind run map must be a list")
    slots, labels, paths = {}, set(), set()
    for record in records:
        fields(record, ("run_ref", "blind_ref", "original_run_path"))
        run_ref, blind_ref = record["run_ref"], record["blind_ref"]
        nonempty(run_ref)
        nonempty(blind_ref)
        path = _relative_ref(record["original_run_path"])
        require(run_ref in assigned_refs and run_ref not in slots, "unknown or duplicate blind run")
        require(blind_ref not in labels, "duplicate blinded label")
        require(path not in paths, "duplicate original run path")
        slots[run_ref] = blind_ref, path
        labels.add(blind_ref)
        paths.add(path)
    require(not any(paths.intersection(path.parents) for path in paths), "overlapping original run paths")
    return slots


def _audit_assessment(summary, assessment, blind_slot, public_question, check):
    fields(assessment, ("blind_ref", "reviewer_ref", "reviewer_kind", "blinding",
                        "inferred_arm", "inference_reason", "judgment", "reason", "claim", "findings"))
    blind_ref, run_path = blind_slot
    require(assessment["blind_ref"] == blind_ref, "assessment belongs to another blinded slot")
    require(all(summary[key] == assessment[key] for key in ("reviewer_ref", "judgment", "reason")),
            "assessment differs from the analysis review row")
    require(assessment["reviewer_kind"] in ("human", "ai"), "unknown reviewer kind")
    nonempty(assessment["blinding"])
    inferred = assessment["inferred_arm"]
    require(inferred is None or inferred in ARMS, "invalid inferred arm")
    nonempty(assessment["inference_reason"])
    if assessment["judgment"] == "supported":
        original, start, end = check(assessment["claim"], run_path)
        require(summary["claim_ref"] == f"{original}#{start}:{end}", "claim reference differs from original bytes")
    else:
        require(assessment["claim"] is None, "only a supported assessment selects a qualifying claim")
    fields(assessment["findings"], REVIEW_DIMENSIONS)
    citation_count = int(assessment["claim"] is not None)
    for finding in assessment["findings"].values():
        fields(finding, ("judgment", "reason", "citations"))
        nonempty(finding["reason"])
        confidence = finding["judgment"]
        require(confidence in ("supported", "contradicted", "insufficient"), "invalid rubric judgment")
        if assessment["judgment"] == "supported":
            require(confidence == "supported", "supported assessment requires all rubric dimensions")
        citations = finding["citations"]
        require(type(citations) is list, "finding citations must be a list")
        require(citations or confidence == "insufficient", "supported or contradicted dimension requires evidence")
        for citation in citations:
            check(citation, run_path, public_question)
        citation_count += len(citations)
    return {
        "assessment_ref": summary["assessment_ref"], "reviewer_kind": assessment["reviewer_kind"],
        "blinding": assessment["blinding"], "inferred_arm": inferred,
        "inference_reason": assessment["inference_reason"], "checked_citations": citation_count,
        "status": "checked",
    }


def audit_reviews(declaration, assignment, results, manifest, assessment_root, evidence_root, original_root,
                  *, preserve_unverified=False):
    """Verify archived judgments and byte references, leaving semantics and blinding to reviewers."""
    ledger = verify(declaration, assignment)
    require_semantic = ledger.get(SEMANTIC_RECONCILIATION, False)
    rows = _rows(ledger, results)
    fields(manifest, ("slots", "mapping"))
    slots = _blind_slots(manifest["slots"], {row["run_ref"] for row in rows})
    paths = mapping_by_path(manifest["mapping"])
    run_paths = {path for _, path in slots.values()}
    root = Path(original_root).absolute()

    def archive_ref(ref):
        path = Path(ref.partition("#")[0])
        if path.is_absolute():
            if not path.is_relative_to(root):
                return None
            path = path.relative_to(root)
        return path.as_posix()

    public_questions = {block["block_ref"]: archive_ref(block["question_ref"]) for block in ledger["blocks"]}
    private = {archive_ref(task[field]) for task in declaration["tasks"]
               for field in ("reference_ref", "exposure_record_ref")}
    private.discard(None)
    require(private.isdisjoint(public_questions.values()),
            "a public question path also references operator-only evidence")
    seen = set()

    def check(citation, run_path, public_question=None):
        fields(citation, ("path", "start", "end", "quote"))
        nonempty(citation["path"])
        start, end = citation["start"], citation["end"]
        require(type(start) is int and type(end) is int and 0 <= start < end, "invalid evidence range")
        entry = paths.get(citation["path"])
        require(entry is not None, "unmapped citation")
        origin = _relative_ref(entry["origin"])
        require(entry["origin"] not in private, "citation references operator-only evidence")
        allowed_question = entry["origin"] == public_question and run_paths.isdisjoint(origin.parents)
        require(run_path in origin.parents or allowed_question,
                "citation is outside its run and allowed frozen public question")
        try:
            return check_original(citation, paths, evidence_root, original_root)
        except ValueError as error:
            evidence_errors = {"evidence unavailable", "invalid evidence range", "quote mismatch"}
            if preserve_unverified and str(error) in evidence_errors:
                raise _ReviewEvidenceIssue(str(error)) from error
            raise

    reviewed = []
    for row in rows:
        ref = row["run_ref"]
        assessments = []
        for summary in row["reviews"]:
            path = summary["assessment_ref"]
            require(path not in seen, "assessment file reused across rows")
            seen.add(path)
            raw = _assessment_file(assessment_root, path)
            if raw is None or ref not in slots:
                assessments.append({"assessment_ref": path, "status": "missing_assessment"
                                    if raw is None else "missing_blind_slot"})
            else:
                try:
                    assessments.append(_audit_assessment(
                        summary, raw, slots[ref], public_questions.get(row["block_ref"]), check,
                    ))
                except _ReviewEvidenceIssue as error:
                    assessments.append({"assessment_ref": path, "status": "unverified_citation",
                                        "reason": str(error)})
        archives_checked = len(assessments) == 2 and all(a["status"] == "checked" for a in assessments)
        result = {
            "run_ref": ref, "disposition": row["actual"]["disposition"] if row["actual"] else "unreported",
            "summaries": len(row["reviews"]), "assessments": assessments,
            "both_archives_checked": archives_checked,
        }
        if require_semantic:
            reconciliation = row["semantic_reconciliation"]
            score, reason, missing = _score(row["actual"], row["reviews"], archives_checked,
                                            require_semantic=True, reconciliation=reconciliation)
            result.update(reviews=row["reviews"], semantic_reconciliation=reconciliation,
                          Y=score, Y_reason=reason,
                          missing_for_sensitivity=missing)
        reviewed.append(result)
    method = "original_byte_audit"
    scope = "Archive and excerpt checks only; independence, blinding and scientific judgments require review"
    if require_semantic:
        method = "original_byte_audit_and_semantic_reconciliation"
        scope = ("Archive and excerpt checks plus the supplied offline reconciliation. "
                 "Independence, blinding and scientific judgments require review.")
    return {
        "study_ref": ledger["study_ref"], "runs": reviewed, "method": method, "scope": scope,
    }


def _reviewed_rows(declaration, ledger, results, archive, synthetic):
    require(not synthetic or archive is None, "synthetic calculation cannot use review archives")
    if archive is None:
        method = "summary_only_calculation" if synthetic else "unverified_summary"
        return _rows(ledger, results, synthetic=synthetic), {"method": method, "runs": []}
    audit = audit_reviews(declaration, ledger, results, **archive, preserve_unverified=True)
    checked = {row["run_ref"] for row in audit["runs"] if row["both_archives_checked"]}
    return _rows(ledger, results, checked), audit


def handoff(declaration, assignment, results, evidence_rows):
    """Carry source and terminal references without consuming review outcomes."""
    ledger = verify(declaration, assignment)
    require(ledger["phase"] == "formal", "confirmation handoff needs a formal assignment")
    by_run = {row["run_ref"]: row for row in ledger["runs"]}
    by_block = {row["block_ref"]: row for row in ledger["blocks"]}
    dispositions = _dispositions(by_run, results["dispositions"])
    require(type(evidence_rows) is list, "handoff evidence must be a list")
    originals = {}
    for source in evidence_rows:
        fields(source, ("run_ref", *HANDOFF_REFS, "protocol_refs", "completed_stages"))
        ref = source["run_ref"]
        nonempty(ref)
        require(ref in by_run and ref not in originals, "unknown or duplicate handoff evidence")
        disposition = dispositions.get(ref)
        require(disposition is not None and disposition["disposition"] != "not_run",
                "handoff evidence requires a started run disposition")
        for field in HANDOFF_REFS:
            if source[field] is not None:
                nonempty(source[field])
        refs = source["protocol_refs"]
        require(type(refs) is list, "Protocol references must be a list")
        for value in refs:
            nonempty(value)
        require(len(set(refs)) == len(refs), "duplicate Protocol reference")
        completed = source["completed_stages"]
        limit = by_run[ref]["budget"]["formal_evaluated_rounds"]
        require(completed is None or (type(completed) is int and 0 <= completed <= limit),
                "completed formal stages exceed the frozen allocation or are invalid")
        if source["promotion_step_ref"] is not None:
            require(disposition["terminal_ref"] is not None and disposition["disposition"] != "no_candidate",
                    "promotion reference conflicts with the run disposition")
        originals[ref] = source

    output = []
    for planned in ledger["runs"]:
        ref = planned["run_ref"]
        disposition = dispositions.get(ref, {})
        original = originals.get(ref, {})
        status = disposition.get("disposition", "unreported")
        supplied_refs = any(original.get(field) is not None for field in HANDOFF_REFS)
        reference_state = "references_missing"
        if status == "not_run":
            reference_state = "not_applicable"
        elif supplied_refs or original.get("protocol_refs") or original.get("completed_stages") is not None:
            reference_state = "references_partial"
            if (disposition.get("terminal_ref") and
                    all(original.get(field) is not None for field in HANDOFF_CONTEXT)):
                reference_state = "context_references_recorded"
        output.append({
            **{field: original.get(field) for field in HANDOFF_REFS},
            "campaign_ref": ref,
            "problem": planned["stratum"].split("/")[0],
            "arm": planned["arm"],
            "block_ref": planned["block_ref"],
            "terminal_class": "completed" if status == "no_candidate" else status,
            "p6_disposition": status,
            "p6_evidence_status": disposition.get("evidence_status"),
            "terminal_ref": disposition.get("terminal_ref"),
            "terminal_reason": disposition.get("terminal_reason", "missing disposition"),
            "handoff_evidence_status": reference_state,
            "formal_stage_limit": planned["budget"]["formal_evaluated_rounds"],
            "completed_stages": original.get("completed_stages"),
            "frozen_initial_tree_ref": planned["initial_tree_ref"],
            "frozen_configuration_ref": planned["configuration_ref"],
            "planned_exposure_record_ref": by_block[planned["block_ref"]]["exposure_record_ref"],
            "protocol_refs": original.get("protocol_refs", []),
        })
    return {"study_ref": ledger["study_ref"], "research_rows": output}


def _blocks(rows):
    blocks = {stratum: {} for stratum in STRATA}
    for row in rows:
        blocks[row["stratum"]].setdefault(row["block_ref"], {})[row["arm"]] = row
    return blocks


def _reported_issues(rows, study_issues):
    issues = list(study_issues)
    for row in rows:
        actual = row["actual"]
        if actual is None:
            issues.append(f"{row['run_ref']}: no disposition")
        elif actual["disposition"] in ("not_run", "boundary_failure"):
            issues.append(f"{row['run_ref']}: {actual['terminal_reason']}")
        if actual:
            for usage, budget in BUDGET_USAGE.items():
                count = actual["costs"].get(usage)
                limit = row["budget"][budget]
                if count is not None and count > limit:
                    resource = "calls" if usage == "physical_calls" else usage
                    issues.append(f"{row['run_ref']}: {count} {resource} exceed frozen cap {limit}")
    return issues


def _halfwidth(stratum_mean_variances, df):
    quantile = t.ppf(1 - FAMILY_ALPHA / (2 * len(CONTRASTS)), df)
    return float(quantile * math.sqrt(sum(stratum_mean_variances)) / len(STRATA))


def _funding(cap, ceiling):
    funding_fields = ("physical_calls", "outer_wall_seconds", "public_storage_bytes")
    if cap is None:
        return {"status": "unassessed", "exceeded": []}
    fields(cap, funding_fields)
    for value in cap.values():
        require(type(value) is int and value >= 0, "funding ceilings must be nonnegative integers")
    exceeded = [key for key in funding_fields if ceiling[key] > cap[key]]
    return {"status": "exceeds_cap" if exceeded else "within_cap", "exceeded": exceeded}


def _planning_value(row):
    """Keep unavailable or unreviewed pilot results separate from observed zeros."""
    actual = row["actual"]
    if (actual is None or actual["terminal_ref"] is None or
            actual["evidence_status"] != "usable" or row["missing_for_sensitivity"] or len(row["reviews"]) != 2):
        return None
    return row["Y"]


def pilot(declaration, assignment, results, funding_cap=None, *, archive=None, synthetic=False):
    ledger = verify(declaration, assignment)
    require(ledger["phase"] == "pilot", "pilot needs a pilot assignment")
    rows, review_audit = _reviewed_rows(declaration, ledger, results, archive, synthetic)
    blocks = _blocks(rows)
    contrasts = {}
    issues = _reported_issues(rows, results["study_issues"])
    for left, right in CONTRASTS:
        counts = {}
        for stratum, stratum_blocks in blocks.items():
            pairs = [(_planning_value(block[left]), _planning_value(block[right]))
                     for block in stratum_blocks.values()]
            unknown = sum(a is None or b is None for a, b in pairs)
            discordant = sum(a != b for a, b in pairs if a is not None and b is not None)
            planned = unknown + discordant
            counts[stratum] = {
                "known_discordant": discordant, "unknown": unknown, "planning_discordance": planned,
                "planning_variance": (planned + 2) / (len(pairs) + 2),
            }
        contrasts[f"{left}-{right}"] = counts

    repeats = 6
    while True:
        halfwidths = {
            name: _halfwidth([max(cell["planning_variance"], 1 / repeats) / repeats
                              for cell in counts.values()], repeats - 1)
            for name, counts in contrasts.items()
        }
        if all(width <= TARGET_HALFWIDTH for width in halfwidths.values()):
            break
        repeats += 1
    unknown = any(cell["unknown"] for counts in contrasts.values() for cell in counts.values())
    ceiling = _ceiling(repeats)
    planning_scope = "upper_bound_only" if unknown or issues else "observed_pilot"
    if synthetic:
        planning_scope = "synthetic_fixture"
    return {
        "study_ref": ledger["study_ref"], "pilot_ceiling": ledger["ceiling"],
        "contrasts": contrasts, "repetitions_per_stratum": repeats,
        "planned_halfwidths": halfwidths, "formal_ceiling": ceiling,
        "funding": _funding(funding_cap, ceiling), "study_issues": issues,
        "planning_scope": planning_scope,
        "costs": _costs(rows), "runs": rows,
        "review_basis": review_audit["method"],
        "review_audit": review_audit,
    }


def _sign_test(values, seed):
    """Signs on zero differences can be marginalized in the exact and sampled tests."""
    nonzero = sum(value != 0 for value in values)
    threshold = abs(sum(values))
    if len(values) <= 16:
        numerator = sum(math.comb(nonzero, n) for n in range(nonzero + 1)
                        if abs(2 * n - nonzero) >= threshold)
        return {"method": "exact", "p": numerator / 2**nonzero, "assignments": 2**len(values)}
    rng = random.Random(seed)
    extreme = sum(abs(2 * rng.getrandbits(nonzero).bit_count() - nonzero) >= threshold
                  for _ in range(RANDOMIZATION_DRAWS))
    return {"method": "sampled", "p": (extreme + 1) / (RANDOMIZATION_DRAWS + 1),
            "draws": RANDOMIZATION_DRAWS}


def _interval(effect, halfwidth):
    return [max(-1.0, effect - halfwidth), min(1.0, effect + halfwidth)]


def _classification(effect, interval, halfwidth, bounds):
    if (effect >= PRACTICAL_DIFFERENCE and interval[0] > 0
            and halfwidth <= TARGET_HALFWIDTH and bounds[0] >= 0):
        return "supports_practical_gain"
    if interval[1] < PRACTICAL_DIFFERENCE and bounds[1] < PRACTICAL_DIFFERENCE:
        return "does_not_support_target_gain"
    return "insufficient"


def _contrast(blocks, left, right, seed):
    m = len(next(iter(blocks.values())))
    by_stratum, group_variances = {}, []
    differences, cluster_sizes = [], []
    for stratum, stratum_blocks in blocks.items():
        pairs = [(block[left], block[right]) for block in stratum_blocks.values()]
        values = [a["Y"] - b["Y"] for a, b in pairs]
        differences.extend(values)
        estimate = mean(values)
        cluster_residuals = defaultdict(float)
        for (a, _), value in zip(pairs, values, strict=True):
            cluster_residuals[a["task_ref"]] += value - estimate
        group_count = len(cluster_residuals)
        cluster_sizes.append(group_count)
        if group_count > 1:
            var = (group_count / (group_count - 1)
                   * sum(value**2 for value in cluster_residuals.values()) / m**2)
            group_variances.append(max(var, 1 / m**2))
        lower = mean(a["Y"] - (1 if b["missing_for_sensitivity"] else b["Y"]) for a, b in pairs)
        upper = mean((1 if a["missing_for_sensitivity"] else a["Y"]) - b["Y"] for a, b in pairs)
        by_stratum[stratum] = {
            "block_count": m, "unique_task_count": group_count, "effect": estimate,
            "sampling_variance": max(variance(values), 1 / m) / m,
            "sensitivity_bounds": [lower, upper],
        }
    effect = mean(row["effect"] for row in by_stratum.values())
    bounds = [mean(row["sensitivity_bounds"][i] for row in by_stratum.values()) for i in (0, 1)]
    halfwidth = _halfwidth([row["sampling_variance"] for row in by_stratum.values()], m - 1)
    interval = _interval(effect, halfwidth)
    main = _classification(effect, interval, halfwidth, bounds)
    cluster = None
    category = "insufficient"
    if min(cluster_sizes) > 1:
        cluster_halfwidth = _halfwidth(group_variances, min(cluster_sizes) - 1)
        cluster_interval = _interval(effect, cluster_halfwidth)
        cluster_category = _classification(effect, cluster_interval, cluster_halfwidth, bounds)
        cluster = {"interval": cluster_interval, "halfwidth": cluster_halfwidth,
                   "classification": cluster_category}
        if cluster_category == main:
            category = main
    return {
        "effect": effect, "interval": interval, "halfwidth": halfwidth, "sensitivity_bounds": bounds,
        "main_classification": main, "classification": category, "by_stratum": by_stratum,
        "task_cluster": cluster, "task_cluster_unavailable": None if cluster else "one task in at least one stratum",
        "randomization": _sign_test(differences, seed),
    }


def _costs(rows):
    result = {}
    for name in AUDIT_COSTS:
        observed, unknown = [], 0
        for row in rows:
            actual = row["actual"]
            value = None if actual is None else actual["costs"].get(name)
            if actual and actual["disposition"] == "not_run":
                value = 0
            if value is None:
                unknown += 1
            else:
                observed.append(value)
        result[name] = {"known_total": sum(observed) if observed else None,
                        "known_rows": len(observed), "unknown_rows": unknown}
    return result


def analyze(declaration, assignment, results, *, archive=None, synthetic=False):
    ledger = verify(declaration, assignment)
    require(ledger["phase"] == "formal", "analyze needs a formal assignment")
    rows, review_audit = _reviewed_rows(declaration, ledger, results, archive, synthetic)
    blocks = _blocks(rows)
    issues = _reported_issues(rows, results["study_issues"])
    contrasts = {
        f"{left}-{right}": _contrast(blocks, left, right, ledger["analysis_seed"] + i)
        for i, (left, right) in enumerate(CONTRASTS)
    }
    if issues:
        for contrast in contrasts.values():
            contrast["classification"] = "incomplete"
    by_stratum = {}
    for stratum, stratum_blocks in blocks.items():
        by_stratum[stratum] = {}
        for arm in ARMS:
            group = [block[arm] for block in stratum_blocks.values()]
            by_stratum[stratum][arm] = {
                "assigned": len(group), "reviewed_conclusion_rate": mean(row["Y"] for row in group),
                "dispositions": dict(Counter(row["actual"]["disposition"] if row["actual"] else "unreported"
                                             for row in group)),
            }
    return {
        "study_ref": ledger["study_ref"], "family_alpha": FAMILY_ALPHA,
        "contrast_alpha": FAMILY_ALPHA / len(CONTRASTS),
        "contrasts": contrasts, "by_stratum": by_stratum,
        "by_arm": {arm: mean(cell[arm]["reviewed_conclusion_rate"] for cell in by_stratum.values())
                   for arm in ARMS},
        "runs": rows, "costs": _costs(rows),
        "costs_by_arm": {arm: _costs([row for row in rows if row["arm"] == arm]) for arm in ARMS},
        "study_issues": issues,
        "review_basis": review_audit["method"],
        "review_audit": review_audit,
    }


def _analysis_archive(args):
    roots = {
        "assessment_root": args.assessment_root,
        "evidence_root": args.evidence_root,
        "original_root": args.original_root,
    }
    if not args.review_manifest and not any(roots.values()):
        return None
    require(not args.synthetic, "synthetic calculation cannot use review archive options")
    require(args.review_manifest and all(roots.values()),
            "review manifest and all three archive roots are required together")
    return {"manifest": load(args.review_manifest), **roots}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("assign", "verify", "pilot", "analyze"):
        command = commands.add_parser(name)
        command.add_argument("declaration")
        if name != "assign":
            command.add_argument("assignment")
        if name in {"pilot", "analyze"}:
            command.add_argument("results")
            command.add_argument("--synthetic", action="store_true",
                                 help="calculate from summary judgments for arithmetic fixtures")
            command.add_argument("--review-manifest")
            for root in ("assessment-root", "evidence-root", "original-root"):
                command.add_argument(f"--{root}")
        if name != "verify":
            command.add_argument("output")
        if name == "pilot":
            command.add_argument("--funding-cap")
    disjoint = commands.add_parser("check-tasks")
    disjoint.add_argument("pilot_declaration")
    disjoint.add_argument("formal_declaration")
    transfer = commands.add_parser("handoff")
    for field in ("declaration", "assignment", "results", "evidence", "output"):
        transfer.add_argument(field)
    review = commands.add_parser("audit-reviews")
    for field in ("declaration", "assignment", "results", "manifest", "output"):
        review.add_argument(field)
    for root in ("assessment-root", "evidence-root", "original-root"):
        review.add_argument(f"--{root}", required=True)
    args = parser.parse_args()
    try:
        if args.command == "check-tasks":
            check_disjoint_tasks(load(args.pilot_declaration), load(args.formal_declaration))
            return
        declaration = load(args.declaration)
        if args.command == "assign":
            result = assign(declaration)
        elif args.command == "verify":
            verify(declaration, load(args.assignment))
            return
        elif args.command == "handoff":
            result = handoff(declaration, load(args.assignment), load(args.results), load(args.evidence))
        elif args.command == "audit-reviews":
            result = audit_reviews(declaration, load(args.assignment), load(args.results),
                                   load(args.manifest), args.assessment_root, args.evidence_root,
                                   args.original_root)
        else:
            assignment, results = load(args.assignment), load(args.results)
            archive = _analysis_archive(args)
            if args.command == "pilot":
                cap = load(args.funding_cap) if args.funding_cap else None
                result = pilot(declaration, assignment, results, cap, archive=archive, synthetic=args.synthetic)
            else:
                result = analyze(declaration, assignment, results, archive=archive, synthetic=args.synthetic)
        write_new(args.output, result)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
