"""Render and check the 24-row P6 pilot without dispatching a provider or solver."""

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

REV = "898784a834f0abf672ee65094d7de94203da8c1d"
PYTHON = "/home/clawd/miniconda3/envs/claw/bin/python"
REPO = Path(__file__).resolve().parents[4]
BASE = Path("/home/clawd/research/scion-experiments")
FORMAL = BASE / "v05-p6-formal-renewal-sol62-20261214"
PILOT = BASE / "v05-p6-public-pilot-20261122-r2"
E2 = BASE / "v05-p5-e2-role-completion-20261203"
TREES = {"cvrp": "scion/scion/problems/cvrp", "warehouse": "surrogate"}
RUNTIME = ("scion/scion", "surrogate", "scion/tools/p6_shared_proxy.py")
P5D = "scion/experiments/v0.5/p5d"


def require(test, message):
    if not test:
        raise ValueError(message)


def encode(value):
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()


def environment(root, data):
    return {
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": f"{root}/source/scion:{root}/source",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "SCION_MODEL": "gpt-6.2-sol",
        "SCION_REASONING_EFFORT": "high",
        "SCION_BASE_URL": "http://127.0.0.1:8080",
        "SCION_LLM_TIMEOUT_SEC": "180",
        "SCION_LLM_HYPOTHESIS_RESEARCH_TURN_TIMEOUT_SEC": "180",
        "SCION_LLM_CODE_RESEARCH_TURN_TIMEOUT_SEC": "300",
        "SCION_LLM_CODE_RESEARCH_FINALIZE_TIMEOUT_SEC": "300",
        "SCION_PROBLEM_DATA_ROOT": str(data),
        "SCION_WAREHOUSE_DATA_ROOT": str(data),
        "PYTEST_ADDOPTS": "-p no:cacheprovider",
        "TMPDIR": str(root / "tmp"),
    }


def _row(root, number, row, task, question):
    slot = f"slot-{number:02d}"
    problem, level = row["stratum"].split("/")
    folder = root / "inputs" / problem
    budget = row["budget"]
    campaign = root / "runs" / slot
    options = {
        "--problem": folder / "problem-v1.yaml",
        "--source-tree": row["initial_tree_ref"],
        "--protocol": row["configuration_ref"],
        "--split": folder / "split.yaml",
        "--seeds": folder / "seeds.yaml",
        "--research-input": task["question_ref"],
        "--code-research-limits": root / "inputs/limits.json",
        "--public-research": root / "inputs" / f"{level}-{row['arm']}.json",
        "--run-intent": row["run_intent"],
        "--rounds": budget["formal_evaluated_rounds"],
        "--time-limit-sec": budget["per_solve_seconds"],
        "--provider-call-cap": budget["physical_calls"],
        "--provider-transient-retries": 0,
        "--outer-hardwall-sec": budget["outer_wall_seconds"],
        "--campaign-dir": campaign,
    }
    argv = [PYTHON, "-B", "-m", "scion.cli.main", "run"]
    for flag, value in options.items():
        argv.extend((flag, str(value)))
    argv.extend(("--isolate-formal", "--stop-on-proxy-unavailable"))
    return {
        **row,
        "sequence": number,
        "slot": slot,
        "problem": problem,
        "problem_dir": str(folder),
        "question": question,
        "reference_ref": task["reference_ref"],
        "planned_exposure_record_ref": task["exposure_record_ref"],
        "campaign_dir": str(campaign),
        "operator_source_retention_root": str(
            root / "operator/source-retention" / slot
        ),
        "cwd": str(root / "source"),
        "argv": argv,
        "environment": environment(root, folder / "formal-data"),
        "imported": False,
    }


