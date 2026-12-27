"""Once-only public replay of the completed 12-slot pilot. No model access."""

import os
import sys
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from inputs.orders import ROLES, read_batch, validate
from limits import storage_stop
from pilot_plan import REV, ROOT, encode, plan, presentation, save, source_files
from scion.observation import service
from scion.observation.config import TERMINAL_REASONS, load_public_research
from scion.observation.sandbox import ObservationSandbox
from scion.observation.source import SourceBinding, SourceCopier, prepare_source
from scion.problem.spec import ProblemSpecV1
from scion.problems.cvrp import research_orders as delivery
from tools.p6_loop_evidence import binary, path, read, require, same, tree

from scion.problems.warehouse_delivery import research_orders as loading

HERE = Path(__file__).resolve().parent
OUT = ROOT.parent / "v05-p6-transfer-review-20261227/replay"
RAW = OUT / "raw"
FRAMEWORK = ROOT / "source/scion/scion"
SIDES = ("base", "candidate")
ARGS = {
    "cv": {"time_limit_sec": 0.25},
    "wh": {"time_limit_sec": 2, "max_iterations": 150},
}
CONFIG = {"cv": {}, "wh": {"operator_selection": "registry"}}
TARGETS = {"main": ["equivalent", "changed"], "equivalent": ["main"]}
PARTS = ("runner", "checker", "public")


def schedule(slots):
    for repeat in (1, 2):
        for ref, slot in slots.items():
            if "candidate" not in slot["sources"]:
                continue
            for pos, case in enumerate(slot["cases"], 1):
                reverse = (slot["sequence"] + pos + repeat - 1) % 2
                yield {
                    "id": f"r{repeat}-{ref}-p{pos}",
                    "slot": ref,
                    "repeat": repeat,
                    "position": pos,
                    "case": case,
                    "sides": list(SIDES[::-1] if reverse else SIDES),
                    "transfers": TARGETS.get(case, []),
                }


def provider(slot):
    root = Path(slot["initial_tree"])
    spec = ProblemSpecV1.model_validate(
        yaml.safe_load(binary(root.parent, "problem-v1.yaml"))
    )
    module = delivery if slot["problem"] == "cv" else loading
    cls = module.OrderAdapter if slot["cases"] == ["prior"] else module.OrderSetAdapter
    return cls(spec).public_observation_provider()


def binding(slot, side):
    root = Path(slot["sources"][side]["retained"])
    return SourceBinding(root / "tree", "current", root.name, CONFIG[slot["problem"]])


def check_projection(raw, slot, side):
    retained = Path(slot["sources"][side]["retained"])
    require(tree(raw, "subject") == tree(retained, "projection"), "projection drift")
    original = Path(slot["control"])
    for part in PARTS:
        require(tree(raw, part) == tree(original, part), f"{part} drift")


def check_source(slot, side, original, campaign, budget):
    retained = path(
        campaign,
        f"public_research/retained_sources/retained-{SIDES.index(side) + 1:06}",
    )
    meta = read(retained, "source.json")
    kind = "initial_baseline" if side == "base" else "accepted_head"
    require(
        meta["kind"] == kind and meta["original_path"] == str(original),
        "source mismatch",
    )
    full = tree(retained, "tree")
    rel = original.relative_to(campaign)
    copies = ROOT / "operator/source-retention" / campaign.name
    require(full == tree(campaign, rel) == tree(copies, rel), "complete solver differs")
    public = tree(retained, "projection")
    require(
        {name: full[name] for name in meta["public_paths"]} == public,
        "projection incomplete",
    )
    if side == "base":
        fixture = Path(slot["initial_tree"])
        require(tree(fixture.parent, "tree") == full, "original baseline differs")
    else:
        require(
            full
            == tree(
                ROOT / "operator/observed-workspaces" / campaign.name, original.name
            ),
            "candidate copy differs",
        )
        if slot["problem"] == "wh":
            for name in ("config.py", "solver.py", "vns.py", "pool.py"):
                require(
                    full[name] == binary(Path(slot["initial_tree"]), name),
                    "search budget drift",
                )
    slot["sources"][side] = {
        "original": str(original),
        "retained": str(retained),
        "files": len(full),
        "public": len(public),
    }
    adapter = provider(slot)
    with TemporaryDirectory() as staging:
        files = prepare_source(
            binding=binding(slot, side),
            problem_root=Path(slot["initial_tree"]),
            framework_root=FRAMEWORK,
            spec=adapter.describe(),
            destination=Path(staging),
            copier=SourceCopier(
                forbidden_files=(),
                max_files=budget.max_files_per_action - 16,
                max_bytes=budget.max_source_bytes,
            ),
        )
        check_projection(Path(staging), slot, side)
        expected_config = adapter.source_config(files, initial=side == "base")
        require(
            adapter.validate_source_config(expected_config, files)
            == CONFIG[slot["problem"]],
            "source config",
        )


