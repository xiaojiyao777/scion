"""Elara evaluator. Read sealed records as data, execute only fresh isolated workspace copies."""

import argparse
import json
import os
import tempfile
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

import yaml
from scion.observation.config import load_public_research
from scion.observation.service import ObservationService
from scion.observation.source import SourceBinding, SourceCopier, prepare_source
from scion.problems.warehouse_delivery.public_observation import (
    WarehousePublicObservationProvider,
)
from wh_trace import instrument, replace_once, replay, require

REPO = Path(__file__).resolve().parents[4]
SOURCE = REPO / "surrogate"
FRAMEWORK = REPO / "scion/scion"
OLD = REPO.parent / "scion-experiments/v05-p6-continuation-sol62-20261213"
OUTPUT = OLD.parent / "v05-p6-inquiry-offline-20261213/wh"
PROVIDER = WarehousePublicObservationProvider()
REGISTRY = {"operator_selection": "registry"}


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2, allow_nan=False)
        fp.write("\n")


def files(directory):
    return {
        str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob("*") if p.is_file()
    }


def matrix():
    # Public case, seed, iteration cap, seconds, stagnation threshold.
    settings = [
        ("prior", 17, 1, 2, 30),
        ("prior", 17, 2, 2, 30),
        ("prior", 17, 200, 2, 30),
        ("prior", 18, 1, 2, 30),
        ("prior", 18, 200, 2, 30),
        ("current", 17, 5, 2, 30),
        ("current", 17, 6, 2, 30),
        ("current", 17, 200, 2, 30),
        ("current", 18, 1, 2, 30),
        ("current", 1, 200, 2, 30),
        ("current", 1, 400, 2, 30),
        ("current", 1, 400, 5, 30),
        ("current", 1, 200, 2, 200),
    ]
    settings.extend([settings[1], settings[9], settings[12]])
    return [
        {
            "pair": i,
            "case": case,
            "seed": seed,
            "cap": cap,
            "seconds": seconds,
            "limit": limit,
            "trace": trace,
        }
        for i, (case, seed, cap, seconds, limit) in enumerate(settings, 1)
        for trace in (False, True)
    ]


def checked(folder, instance, seed, args, limit=30):
    record = load(folder / "record.json")
    require(
        (record["execution"], record["capture"], record["data"], record["reason_code"])
        == ("completed", "complete", "valid", "COMPLETED"),
        "incomplete observation",
    )
    require(
        all(record["usage"][stage]["started"] for stage in ("subject", "checker")), "not started"
    )
    require(
        load(folder / "input/instance.json") == instance
        and load(folder / "input/request.json")
        == {
            "schema_version": 1,
            "instance": instance,
            "seed": seed,
            "public_args": args,
            "source_config": REGISTRY,
        },
        "input mismatch",
    )
    subject = load(folder / "subject.result")
    require(subject["outcome"] == "returned", "subject failed")
    d = subject["diagnostics"]
    cfg = d["config"]
    require(
        d["operator_selection"] == "registry"
        and (
            cfg["max_iterations"],
            cfg["time_limit_seconds"],
            cfg["random_seed"],
            cfg["no_improve_limit"],
            cfg["pool_size"],
        )
        == (args["max_iterations"], args["time_limit_sec"], seed, limit, 40),
        "config mismatch",
    )
    sol = subject["solution"]
    require(
        load(folder / "checker_input/request.json") == {"instance": instance, "solution": sol},
        "checker input mismatch",
    )
    check = load(folder / "checker.result")
    require(check["feasibility"] == check["consistency"] == "pass", "checker failure")
    keys = ("subcategory_splits", "total_cost")
    objective = [check["recomputed_objective"][k] for k in keys]
    require(objective == [subject["reported_objective"][k] for k in keys], "objective mismatch")
    layout = sorted(
        [v["vehicle_type"], v["region"], sorted(v["order_ids"])]
        for v in sol["vehicles"].values()
        if v["order_ids"]
    )
    return {"objective": objective, "layout": layout}


def base_files():
    # Build from today's checkout before comparison, never import material code.
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temp:
        target = Path(temp)
        prepare_source(
            binding=SourceBinding(SOURCE, "current", "elara", REGISTRY),
            problem_root=SOURCE,
            framework_root=FRAMEWORK,
            spec=PROVIDER.describe(),
            destination=target,
            copier=SourceCopier(forbidden_files=(), max_files=128, max_bytes=8 * 1024**2),
        )
        return {stage: files(target / stage) for stage in ("subject", "runner", "checker")}


