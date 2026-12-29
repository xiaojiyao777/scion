"""One-shot public exercises in a new directory. No study provider or real evaluation data."""

import argparse
import json
import os
import traceback
from importlib import import_module
from pathlib import Path

import pytest
import yaml
from p6_decision_offline.test_formal_rehearsal import (
    CliRunner,
    _scripted_transport,
    app,
    cv,
    formal_fixtures,
    wh,
)
from scion.core.code_research_limits import CodeResearchLimits
from scion.observation.config import PublicResearchConfig
from scion.observation.sandbox import RunLimits
from scion.observation.service import ObservationBudget
from tools.p6_loop_evidence import binary, read, require, same

from .script import QUESTION, authors

PROBLEMS = {"cvrp": cv, "warehouse": wh}
DESIGN = (("S", "base"), ("X", "base"), ("X", "draft"), ("S", "draft"))


def table():
    return [
        {"slot": f"{problem}-{n}", "problem": problem, "followup": k, "first": first}
        for problem in PROBLEMS
        for n, (k, first) in enumerate(DESIGN, 1)
    ]


def cases_for(problem):
    require(problem in PROBLEMS, "unknown problem")
    return import_module(f"p6_boundary.{problem}.cases")


def store(path, data):
    with path.open("x", encoding="utf8") as out:
        json.dump(data, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")


def configuration():
    budget = ObservationBudget(
        per_action=RunLimits(15, 10, 512 * 2**20, 2**20, 16 * 2**20),
        checker=RunLimits(3, 2, 256 * 2**20, 65536, 2**20),
        preparation_wall_seconds=2,
        max_subject_runs=24,
        max_analysis_runs=24,
        max_checker_runs=24,
        total_wall_seconds=300,
        total_cpu_seconds=180,
        max_storage_bytes=256 * 2**20,
        max_source_bytes=64 * 2**20,
        max_files_per_action=4000,
        max_input_bytes=2**18,
        max_json_depth=30,
        max_collection_items=20000,
        max_actions_per_session=128,
        max_read_bytes=65536,
        max_search_matches=100,
        max_search_scan_bytes=2**20,
    )
    return PublicResearchConfig(
        True,
        True,
        budget,
        matched_observations=True,
        checker_readback=True,
        paired_observations=True,
        early_code_abandon=True,
    ).recorded_options()


def arguments(folder):
    args = [
        "run",
        "--isolate-formal",
        "--problem",
        folder / "spec.yaml",
        "--campaign-dir",
        folder / "campaign",
        "--run-intent",
        "investigation",
        "--formal-stage-limit",
        "1",
        "--time-limit-sec",
        "1",
        "--protocol",
        folder / "protocol.yaml",
        "--split",
        folder / "split_manifest.yaml",
        "--seeds",
        folder / "seed_ledger.yaml",
        "--research-input",
        folder / "input.json",
        "--code-research-limits",
        folder / "limits.json",
        "--public-research",
        folder / "public.json",
        "--provider-call-cap",
        "48",
        "--provider-transient-retries",
        "0",
        "--outer-hardwall-sec",
        "1800",
    ]
    return list(map(str, args))


def limits():
    return CodeResearchLimits(max_turns=24, max_decision_note_chars=1000).to_primitive()


def sources(root, *, save=False):
    directory = Path(__file__).parent
    snapshot = root / "offline_source"
    paths = ["script.py", "run.py", "audit.py", "continuity.py"]
    for name in PROBLEMS:
        paths.extend(f"{name}/{file}" for file in ("cases.py", "draft.py", "design.md"))
    for name in paths:
        original = binary(directory, name)
        if save:
            file = snapshot / name
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as out:
                out.write(original)
        else:
            require(binary(snapshot, name) == original, f"offline code changed: {name}")


def run_one(folder, row):
    cases = cases_for(row["problem"])
    cases.validate()
    problem = PROBLEMS[row["problem"]]
    folder.mkdir()
    spec = folder / "spec.yaml"
    spec.write_text(
        yaml.safe_dump(problem._problem_v1().model_dump(mode="json", exclude_none=True))
    )
    formal_fixtures(folder, problem)
    store(folder / "input.json", {"current_question": QUESTION, "observations": []})
    store(folder / "public.json", configuration())
    store(
        folder / "limits.json",
        limits(),
    )
    args = arguments(folder)
    store(folder / "arguments.json", args)
    with pytest.MonkeyPatch.context() as mp:
        if problem is cv:
            mp.setenv("SCION_PROBLEM_DATA_ROOT", str(cv.CVRP_DIR))
        h, c = authors(cases, cases.instances()[row["followup"]], row["first"])
        scripted = _scripted_transport(mp)
        scripted("call_hypothesis_research_turn", h)
        scripted("call_code_research_turn", c)
        result = CliRunner().invoke(app, args)
    (folder / "cli.log").write_text(result.output)
    if result.exit_code:
        if result.exception:
            raise result.exception
        raise RuntimeError("unexpected exit")
    terminal = read(folder / "campaign", "campaign_summary.json")["run_result"]
    require(
        terminal["stop_reason"] == "formal_stage_limit_reached"
        and terminal["evaluated_rounds"] == 1,
        "not one micro-screen",
    )


def execute(root):
    from .audit import inspect, reconcile

    root.mkdir(mode=0o700)
    sources(root, save=True)
    manifest = table()
    store(root / "plan.json", manifest)
    rows = [dict(r, status="not_run") for r in manifest]
    verified = []
    try:
        for row in rows:
            folder = root / row["slot"]
            row["status"] = "failed"
            run_one(folder, row)
            verified.append(inspect(folder, row))
            row["status"] = "completed"
        sources(root)
        store(root / "result.json", reconcile(verified))
    except BaseException:
        (root / "failure.log").write_text(traceback.format_exc())
        raise
    finally:
        store(root / "terminal.json", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    require(
        __debug__ and args.root.is_absolute() and args.root.resolve() == args.root,
        "absolute offline directory required",
    )
    if args.mode == "run":
        execute(args.root)
    from .audit import inspect, reconcile

    sources(args.root)
    require(
        same(read(args.root, "plan.json"), table())
        and same(
            read(args.root, "terminal.json"),
            [dict(r, status="completed") for r in table()],
        ),
        "incomplete matrix",
    )
    result = reconcile([inspect(args.root / r["slot"], r) for r in table()])
    require(same(result, read(args.root, "result.json")), "replay changed")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