def _matrix(root):
    from p6_decision_offline import matrix
    from tools import p6_mechanism_study as study

    declaration, offline, settings = matrix.prepare()
    declaration["study_ref"] = root.name
    tasks = {task["task_ref"]: task for task in declaration["tasks"]}
    for key, task in tasks.items():
        problem, level = task["stratum"].split("/")
        task.update(
            question_ref=str(root / "questions" / f"{key}.json"),
            initial_tree_ref=str(root / "source" / TREES[problem]),
            configuration_ref=str(root / "inputs" / problem / f"{level}-protocol.yaml"),
            reference_ref=str(root / "private/references" / f"{key}.json"),
            exposure_record_ref=str(root / "private/exposure" / f"{key}.json"),
        )
    ledger = study.verify(declaration, study.assign(declaration))
    rows, configs = [], {}
    for i, (row, old) in enumerate(
        zip(ledger["runs"], offline["runs"], strict=True), 1
    ):
        require(
            all(
                row[k] == old[k]
                for k in ("arm", "stratum", "slot_index", "task_ref", "budget")
            ),
            "rehearsed assignment changed",
        )
        task = tasks[row["task_ref"]]
        question = json.loads(
            (matrix.P5 / "public" / (row["task_ref"] + ".json")).read_bytes()
        )["current_question"]
        run = _row(root, i, row, task, question)
        rows.append(run)
        argv = run["argv"]
        path = Path(argv[argv.index("--public-research") + 1])
        raw = encode(settings[old["run_ref"]])
        require(configs.setdefault(path, raw) == raw, "inconsistent research settings")
    require(len(rows) == 24 and len(configs) == 6, "incomplete study")
    schedule = {
        "study": root.name,
        "framework_git_revision": REV,
        "model_policy": {
            "requested": "gpt-6.2-sol",
            "reasoning": "high",
            "endpoint": "http://127.0.0.1:8080",
            "sampling": "omit temperature/top_p",
            "scion_redispatch": 0,
            "sdk_retries": 0,
            "credential_env": "SCION_API_KEY",
            "credential_value_saved": False,
            "price": None,
            "max_output_tokens": None,
            "context_limit": None,
            "backend_revision": None,
        },
        "ceiling": ledger["ceiling"],
        "sequential_runs": rows,
    }
    return declaration, ledger, configs, schedule


def _ordinary(path):
    require(
        path.resolve() == path and path.is_file() and path.stat().st_nlink == 1,
        f"invalid input path {path}",
    )
    return path.read_bytes()


def _archive(root):
    extras = (
        "scion/experiments/v0.5/p6_decision_offline/matrix.py",
        "scion/tools/p6_mechanism_study.py",
        f"{P5D}/config",
        f"{P5D}/public",
        f"{P5D}/evaluator/diagnostic-reference.json",
    )
    body = subprocess.check_output(
        ["git", "archive", REV, "--", *RUNTIME, *extras], cwd=REPO
    )
    with tarfile.open(fileobj=io.BytesIO(body)) as tar:
        for member in tar:
            if member.isdir():
                continue
            name = Path(member.name)
            require(
                member.isfile() and not name.is_absolute() and ".." not in name.parts,
                "unsafe archive",
            )
            data = tar.extractfile(member).read()
            if any(name.is_relative_to(k) for k in RUNTIME):
                yield root / "source" / name, data
            else:
                require(_ordinary(REPO / name) == data, f"rehearsal input drift {name}")
                if name.name == "code-research-limits.json":
                    yield root / "inputs/limits.json", data


def _formal_files(root):
    """Keep the durable absolute paths from the last formal run, checked against the old pilot."""
    for problem, count in (("cvrp", 25), ("warehouse", 47)):
        rel = Path("inputs") / problem
        source = FORMAL / rel
        data = source / "formal-data"
        cases = [p for p in data.rglob("*") if not p.is_dir()]
        require(len(cases) == count, "incorrect formal file count")
        for case in cases:
            name = case.relative_to(FORMAL)
            raw = _ordinary(case)
            require(_ordinary(PILOT / name) == raw, "pilot case mismatch")
            yield root / name, raw
        for name in (
            "problem-v1.yaml",
            "split.yaml",
            "seeds.yaml",
            "open-protocol.yaml",
            "diagnostic-protocol.yaml",
        ):
            raw = _ordinary(source / name)
            # All stage case IDs were relative in the first pilot. Only paths change.
            previous = raw.replace(bytes(data) + b"/", b"").replace(
                bytes(FORMAL), bytes(PILOT)
            )
            require(
                previous == _ordinary(PILOT / rel / name),
                f"pilot protocol mismatch {problem}/{name}",
            )
            yield root / rel / name, raw.replace(bytes(FORMAL), bytes(root))


