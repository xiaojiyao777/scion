"""Validate the four actual source pairs with the frozen driver in --check mode."""

import json
import os
import subprocess
import sys
from pathlib import Path

import yaml
from audit import RESERVED, audit
from postrun import (
    OUT,
    PANEL,
    ROOT,
    STUDIES,
    driver,
    p7,
    read,
    require,
    write,
)


def stages(check):
    main, retained = [driver.SplitManifest.from_yaml(Path(check[k])) for k in ("split", "retained_split")]
    seeds, extra = [driver.SeedLedgerConfig.from_yaml(Path(check[k])) for k in ("seeds", "retained_seeds")]
    for stage, name in p7.STAGES.items():
        source, ledger = (retained, extra) if stage == "retained" else (main, seeds)
        cases = list(getattr(source, name))
        yield {
            "stage": stage,
            "cases": cases,
            "seeds": list(getattr(ledger, name)),
            "time_limit_sec": {c: 5 for c in cases},
        }


def check_args(seq, problem, scoped, program, row, template):
    """Derive arguments from the frozen template and the actual same-slot nomination."""
    original = template["argv"]
    require(original[-1] == "--check" and template["status"] == "PREPARED", "invalid check template")
    spec = program["argv"][program["argv"].index("--problem") + 1]
    before, after = [yaml.safe_load(Path(x).read_bytes()) for x in (template["problem_spec"], spec)]
    require(
        after["root_dir"] == program["initial_tree_ref"]
        and before["root_dir"] == template["baseline_source"]
        and after == {**before, "root_dir": after["root_dir"]},
        "problem spec changed",
    )
    for tree in (row["initial_tree_ref"], row["terminal_champion_tree_ref"]):
        path = Path(tree)
        require(
            path.resolve() == path
            and path.is_relative_to(ROOT / "private/source-retention")
            and not any(p.stat().st_mode & 0o222 for p in (path, *path.rglob("*"))),
            "non-frozen tree",
        )
    label = f"renewal-{seq:03}-{problem}"
    output = OUT / "unlaunched" / label
    args = [
        sys.executable,
        "-B",
        driver.__file__,
        "--label",
        label,
        "--problem-spec",
        spec,
        "--baseline-source",
        row["initial_tree_ref"],
        "--candidate-source",
        row["terminal_champion_tree_ref"],
        "--selected-surface",
        scoped["surface"],
    ]
    for key in ("protocol", "split", "seeds", "retained_split", "retained_seeds"):
        require(Path(template[key]).parent == PANEL / problem, "panel file drift")
        args.extend(["--" + key.replace("_", "-"), template[key]])
    for flag in ("--time-limit-sec", "--timeout-guard-sec", "--outer-hardwall-sec", "--memory-mb"):
        args.extend([flag, original[original.index(flag) + 1]])
    for change in scoped["changed_source_files"]:
        args.extend(["--changed-file", change])
    if scoped["stock_registry_export_required"]:
        args.append("--allow-stock-registry-export")
    return [*args, "--output-dir", str(output), "--check"]


def prepare(rows):
    baseline = audit()
    require(
        baseline == read(STUDIES / "v05-p7-renewal-reservations-20261215/audit.json"),
        "historical or reserved evidence changed",
    )
    write("rechecked-historical-gap.json", baseline["old_gap"])
    rules = read(PANEL / "private-plan.json")["confirmation_reservation"]
    require(
        [x["sequence"] for x in baseline["trials"]] == list(RESERVED)
        and rules["max_confirmations"] == 6
        and rules["retry"] == rules["provider_calls"] == 0,
        "reservation rules changed",
    )
    plans = []
    for trial in baseline["trials"]:
        n, problem, scope = trial["sequence"], trial["problem"], trial["source_check"]
        if not scope:
            continue
        program = rows[n - 1][2]
        row = trial["row"]
        template = read(PANEL / f"{problem}-fixed-funnel-preflight.json")
        args = check_args(n, problem, scope, program, row, template)
        output = Path(args[-2])
        require(args[-1] == "--check" and not output.exists(), "preflight only")
        env = {k: os.environ[k] for k in ("PYTHONPATH", "PATH", "HOME")}
        response = subprocess.run(
            args, cwd=ROOT / "source", capture_output=True, env=env, timeout=120, check=False
        )
        if response.returncode:
            raise ValueError(f"driver preparation failed for {n}: {response.stderr.decode()[:320]}")
        actual = json.loads(response.stdout)
        resources = actual["resources"]
        require(
            actual["status"] == "PREPARED"
            and actual["provider_calls"] == 0
            and not output.exists()
            and resources == template["resources"]
            and resources["max_time_limit_sec"] == 5
            and resources["outer_hardwall_sec"] == rules["outer_hardwall_sec"][problem]
            and actual["changed_files"] == scope["changed_source_files"]
            and actual.get("allow_stock_registry_export", False) == (n == 4),
            "check differs",
        )
        origin = {
            "comparator_kind": rules[problem + "_comparator"],
            "source_tree_ref": program["initial_tree_ref"],
            "campaign_ref": program["run_ref"],
            "native_source": str(Path(program["campaign_dir"]) / "champions/champion_v1"),
        }
        write(f"checks/{n:03}-origin.json", origin)
        write(f"checks/{n:03}-prepared.json", {"argv": args, "actual": actual})
        plan = dict(
            actual,
            sequence=n,
            comparison_ref=actual["label"],
            campaign_ref=program["run_ref"],
            comparator_kind=origin["comparator_kind"],
            comparator_source=row["initial_tree_ref"],
            comparator_origin_ref=str(OUT / f"checks/{n:03}-origin.json"),
            independence_evidence_ref=str(PANEL / "exposure-audit.json"),
            output_root=str(output),
            outer_hardwall_sec=resources["outer_hardwall_sec"],
            timeout_guard_sec=resources["timeout_guard_sec"],
            check_argv=args,
            stages=list(stages(actual)),
            problem=problem,
            launches=0,
        )
        require(p7.comparator_origin(plan, (STUDIES,))["status"] == "matches", "comparator changed")
        _, budget = p7.planned_budget(plan)
        require(
            budget
            == {
                "solver_subprocesses": resources["max_solver_subprocesses"],
                "nominal_subject_seconds": resources["nominal_subject_seconds"],
                "guarded_subject_seconds": resources["guarded_subject_seconds"],
            },
            "budget drift",
        )
        plans.append(plan)
    require([p["sequence"] for p in plans] == [4, 10, 11, 12], "changed reserved nomination")
    write(
        "checked-comparisons.json",
        {"comparison_plans": plans, "rules": rules, "serial": True, "launched": 0},
    )
    print("PREPARED", [p["sequence"] for p in plans], "solver launches", 0)