def inspect_slot(row, record, batch, budget):
    ref, n = row["run_ref"], row["sequence"]
    campaign = path(ROOT, "runs/" + ref)
    item = read(ROOT, f"operator/execution/{n:02}.json")
    require(
        same(item["disposition"], record)
        and record["run_ref"] == ref
        and not any(
            item[k]["issues"] for k in ("retention", "observed_workspaces", "evidence")
        ),
        "ledger",
    )
    summary = read(campaign, "campaign_summary.json")
    result = summary["run_result"]
    refs = item["evidence"]["metric_refs"]
    require(
        same(result, read(campaign, "status.json")["run_result"])
        and summary["screened_experiments"]
        == result["evaluated_rounds"]
        == result["formal_screened_candidates"]
        == len(refs)
        == int(record["disposition"] == "evaluated")
        and record["terminal_reason"] == result["stop_reason"],
        "terminal mismatch",
    )
    require(
        same(
            read(campaign, "public_research/configuration.json"),
            read(ROOT, "inputs/public.json"),
        ),
        "slot limits differ",
    )
    block = row["pair"]
    cases = (
        ["prior"]
        if row["role"] == "prior"
        else [ROLES[i + 1] for i in presentation(block)]
    )
    instances = {
        e["role"]: e["instance"]
        for e in batch["rows"]
        if e["block"] == block and e["role"] in cases
    }
    slot = {
        "sequence": n,
        "block": block,
        "problem": block[:2],
        "cases": cases,
        "instances": instances,
        "control": str(path(campaign, "public_research/observation-000001")),
        "disposition": record["disposition"],
        "initial_tree": row["initial_tree_ref"],
        "sources": {},
    }
    for i, name in enumerate(cases, 1):
        require(
            binary(Path(slot["initial_tree"]), f"data/research/{i:02}.json")
            == encode(instances[name])
            == binary(campaign, f"public_research/materials/{i:06}.input"),
            "order mismatch",
        )
    original = campaign / "champions/champion_v1"
    check_source(slot, "base", original, campaign, budget)
    if refs:
        protocol = summary["steps"][-1]["protocol_result"]
        metric = path(campaign, protocol["raw_metrics_ref"])
        require(
            metric.parent == campaign / "metrics" and refs == [str(metric)],
            "unbound metrics",
        )
        data = read(metric.parent, metric.name)
        work = data["solver_workdirs"]
        candidate = Path(work["candidate"])
        require(
            data["stage"] == protocol["stage"] == "screening"
            and work["champion"] == str(original)
            and candidate.parent == campaign / "candidate_workspaces"
            and candidate.name.startswith("candidate-"),
            "unbound solver",
        )
        slot["metric"] = str(metric)
        check_source(slot, "candidate", candidate, campaign, budget)
    return slot


def manifest():
    require(
        Path(service.__file__).resolve() == FRAMEWORK / "observation/service.py",
        "use bb51440c",
    )
    require(
        tree(ROOT, "source") == {str(k): v for k, v in source_files(ROOT)},
        "frozen framework drift",
    )
    allocation = read(ROOT, "run-plan.json")
    require(same(allocation, plan(ROOT)), "allocation drift")
    batch = read_batch(ROOT / "private/batch.json")
    validate(batch, "pilot")
    terminal = read(ROOT, "operator/execution/batch-terminal.json")
    require(
        terminal["status"] == "complete"
        and terminal["stop_reason"] is None
        and terminal["dispositions"] == {"evaluated": 10, "research_concluded": 2},
        "batch incomplete",
    )
    config = load_public_research(ROOT / "inputs/public.json")
    budget = config.budget
    require(
        config.bounded_subject_diagnostics
        and budget.per_action == service.RunLimits(15, 10, 512 << 20, 1 << 20, 16 << 20)
        and budget.checker == service.RunLimits(3, 2, 256 << 20, 65536, 1 << 20)
        and budget.preparation_wall_seconds == 2,
        "unexpected limits",
    )
    records = read(ROOT, "operator/execution/results.json")["dispositions"]
    slots = {
        row["run_ref"]: inspect_slot(row, rec, batch, budget)
        for row, rec in zip(allocation["sequential_runs"], records, strict=True)
    }
    pairs = list(schedule(slots))
    require(
        len(slots) == 12
        and len(pairs) == len({p["id"] for p in pairs}) == 68
        and sum(2 * len(p["transfers"]) for p in pairs) == 96,
        "matrix drift",
    )
    return {
        "framework": REV,
        "budget": asdict(budget),
        "seed": 29,
        "args": ARGS,
        "config": CONFIG,
        "slots": slots,
        "pairs": pairs,
    }