def _expected(root):
    yield from _archive(root)
    yield from _formal_files(root)
    declaration, ledger, configs, schedule = _matrix(root)
    yield from configs.items()
    yield root / "declaration.json", encode(declaration)
    yield root / "assignment.json", encode(ledger)
    yield root / "run-plan.json", encode(schedule)
    diagnostics = json.loads(
        _ordinary(REPO / P5D / "evaluator/diagnostic-reference.json")
    )
    prior = json.loads(_ordinary(PILOT / "declaration.json"))
    for task in declaration["tasks"]:
        key = task["task_ref"]
        (old,) = [r for r in prior["tasks"] if r["task_ref"] == key]
        require(
            old["family_ref"] == task["family_ref"]
            and old["stratum"] == task["stratum"],
            "pilot task family",
        )
        raw = _ordinary(REPO / P5D / "public" / f"{key}.json")
        require(
            json.loads(raw) == json.loads(_ordinary(Path(old["question_ref"]))),
            "pilot question mismatch",
        )
        yield Path(task["question_ref"]), raw
        ref = _ordinary(Path(old["reference_ref"]))
        if key in diagnostics:
            require(
                json.loads(ref) == diagnostics[key], "pilot diagnostic reference drift"
            )
        yield Path(task["reference_ref"]), ref
        yield (
            Path(task["exposure_record_ref"]),
            encode(
                {
                    "task_ref": key,
                    "family_ref": task["family_ref"],
                    "question_ref": task["question_ref"],
                    "previous_question": old["question_ref"],
                    "previous_exposure": old["exposure_record_ref"],
                    "e2": str(root / "private/e2.json"),
                    "all_formal_cases": str(
                        root / "inputs" / task["stratum"].split("/")[0] / "split.yaml"
                    ),
                    "exclusion": "Development-exposed. Exclude all task derivatives and 03 variants from formal P6. All stage cases are ineligible for independent P7.",
                    "fresh_campaign": True,
                    "research_history_imports": [],
                    "material_imports": [],
                }
            ),
        )
    review = E2 / "review/joint-e2-reconciliation.json"
    assessment = json.loads(_ordinary(review))
    require(assessment["status"] == "e2_supported_in_this_batch", "prior E2")
    runs = E2 / "operator/execution/results.json"
    rows = json.loads(_ordinary(runs))["dispositions"]
    require(
        len(rows) == 8
        and all(r["costs"]["formal_evaluated_rounds"] == 0 for r in rows),
        "prior E2 coverage",
    )
    yield (
        root / "private/e2.json",
        encode(
            {
                "review": str(review),
                "results": str(runs),
                "status": assessment["status"],
                "case_records": [
                    {
                        k: r[k]
                        for k in ("run_ref", "terminal_ref", "disposition", "costs")
                    }
                    for r in rows
                ],
                "continuity_witnesses": assessment["continuity_witnesses"],
                "scope": "Public process evidence. No formal H/C export or independent solver improvement established.",
            }
        ),
    )


def prepare(root: Path):
    """Only write into a caller-created, private and empty directory."""
    require(
        sys.executable == PYTHON and sys.version_info[:2] == (3, 12),
        "wrong interpreter",
    )
    require(
        root.resolve() == root
        and root.is_dir()
        and not root.stat().st_mode & 0o077
        and not any(root.iterdir()),
        "need a new private root",
    )
    (root / "tmp").mkdir(mode=0o700)
    for path, raw in _expected(root):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(raw)
        path.chmod(0o400 if "formal-data" in path.relative_to(root).parts else 0o600)
    with (root / "private/grid.json").open("xb") as fp:
        fp.write(_grid(root))
    return verify(root)


def verify(root: Path):
    """Read-only. Extra operator and reviewer files never join the runtime."""
    require(
        root.resolve() == root and root.is_dir() and not root.stat().st_mode & 0o077,
        "invalid study root",
    )
    listed = set()
    for path, raw in _expected(root):
        require(
            path not in listed and _ordinary(path) == raw,
            f"changed study input {path.name}",
        )
        if "formal-data" in path.relative_to(root).parts:
            require(path.stat().st_mode & 0o777 == 0o400, "writable formal input")
        listed.add(path)
    for folder in ("source", "inputs", "questions"):
        for f in (root / folder).rglob("*"):
            require(
                not f.is_symlink() and (f.is_dir() or f in listed),
                "unexpected runtime input",
            )
    require(_ordinary(root / "private/grid.json") == _grid(root), "formal layout drift")
    return json.loads(_ordinary(root / "run-plan.json"))


