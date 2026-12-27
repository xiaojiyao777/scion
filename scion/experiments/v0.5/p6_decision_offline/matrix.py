"""Prepare a non-dispatchable P6 rehearsal using only exposed development questions."""

import json
from pathlib import Path

from scion.observation.config import PublicResearchConfig, normalize_public_research
from tools import p6_mechanism_study as study

P5 = Path(__file__).resolve().parents[1] / "p5d"
SCION = P5.parents[2]
PILOT = SCION / "design/v0.5/v0.5-p6-public-pilot-preparation.md"
FAMILIES = {
    "cvrp": ("toy-route-audit-p5d", "full-solver-budget-sensitivity"),
    "warehouse": ("toy-order-assignment-p5d", "full-solver-split-cost-conditions"),
}


def _tasks():
    for problem, (diagnostic, opened) in FAMILIES.items():
        package = "cvrp" if problem == "cvrp" else "warehouse_delivery"
        for key in (problem + "-01", problem + "-02", "open-" + problem):
            question = P5 / "public" / f"{key}.json"
            payload = json.loads(question.read_bytes())
            if not payload["current_question"] or payload["observations"] != []:
                raise ValueError("unexpected pilot input")
            is_open = key.startswith("open-")
            level = "open" if is_open else "diagnostic"
            yield {
                "task_ref": key,
                "family_ref": problem + "/" + (opened if is_open else diagnostic),
                "stratum": f"{problem}/{level}",
                "question_ref": str(question),
                "initial_tree_ref": str(SCION / "scion/problems" / package),
                "configuration_ref": str(Path(__file__).resolve()) + "#" + level,
                "exposure_record_ref": str(PILOT) + "#" + key,
                "reference_ref": str(PILOT)
                if is_open
                else str(P5 / "evaluator/diagnostic-reference.json") + "#/" + key,
            }


def config_for(row):
    if row["arm"] == "A":
        return PublicResearchConfig()
    level = row["stratum"].split("/")[1]
    values = json.loads((P5 / "config" / f"{level}-public-research.json").read_bytes())
    values.update(
        research_materials_enabled=row["arm"] == "C",
        matched_observations=True,
        checker_readback=True,
        note_readback=True,
        handoff_readback=True,
    )
    return normalize_public_research(values)


def prepare():
    plan = {
        "study_ref": "decision-offline-only",
        "phase": "pilot",
        "repetitions": 2,
        "task_seed": 2026112201,
        "assignment_seed": 2026112202,
        "analysis_seed": 2026112203,
        "tasks": list(_tasks()),
        "require_semantic_reconciliation": True,
    }
    ledger = study.verify(plan, study.assign(plan))
    settings = {}
    for row in ledger["runs"]:
        config = config_for(row)
        if (row["public_observation_enabled"], row["research_materials_enabled"]) != (
            config.public_observation_enabled,
            config.research_materials_enabled,
        ):
            raise ValueError("incorrect public permissions")
        if config.budget:
            b = config.budget
            for k, v in {
                "public_subject_runs": b.max_subject_runs,
                "public_analysis_runs": b.max_analysis_runs,
                "public_checker_runs": b.max_checker_runs,
                "public_cpu_seconds": b.total_cpu_seconds,
                "public_wall_seconds": b.total_wall_seconds,
                "public_storage_bytes": b.max_storage_bytes,
            }.items():
                if row["budget"][k] != v:
                    raise ValueError("public ceiling mismatch")
        values = config.recorded_options()
        if values["budget"] is None:
            del values["budget"]
        settings[row["run_ref"]] = values
    return plan, ledger, settings


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                zip(
                    ("rehearsal", "assignment", "public_options"),
                    prepare(),
                    strict=True,
                )
            ),
            indent=2,
        )
    )