def remap(slot, old, target, solution):
    if target == "changed":
        return solution
    before, after = [slot["instances"][name] for name in (old, target)]
    if slot["problem"] == "cv":
        ids = {
            a["id"]: b["id"]
            for a, b in zip(before["nodes"], after["nodes"], strict=True)
        }
        return {"routes": [[ids[i] for i in route] for route in solution["routes"]]}
    ids = {
        a["order_id"]: b["order_id"]
        for a, b in zip(before["orders"], reversed(after["orders"]), strict=True)
    }
    return {
        "vehicles": {
            k: dict(v, order_ids=[ids[i] for i in v["order_ids"]])
            for k, v in solution["vehicles"].items()
        },
        "assignment": {ids[k]: v for k, v in solution["assignment"].items()},
    }


def observe(folder, slot, case, side, budget, execute):
    source = binding(slot, side)
    instance = slot["instances"][case]
    args = ARGS[slot["problem"]]
    if execute:
        svc = service.ObservationService(
            provider=provider(slot),
            problem_root=Path(slot["initial_tree"]),
            framework_root=FRAMEWORK,
            output_root=folder / "records",
            forbidden_files=(),
            budget=budget,
            bounded_subject_diagnostics=True,
        )
        result = svc.observe(
            binding=source,
            raw_input=encode(instance),
            public_args=args,
            seed=29,
            limits=budget.per_action,
        )
        save(folder / "result.json", result)
    result = read(folder, "result.json")
    raw = folder / "records/observation-000001"
    record = read(raw, "record.json")
    require(
        result["ref"] == "observation-000001/record.json"
        and same(
            record,
            {
                k: v
                for k, v in result.items()
                if k not in ("ref", "output_refs", "payload", "check")
            },
        )
        and record["source_condition"]
        == {"role": "current", "source_ref": source.source_ref}
        and same(record["requested_limits"], asdict(budget.per_action)),
        "observation mismatch",
    )
    reason, usage = record["reason_code"], record["usage"]
    require(
        reason not in TERMINAL_REASONS
        and reason
        not in (
            "SOURCE_UNAVAILABLE",
            "PUBLIC_DEPENDENCY_UNAVAILABLE",
            "LIMIT_NOT_AVAILABLE",
            "INPUT_INVALID",
        )
        and all(
            x["reason_code"] not in TERMINAL_REASONS
            for k, x in usage.items()
            if k in ("subject", "checker")
        ),
        "shared failure",
    )
    check_projection(raw, slot, side)
    active = replace(
        budget.per_action, wall_seconds=10, cpu_seconds=8, output_bytes=960 * 1024
    )
    require(
        same(
            read(raw, "input/request.json"),
            {
                "schema_version": 1,
                "instance": instance,
                "public_args": args,
                "seed": 29,
                "source_config": source.config,
                "subject_output_bytes": active.output_bytes,
            },
        )
        and same(read(raw, "input/instance.json"), instance),
        "different request",
    )
    for stage, limit in (("subject", active), ("checker", budget.checker)):
        if stage in usage:
            require(
                same(usage[stage]["limits"], asdict(limit)), "different process caps"
            )
    if reason != "COMPLETED":
        return reason, None
    require(
        record["execution"] == "completed"
        and record["capture"] == "complete"
        and record["data"] == "valid"
        and all(
            usage[k]["started"] and usage[k]["returncode"] == 0
            for k in ("subject", "checker")
        ),
        "incomplete result",
    )
    payload = read(raw, "subject.result")
    check = read(raw, "checker.result")
    require(
        same(payload, result["payload"])
        and same(check, result["check"])
        and same(
            read(raw, "checker_input/request.json"),
            {"instance": instance, "solution": payload["solution"]},
        ),
        "checker input drift",
    )
    if check["consistency"] != "pass" or check["feasibility"] != "pass":
        return "invalid_solution", None
    return reason, payload["solution"]


