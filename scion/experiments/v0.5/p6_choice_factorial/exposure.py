"""Offline comparison against named P6 inputs only. Return counts, never orders."""

import json
from collections import Counter
from pathlib import Path

import yaml
from p6_inquiry_live.new_orders import BLOCKS, GENERATOR, known_orders
from p6_transfer_pilot import exposure_check as history
from tools.p6_loop_evidence import require
from tools.p7_synthetic_cases import case_key

# P6 public materials, subject inputs and analysis bundles. The latter are
# collections of references, not native cases, and are never interpreted as orders.
RECENT = {
    "transfer-pilot-sol62-20261226": (36, 60, 49),
    "inquiry-sol62-20261227": (16, 53, 144),
    "falsification-sol62-20261227": (16, 31, 32),
    "decision-pilot-sol62-20261228": (18, 11, 0),
}


def _key(value):
    # Use the same conservative exclusions for both public and formal inputs.
    # Exclude CVRP aliases even if only the fleet changed, and Warehouse aliases
    # even if only the global amount limits changed.
    problem, body = case_key(value)
    if problem == "cvrp":
        return problem, body[0], body[2]
    return problem, body[1:]


def _staged(root):
    fixtures = root / "fixtures"
    require(set(fixtures.iterdir()) == {fixtures / k for k in BLOCKS}, "fixture set")
    cases, support = [], []
    for key, problem in BLOCKS.items():
        fixture = fixtures / key / "prior"
        require(set(fixture.parent.iterdir()) == {fixture}, "unexpected fixture")
        data = fixture / "tree/data"
        research = data / "research"
        require(set(research.iterdir()) == {research / "01.json"}, "research inputs")
        case = history._read(research / "01.json")
        require(_key(case)[0] == problem, "wrong problem")
        cases.append(case)
        spec = yaml.safe_load(history._bytes(fixture / "problem-v1.yaml"))
        paths = {
            spec["canary_case_path"],
            *spec["development_regression_test_support_paths"],
        }
        names = history.SUPPORT[problem]
        require(paths <= {f"data/{name}.json" for name in names}, "unknown support")
        support.extend(history._read(data / (n + ".json")) for n in names)
    return cases, support


def _recent(studies):
    for name, (materials, subjects, analyses) in RECENT.items():
        folder = studies / ("v05-p6-" + name)
        history._read(folder / "operator/execution/batch-terminal.json")
        files = sorted(folder.glob("runs/slot-*/public_research/materials/*.input"))
        require(len(files) == materials, "changed public material count")
        for path in files:
            yield name + "/materials", history._read(path)
        modes = Counter()
        for path in sorted(
            folder.glob("runs/slot-*/public_research/observation-*/input/instance.json")
        ):
            mode = history._read(path.parents[1] / "public_request.json")["mode"]
            modes[mode] += 1
            if mode == "subject_run":
                yield name + "/subjects", history._read(path)
        require(
            modes == Counter(subject_run=subjects, analysis=analyses),
            "public observation count",
        )


def _previous(studies):
    rows = known_orders(studies)
    require(len(rows) == 49, "previous pilot and controls")
    for row in rows:
        yield "previous_pilot_and_controls", row["instance"]
    for name, phase in (
        ("inquiry-sol62-20261227", "pilot"),
        ("inquiry-check-20261227/carrier02", "rehearsal"),
    ):
        batch = history._read(studies / ("v05-p6-" + name) / "private/batch.json")
        require(
            batch["generator"] == GENERATOR
            and batch["sequence"] == phase
            and [(r["block"], r["role"]) for r in batch["rows"]]
            == [(k, role) for k in BLOCKS for role in ("prior", "current")],
            "wrong inquiry records",
        )
        for row in batch["rows"]:
            yield "previous_inquiry", row["instance"]
    for folder, modules in (
        ("calibration-20261227/contrast-04", {"cv", "wh"}),
        ("calibration-20261227/second-01", {"cv"}),
        ("falsification-check-20261227/cvrp/contrast-01/author", {"cv"}),
        ("falsification-check-20261227/cvrp/contrast-01/successor", {"cv"}),
        ("falsification-check-20261227/cvrp/lantai-01", {"cv"}),
        ("falsification-check-20261227/warehouse/QY-01", {"wh"}),
        ("falsification-check-20261227/warehouse/CQ-01", {"wh"}),
    ):
        groups = history._read(studies / ("v05-p6-" + folder) / "plan.json")["problems"]
        require(set(groups) == modules, "wrong calibration")
        for key, group in groups.items():
            require(set(group["inputs"]) == set("AFS"), "missing control")
            for case in group["inputs"].values():
                require(_key(case)[0] == BLOCKS[key], "wrong calibration problem")
                yield "previous_calibration", case
    questions = studies / "v05-p6-decision-pilot-sol62-20261228/questions"
    for problem in BLOCKS.values():
        for n in ("01", "02"):
            text = history._read(questions / f"{problem}-{n}.json")["current_question"]
            case = json.loads(
                text[text.index("{") :], object_pairs_hook=history._unique
            )["instance"]
            require(_key(case)[0] == problem, "wrong diagnostic")
            yield "decision_pilot_questions", case
    yield from _recent(studies)
    for name, path in history._public(studies):
        yield name, history._read(path)
    for case in history._balanced(studies):
        yield "transfer_checks", case


def audit(root):
    root = Path(root)
    cases, support = _staged(root)
    keys = {_key(case) for case in cases}
    require(len(keys) == 2, "equivalent assignment")
    counts = Counter()

    def check(name, value):
        require(_key(value) not in keys, "known order collision " + name)
        counts[name] += 1

    for value in support:
        check("fixture", value)
    for problem, case in history._formal(root, cases):
        if problem == "cvrp":
            # _formal compares the staged .vrp distances and demands directly.
            require(case is None, "formal CVRP format")
            counts["formal_cvrp"] += 1
        else:
            require(problem == "warehouse", "unexpected split")
            check("formal_warehouse", case)
    require(counts["formal_cvrp"] == 25 and counts["formal_warehouse"] == 47, "split")
    for name, case in _previous(history.STUDIES):
        check(name, case)
    return {
        "known": dict(counts),
        "distinct": len(keys),
        "matches": 0,
        "historical_gaps": 268,
        "analysis_bundles_excluded": sum(row[2] for row in RECENT.values()),
        "independent_panels": 0,
        "exposed_to_evaluators": True,
        "global_history": "unverified",
        "limitations": "Named P6 records only. Counts include repeats. No coverage of unknown historical endpoints, dynamic synthesis, arbitrary relabelling or independent data.",
    }
