"""One matched public replay of every retained pair. No inference about agent behaviour."""

import json
import os
import sys
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import loop_orders
from loop_study import ROOT
from postrun_loop import audit
from scion.tests.test_observation_execution import (
    CHECK,
    FRAMEWORK,
    RUN,
    binding,
    service,
)
from tools.p6_loop_evidence import read, require, same, tree

OUTPUT = ROOT.parent / "v05-p6-loop-review-20261226/records/replay"


def variants(key):
    original = loop_orders.cases()[key]["instance"]
    yield "main", original
    if key == "cv":
        ids = deepcopy(original)
        for node in ids["nodes"][1:]:
            node["id"] = 21 - node["id"]
        yield "id", ids
        load = deepcopy(original)
        a, b = [load["nodes"][i] for i in (2, 16)]
        require((a["demand"], b["demand"]) == (2, 7), "wrong CV witness")
        a["demand"], b["demand"] = b["demand"], a["demand"]
        yield "load", load
    else:
        pack = deepcopy(original)
        for row in pack["orders"]:
            _, a, b = row["spu_list"]
            a["quantity"], b["quantity"] = b["quantity"], a["quantity"]
        yield "pack", pack
        tiny = deepcopy(original)
        tiny["orders"] = [tiny["orders"][i - 1] for i in (1, 3, 4, 12)]
        yield "tiny", tiny
        extra = deepcopy(original)
        extra["orders"][0]["spu_list"][1]["quantity"] += 1
        yield "extra", extra


def order(sequence, index):
    return (
        ("base", "candidate") if (sequence + index) % 2 == 0 else ("candidate", "base")
    )


def cells(plan):
    for row in plan:
        for i, (name, instance) in enumerate(variants(row["pair"]), 1):
            for side in order(row["sequence"], i):
                yield row, name, side, instance


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def score(key, obj):
    metrics = (
        ("fleet_violation", "total_distance")
        if key == "cv"
        else ("subcategory_splits", "total_cost")
    )
    return tuple(obj[k] for k in metrics)


def compare(key, pair):
    require(set(pair) == {"base", "candidate"}, "missing side")
    base, candidate = pair["base"], pair["candidate"]
    if any(not r["valid"] for r in pair.values()):
        return "incomplete"
    require(same(base["limits"], candidate["limits"]), "different process limits")
    b, c = (score(key, r["objective"]) for r in (base, candidate))
    return "tie" if b == c else "win" if c < b else "loss"


def cell(folder, key, instance, source, execute):
    config = {} if key == "cv" else {"operator_selection": "registry"}
    if execute:
        svc = service(folder, warehouse=key == "wh", bounded_subject_diagnostics=True)
        response = svc.observe(
            binding=binding(source, config),
            raw_input=json.dumps(instance).encode(),
            public_args=loop_orders.ARGS[key],
            seed=29,
            limits=RUN,
        )
        save(folder / "result.json", response)
    result = read(folder, "result.json")
    row = {"reason": result["reason_code"], "valid": False}
    if result["data"] != "valid" or result["execution"] != "completed":
        require(
            row["reason"]
            not in (
                "ISOLATION_UNAVAILABLE",
                "PUBLIC_CLOSURE_INVALID",
                "PERSISTENCE_ERROR",
                "INTERNAL_ERROR",
                "USER_INTERRUPTED",
            ),
            "shared fault",
        )
        return row
    raw = folder / "records/observation-000001"
    record = read(raw, "record.json")
    require(
        result["ref"] == "observation-000001/record.json"
        and same(
            {
                k: v
                for k, v in result.items()
                if k not in ("ref", "output_refs", "payload", "check")
            },
            record,
        )
        and same(read(raw, "subject.result"), result["payload"]),
        "wrong logged result",
    )
    args = read(raw, "input/request.json")
    require(
        same(args["instance"], instance)
        and same(args["source_config"], config)
        and args["seed"] == 29
        and args["public_args"] == loop_orders.ARGS[key]
        and same(record["requested_limits"], asdict(RUN)),
        "different solver conditions",
    )
    require(
        tree(raw, "subject") == tree(source.parent, "projection"), "wrong projection"
    )
    require(
        same(
            read(raw, "checker_input/request.json"),
            {"instance": instance, "solution": result["payload"]["solution"]},
        ),
        "checker received a different solution",
    )
    check = read(raw, "checker.result")
    usage = record["usage"]
    limits = {k: usage[k]["limits"] for k in ("subject", "checker")}
    active = asdict(RUN)
    active.update(
        wall_seconds=RUN.wall_seconds - 1 - CHECK.wall_seconds,
        cpu_seconds=RUN.cpu_seconds - CHECK.cpu_seconds,
        output_bytes=RUN.output_bytes - CHECK.output_bytes,
    )
    require(same(limits, {"subject": active, "checker": asdict(CHECK)}), "wrong limits")
    require(
        all(usage[k]["started"] and usage[k]["returncode"] == 0 for k in limits),
        "missing execution",
    )
    require(same(check, result["check"]), "checker conflict")
    row.update(
        limits=limits,
        wall=usage["total_wall_seconds"],
        cpu=sum(usage[k]["cpu_seconds"] for k in limits),
    )
    if check["feasibility"] == check["consistency"] == "pass":
        row.update(valid=True, objective=check["recomputed_objective"])
    return row


def run(execute):
    require(FRAMEWORK.is_relative_to(ROOT / "source"), "use frozen code")
    report = audit()
    plan = read(ROOT, "run-plan.json")["sequential_runs"]
    lineup = list(cells(plan))
    allocation = [[row["run_ref"], name, side] for row, name, side, _ in lineup]
    require(len(allocation) == len(set(map(tuple, allocation))) == 56, "wrong matrix")
    if execute:
        OUTPUT.mkdir()
        save(OUTPUT / "allocation.json", allocation)
        for name in ("replay-design.md", "replay_loop.py", "postrun_loop.py"):
            (OUTPUT / name).write_bytes(Path(__file__).with_name(name).read_bytes())
    require(read(OUTPUT, "allocation.json") == allocation, "changed matrix")
    pairs = {}
    totals = Counter()
    for row, name, side, instance in lineup:
        ref = row["run_ref"]
        formal = report[ref]["formal"]["attempts"][-1]
        folder = OUTPUT / f"{ref}-{name}-{side}"
        source = (
            ROOT
            / "runs"
            / ref
            / (
                "public_research/retained_sources/retained-000001/tree"
                if side == "base"
                else formal["screened_tree"]
            )
        )
        key = row["pair"]
        result = cell(folder, key, instance, source, execute)
        pair = pairs.setdefault(ref + "-" + name, {})
        pair[side] = result
        if len(pair) == 2:
            decision = compare(key, pair)
            totals[decision] += 1
            pair["comparison"] = decision
            print(
                ref,
                name,
                decision,
                pair["base"].get("objective"),
                pair["candidate"].get("objective"),
                flush=True,
            )
    report = {"totals": totals, "pairs": pairs}
    if execute:
        save(OUTPUT / "summary.json", report)
    require(read(OUTPUT, "summary.json") == report, "summary drift")
    print(totals)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] not in (["run"], ["check"]):
        raise SystemExit("run once or check")
    run(sys.argv[1] == "run")