def mapped_check(folder, slot, case, target, solution, limits, execute):
    job = folder / f"map-{target}"
    if solution is None:
        require(not job.exists(), "unexpected cross-check")
        return "missing_valid_source"
    request = {
        "instance": slot["instances"][target],
        "solution": remap(slot, case, target, solution),
    }
    if execute:
        save(job / "input/request.json", request)
        (job / "empty").mkdir()
        spec = provider(slot).describe()
        result = ObservationSandbox().run(
            subject=job / "empty",
            runtime=folder / "records/observation-000001/checker",
            inputs=job / "input",
            module=spec.checker_module,
            mode="checker",
            limits=limits,
            dependencies=spec.checker_dependencies,
        )
        data = asdict(result)
        for key in ("stdout", "stderr", "result"):
            save(job / key, data.pop(key))
        save(job / "process.json", data)
    usage = read(job, "process.json")
    require(
        same(read(job, "input/request.json"), request)
        and same(usage["limits"], asdict(limits))
        and usage["reason_code"] not in TERMINAL_REASONS,
        "mapping failure",
    )
    if usage["reason_code"] != "COMPLETED":
        return usage["reason_code"]
    require(usage["started"] and usage["returncode"] == 0, "missing checker")
    return read(job, "result")["feasibility"]


def utc():
    return datetime.now(UTC).isoformat()


def run(execute):
    matrix = manifest()
    budget = load_public_research(ROOT / "inputs/public.json").budget
    require(
        OUT.resolve() == OUT
        and not OUT.stat().st_mode & 0o077
        and binary(HERE, "replay.md") == binary(OUT, "design-and-readback.md")
        and binary(HERE, "replay.md").split("## 只读复核".encode())[0]
        == binary(OUT, "design-before.md").split("## 只读复核".encode())[0],
        "registration mismatch",
    )
    if execute:
        RAW.mkdir()
        save(OUT / "replay.py", binary(HERE, "replay.py"))
        save(OUT / "plan.json", matrix)
        save(
            OUT / "start.json",
            {"utc": utc(), "pairs": 68, "max_solves": 136, "max_mappings": 96},
        )
    require(
        same(read(OUT, "plan.json"), matrix)
        and binary(HERE, "replay.py") == binary(OUT, "replay.py"),
        "replay changed",
    )
    positions = {p["id"] + "-" + s: (p, s) for p in matrix["pairs"] for s in p["sides"]}
    states = {k: "not_run" for k in positions}
    checks = {
        f"{k}/{t}": "not_run" for k, (p, _) in positions.items() for t in p["transfers"]
    }
    solutions = {}
    try:
        for key, (pair, side) in positions.items():
            if execute:
                require(not storage_stop(OUT, "running"), "storage")
                save(
                    RAW / key / "admitted.json",
                    {"utc": utc(), "index": len(solutions) + 1},
                )
            require(
                read(RAW / key, "admitted.json")["index"] == len(solutions) + 1,
                "positions out of order",
            )
            states[key] = "started_or_incomplete"
            states[key], solutions[key] = observe(
                RAW / key,
                matrix["slots"][pair["slot"]],
                pair["case"],
                side,
                budget,
                execute,
            )
            if execute and len(solutions) % 16 == 0:
                print(len(solutions), "positions processed", flush=True)
        for key, (pair, _) in positions.items():
            for target in pair["transfers"]:
                if execute:
                    require(not storage_stop(OUT, "running"), "storage")
                name = f"{key}/{target}"
                checks[name] = "started_or_incomplete"
                checks[name] = mapped_check(
                    RAW / key,
                    matrix["slots"][pair["slot"]],
                    pair["case"],
                    target,
                    solutions[key],
                    budget.checker,
                    execute,
                )
        require(
            same(matrix, manifest()) and {p.name for p in RAW.iterdir()} == set(states),
            "inventory changed",
        )
    finally:
        status = {"solves": states, "mappings": checks}
        if execute:
            save(OUT / "positions.json", status)
        require(same(read(OUT, "positions.json"), status), "status drift")
    if execute:
        save(
            OUT / "terminal.json",
            {
                "utc": utc(),
                "status": "finished",
                "positions": len(states),
                "mappings": len(checks),
            },
        )
    require(read(OUT, "terminal.json")["status"] == "finished", "missing terminal")
    print(
        "Verified",
        len(states),
        "solver positions and",
        len(checks),
        "mapping positions.",
    )


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["preflight"]:
        print(len(manifest()["pairs"]), "planned pairs")
    elif sys.argv[1:] in (["run"], ["check"]):
        run(sys.argv[1] == "run")
    else:
        raise SystemExit("preflight | run | check")