def _grid(root):
    # Only execute native selectors from the exported revision. No provider
    # credentials, campaign construction, local fallback runner or actual solve.
    env = {
        k: v
        for k, v in environment(root, root / "inputs").items()
        if not k.startswith("SCION_")
    }
    return subprocess.check_output(
        [PYTHON, "-B", str(Path(__file__).resolve()), "--grid", str(root)],
        env={**env, "PATH": os.defpath, "LANG": "C.UTF-8"},
        cwd=root / "source",
    )


def _identity(problem, data):
    if problem == "cvrp":
        return data["capacity"], sorted(
            (n["x"], n["y"], n["demand"]) for n in data["nodes"]
        )
    return sorted(
        encode({k: v for k, v in order.items() if k != "order_id"})
        for order in data["orders"]
    )


def _native(root, problem):
    from dataclasses import asdict

    from scion.cli.commands.init_run import _load_cli_problem_adapter
    from scion.config.problem import ProtocolConfig, SeedLedgerConfig, SplitManifest
    from scion.core.models import ExperimentStage
    from scion.observation.exclusions import formal_file_exclusions
    from scion.problem.public_observation import resolve_public_observation_provider
    from scion.problems.cvrp.cvrplib import load_cvrplib_instance
    from scion.protocol.experiment import (
        SeedLedger,
        SplitManager,
        validate_requested_screening_expansion,
    )
    from scion.protocol.experiment.selection import (
        resolve_case_path_details,
        select_cases,
        select_seeds,
    )
    from scion.runtime.isolated_solver import IsolatedSolverRunner

    for name, module in tuple(sys.modules.items()):
        if name.startswith("scion.") and getattr(module, "__file__", None):
            require(
                Path(module.__file__)
                .resolve()
                .is_relative_to(root / "source/scion/scion"),
                f"unexpected framework path {name}",
            )
    cfg = root / "inputs" / problem
    adapter = _load_cli_problem_adapter(cfg / "problem-v1.yaml")
    spec = adapter.spec
    tree = Path(spec.root_dir)
    clone = root / "empty-for-path-check"
    data = cfg / "formal-data"
    split = SplitManifest.from_yaml(cfg / "split.yaml")
    require(
        tree == root / "source" / TREES[problem]
        and list(map(Path, split.safe_data_roots)) == [data],
        "wrong evaluation roots",
    )
    manager = SplitManager(split)
    seeds = SeedLedger(SeedLedgerConfig.from_yaml(cfg / "seeds.yaml"))
    forbidden = set(
        formal_file_exclusions(
            problem_spec=spec,
            split_manifest=split,
            source_roots=(tree, clone),
            split_manager=manager,
        )
    )
    runner = IsolatedSolverRunner(
        adapter, root / "unused-for-grid", data_roots=(tree, data)
    )
    fixtures = (
        resolve_public_observation_provider(adapter, enabled=True)
        .describe()
        .fixture_paths
    )
    require(
        all((tree / f).resolve() not in forbidden for f in fixtures), "exposed case"
    )
    examples = [json.loads((tree / f).read_bytes()) for f in fixtures]
    for n in ("01", "02"):
        text = json.loads((root / f"questions/{problem}-{n}.json").read_bytes())[
            "current_question"
        ]
        examples.append(json.loads(text[text.index("{") :])["instance"])
    public = [_identity(problem, case) for case in examples]
    stages = ("screening", "validation", "frozen", "canary")
    cases = [case for stage in stages for case in getattr(split, stage)]
    require(
        len(cases) == len(set(cases))
        and set(map(Path, cases)) == {p for p in data.rglob("*") if p.is_file()},
        "stage partition",
    )
    for name in cases:
        case = Path(name)
        rel = case.relative_to(data)
        require(
            case.suffix in runner.spec.case_suffixes
            and {case, tree / rel, clone / rel} <= forbidden,
            "formal alias",
        )
        if (tree / rel).exists():
            require(_ordinary(tree / rel) == _ordinary(case), "source case mismatch")
        for source in (tree, clone):
            result = resolve_case_path_details(
                name, workspace=str(source), safe_data_roots=manager.safe_data_roots()
            )
            require(
                result.safe
                and result.resolved == name
                and result.status == "resolved_safe_data_root",
                "case lookup",
            )
        raw = (
            asdict(load_cvrplib_instance(case))
            if problem == "cvrp"
            else json.loads(case.read_bytes())
        )
        require(_identity(problem, raw) not in public, "diagnostic or fixture in split")
    prior = json.loads((FORMAL / "operator/grid-and-alias-audit.json").read_bytes())[
        "problems"
    ][problem]
    configs = {}
    for tier, seconds in (("diagnostic", 1), ("open", 5)):
        protocol = ProtocolConfig.from_yaml(
            cfg / f"{tier}-protocol.yaml"
        ).with_problem_measurement(spec, governance_mode="on")
        validate_requested_screening_expansion(
            config=protocol, split_manifest=split, requested_rounds=4
        )
        require(
            (protocol.canary.cases or manager.get_canary_cases()) == split.canary
            and (protocol.canary.seeds or seeds.get_canary_seeds())
            == seeds.get_canary_seeds()
            and all(
                protocol.runtime.time_limits.resolve(
                    stage="canary", case_path=c, fallback_time_limit_sec=seconds
                )
                == seconds
                for c in split.canary
            ),
            "canary mismatch",
        )
        grids = {}
        previous = prior["configurations"][tier]["stage_grids"]
        required = ["screen", "expand_screen", "validate", "frozen"]
        if problem == "warehouse":
            required.append("expand_validate")
        require(
            set(previous)
            == {f"{a}/{k}" for a in ("modify", "create_new") for k in required},
            "missing stage or action",
        )
        for grid in previous:
            action, key = grid.split("/")
            stage = {
                "screen": ExperimentStage.SCREENING,
                "validate": ExperimentStage.VALIDATION,
                "frozen": ExperimentStage.FROZEN,
            }[key.removeprefix("expand_")]
            expanded = key.startswith("expand_")
            chosen = select_cases(
                config=protocol,
                split_manager=manager,
                stage=stage,
                hypothesis_action=action,
                expand_round=int(expanded),
            )
            selected = select_seeds(
                config=protocol, seed_ledger=seeds, stage=stage, expanded=expanded
            )
            require(
                set(chosen) <= set(getattr(split, stage.value))
                and set(selected) <= set(seeds.get_seeds(stage)),
                "stage crossing",
            )
            require(
                all(
                    protocol.runtime.time_limits.resolve(
                        stage=stage.value, case_path=c, fallback_time_limit_sec=seconds
                    )
                    == seconds
                    for c in chosen
                ),
                "solver time limit",
            )
            require(
                previous[grid]
                == {
                    "cases": len(chosen),
                    "seeds": len(selected),
                    "seconds": {str(seconds): len(chosen)},
                },
                "grid counts",
            )
            grids[grid] = {"cases": chosen, "seeds": selected, "seconds": seconds}
        minimum = 3 + int(protocol.screening.require_expanded_for_pass)
        require(minimum == (4 if problem == "cvrp" else 3), "promotion path")
        configs[tier] = {"grids": grids, "minimum_evaluated_rounds": minimum}
    require(
        sum(len(x["grids"]) for x in configs.values())
        == (16 if problem == "cvrp" else 20),
        "incomplete grids",
    )
    return {
        "formal_inputs": len(cases),
        "canary": split.canary,
        "canary_seeds": seeds.get_canary_seeds(),
        "exclusions_per_tree": len(cases),
        "public_fixture_paths": fixtures,
        "diagnostics_checked": 2,
        "configurations": configs,
    }


if __name__ == "__main__":
    require(len(sys.argv) == 3 and sys.argv[1] == "--grid", "expected --grid ROOT")
    print(encode({p: _native(Path(sys.argv[2]), p) for p in TREES}).decode(), end="")