def match_source(folder, original):
    for name, raw in original.items():
        require(files(folder / name) == raw, f"{name} source drift")


def references(original):
    run = OLD / "operator/execution"
    require(load(run / "batch-terminal.json")["started"] == 6, "missing terminal")
    prior = load(run / "results.json")["dispositions"][3]
    require(
        prior["run_ref"] == "slot-04" and prior["terminal_reason"] == "research_concluded",
        "wrong predecessor",
    )
    public = OLD / "runs/slot-04/public_research"
    response = load(Path(prior["trace_refs"][30]))["response"]
    note = "materials/000003.note"
    text = (public / note).read_text()
    require(
        response == {"action": "write_research", "kind": "note", "content": text}
        and "endpoint evidence does not identify the winning operator" in text,
        "missing unresolved claim",
    )
    closure = public / "continuity"
    entries = {
        e["origin_ref"]: e
        for e in load(closure / "index.json")["entries"]
        if e["origin_scope"] == "session-000001"
    }

    def verify(ref):
        item = entries[ref]
        raw = (public / ref).read_bytes()
        require(
            len(raw) == item["bytes"] and raw == (closure / item["ref"]).read_bytes(),
            "P4 bytes differ",
        )

    verify(note)
    verify("materials/000001.input")
    instances = {}
    for case, slot, last in (("prior", "04", [13, 7]), ("current", "05", [9, 11])):
        raw = (OLD / f"runs/slot-{slot}/public_research/materials/000001.input").read_bytes()
        fixture = OLD / f"fixtures/wh/{case}/tree/data/instance_development.json"
        data = json.loads(raw)
        require(
            data == load(fixture)
            and [o["spu_list"][0]["quantity"] for o in data["orders"]]
            == [6, 10, 8, 9, 8, 11, 7, *last],
            "Elara case drift",
        )
        instances[case] = data

    matched = {}
    for n in (1, 2, 3, 4, 6, 7, 8, 9):
        name = f"observation-{n:06d}"
        folder = public / name
        req = load(folder / "public_request.json")
        require(
            req["input_ref"] == "materials/000001.input" and req["mode"] == "subject_run",
            "old source differs",
        )
        verify(name + "/public_request.json")
        match_source(folder, original)
        if n in (2, 3):
            require(
                load(folder / "record.json")["reason_code"] == "OUTPUT_LIMIT", "old failure changed"
            )
            matched[name] = "OUTPUT_LIMIT"
            continue
        for file in ("subject.result", "checker.result"):
            verify(f"{name}/{file}")
        value = checked(folder, instances["prior"], req["seed"], req["public_args"])
        matched[name] = {"seed": req["seed"], "args": req["public_args"], **value}
    return instances, {
        "slot": "04",
        "claim": "T031",
        "published_note": entries[note]["ref"],
        "observations": matched,
    }


def overlay(original, setting):
    work = dict(original["subject"])
    if setting["limit"] != 30:
        work["config.py"] = replace_once(
            work["config.py"].decode(), "no_improve_limit: int = 30", "no_improve_limit: int = 200"
        ).encode()
    if setting["trace"]:
        work["vns.py"] = instrument(work["vns.py"].decode()).encode()
    return {**original, "subject": work}


def measure(service, item, instance, source):
    tree = OUTPUT / "trees" / f"{item['case']}-{item['limit']}-{int(item['trace'])}"
    relative = "data/instance_development.json"
    workspace = {**source["subject"], relative: json.dumps(instance).encode()}
    if not tree.exists():
        for name, raw in workspace.items():
            dest = tree / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as fp:
                fp.write(raw)
    require(files(tree) == workspace, "workspace drift")
    # The checker's models and oracle must be unmodified in all arms.
    service.problem_root = tree
    result = service.observe(
        binding=SourceBinding(tree, "current", tree.name, REGISTRY),
        raw_input=workspace[relative],
        public_args={"max_iterations": item["cap"], "time_limit_sec": item["seconds"]},
        seed=item["seed"],
        limits=service.budget.per_action,
    )
    require(result["reason_code"] == "COMPLETED", result["reason_code"])


def inspect(folder, source, item, instance, plain):
    match_source(folder, source)
    args = {"max_iterations": item["cap"], "time_limit_sec": item["seconds"]}
    checked_run = checked(folder, instance, item["seed"], args, item["limit"])
    if not item["trace"]:
        return checked_run, None
    require(checked_run == plain, "instrumentation changed result")
    tape = load(folder / "subject.stdout")
    registry = yaml.safe_load(source["subject"]["registry.yaml"])
    outcome = replay(
        tape,
        cap=item["cap"],
        limit=item["limit"],
        width=40,
        names={x["class_name"] for x in registry["operators"]},
        final=checked_run["objective"],
        layout=checked_run["layout"],
    )
    return {**checked_run, **outcome}, tape


def reconcile(tapes):
    for left, right in [(1, 2), (2, 3), (4, 5), (6, 7), (7, 8), (10, 11), (11, 12), (10, 13)]:
        a, b = tapes[left], tapes[right]
        require(
            a["initial"] == b["initial"]
            and a["layout"] == b["layout"]
            and a["rounds"] == b["rounds"][: len(a["rounds"])],
            f"inconsistent prefix {left}, {right}",
        )
    for left, right in ((2, 14), (10, 15), (13, 16)):
        require(tapes[left] == tapes[right], "repeat changed trajectory")


def check_evidence(instances, previous, rows, budget):
    """Extra post-run checks. Never execute a saved observation or replay a solver."""
    edited = deepcopy(instances["prior"])
    for index, amount in ((7, 9), (8, 11)):
        edited["orders"][index]["spu_list"][0]["quantity"] = amount
    require(edited == instances["current"], "more than two quantities changed")
    for old, new in [(1, 5), (4, 1), (6, 3), (9, 7)]:
        source = previous["observations"][f"observation-{old:06}"]
        item = matrix()[new - 1]
        require(
            source["seed"] == item["seed"]
            and source["args"]
            == {"time_limit_sec": item["seconds"], "max_iterations": item["cap"]},
            "different prior request",
        )
        require(
            all(source[key] == rows[new - 1][key] for key in ("objective", "layout")),
            "different prior result",
        )
    usage = load(OUTPUT / "usage.json")
    require(
        usage["started_subjects"] == usage["started_checkers"] == len(rows) == 32
        and usage["started_analyses"] == 0
        and usage["wall_seconds"] <= budget.total_wall_seconds
        and usage["cpu_seconds"] <= budget.total_cpu_seconds,
        "budget mismatch",
    )
    root = OUTPUT / "records"
    require(len(list(root.glob("observation-*"))) == len(rows), "observation count")
    for i, item in enumerate(matrix(), 1):
        obs = root / f"observation-{i:06}"
        record = load(obs / "record.json")
        tree = f"{item['case']}-{item['limit']}-{int(item['trace'])}"
        require(
            record["requested_limits"] == asdict(budget.per_action)
            and record["source_condition"] == {"role": "current", "source_ref": tree}
            and load(obs / "public/data/instance_development.json") == instances[item["case"]],
            "source or budget drift",
        )


def run(check):
    root = OUTPUT / "records"
    budget = replace(
        load_public_research(OLD / "inputs/public.json").budget,
        max_subject_runs=32,
        max_checker_runs=32,
    )
    plan = {"budget": asdict(budget), "runs": matrix()}
    if check:
        require(load(OUTPUT / "plan.json") == plan, "plan mismatch")
    else:
        save(OUTPUT / "plan.json", plan)
        service = ObservationService(
            provider=PROVIDER,
            problem_root=SOURCE,
            framework_root=FRAMEWORK,
            output_root=root,
            forbidden_files=(),
            budget=budget,
        )
    rows = [{"number": i, "status": "not_run"} for i in range(1, 33)]
    tapes = {}
    try:
        original = base_files()
        instances, previous = references(original)
        plain = None
        for row, item in zip(rows, plan["runs"], strict=True):
            row["status"] = "attempted"
            source = overlay(original, item)
            instance = instances[item["case"]]
            if not check:
                measure(service, item, instance, source)
            folder = root / f"observation-{row['number']:06}"
            result, tape = inspect(folder, source, item, instance, plain)
            if tape is None:
                plain = result
            else:
                tapes[item["pair"]] = tape
            row.update(status="valid", **result)
        reconcile(tapes)
        report = {"previous": previous, "observations": rows}
        if check:
            require(load(OUTPUT / "results.json") == report, "offline replay differs")
            check_evidence(instances, previous, rows, budget)
        else:
            save(OUTPUT / "usage.json", service.usage)
            save(OUTPUT / "results.json", report)
    except BaseException as exc:
        if not check:
            save(
                OUTPUT / "failure.json",
                {"failure": str(exc), "observations": rows, "usage": service.usage},
            )
        raise


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "check"])
    run(parser.parse_args().mode == "check")
