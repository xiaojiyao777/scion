"""Evaluator-only Songlan delivery comparison. No agent script is ever imported."""

import argparse
import inspect
import json
import os
import sys
import time
from dataclasses import asdict, replace
from itertools import combinations
from pathlib import Path

from scion.observation.config import load_public_research
from scion.observation.sandbox import RunLimits
from scion.observation.service import ObservationService
from scion.observation.source import SourceBinding
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from p6_inquiry import cv_probe as ref

sys.path.pop(0)
read, save, files, require = ref.read, ref.save, ref.files, ref.require
OUT = ref.BASE / "v05-p6-delivery-offline-20261214/cv"
B = ref.BASE / "v05-p6-focus-b-sol62-20261213"
A = ref.BASE / "v05-p6-focus-a-sol62-20261213"
FIXTURE = {
    "full": B / "fixtures/cv/current/tree",
    "old": A / "fixtures/cv-original/current/tree",
}
HISTORY = B / "runs/slot-03/public_research/observation-000001"
PUBLIC_FILE = "data/tiny_development.json"
SEEDS = {"full": (1, 2, 3, 17, 31, 41), "old": (1, 3, 17, 23)}
LIMITS = RunLimits(8, 4, 256 * 1024**2, 1024**2, 16 * 1024**2)


# Only these two functions enter the temporary solver tree, with standard imports.
def repartition(instance, customers, expired):
    """Compute the best unordered bipartition, or discard the entire unfinished pair."""
    if not 2 <= len(customers) <= 12:
        raise ValueError("pair size")
    capacity = instance.capacity
    demands = [instance.demand(c) for c in customers]
    home = [instance.distance(instance.depot, c) for c in customers]
    edges = [[instance.distance(a, b) for b in customers] for a in customers]
    size = 1 << len(customers)
    load = [0] * size
    paths = [None] * size
    tours = [None] * size
    for mask in range(1, size):
        if mask % 8 == 1 and expired():
            return None
        first = mask & -mask
        i = first.bit_length() - 1
        load[mask] = load[mask ^ first] + demands[i]
        if load[mask] > capacity:
            continue
        # Held-Karp paths keyed by their last customer. Each predecessor has
        # smaller load or equal load and a smaller mask, so it already exists.
        ends = paths[mask] = {}
        bits = mask
        while bits:
            last = bits & -bits
            bits ^= last
            j = last.bit_length() - 1
            if mask == last:
                ends[j] = (home[j], (customers[j],))
            else:
                best = float("inf")
                for k, (cost, prefix) in paths[mask ^ last].items():
                    total = cost + edges[k][j]
                    if total < best:
                        best, route = total, prefix
                ends[j] = (best, route + (customers[j],))
        tours[mask] = min((cost + home[k], path) for k, (cost, path) in ends.items())

    # First customer stays on the left, removing the two-vehicle symmetry.
    answer = None
    for mask in range(1, size - 1, 2):
        if mask % 64 == 1 and expired():
            return None
        left, right = tours[mask], tours[size - 1 - mask]
        if left and right:
            candidate = left[0] + right[0], left[1], right[1]
            if answer is None or candidate < answer:
                answer = candidate
    if answer is None:
        raise ValueError("no feasible split for incumbent")
    return answer[1:]


def refine(best, context, reserve):
    start = context.remaining_time()
    floor = max(reserve, start - 0.030) + 0.0015

    def expired():
        return context.remaining_time() <= floor

    initial = best.routes_as_tuples()
    context.record_objective_probe(
        "tail_before", best, metadata={"routes": json.dumps(initial), "start": start}
    )
    pairs = sorted(
        (len(initial[i]) + len(initial[j]), i, j) for i, j in combinations(range(len(initial)), 2)
    )
    attempted = completed = 0
    stop = "exhausted"
    commit = None
    for size, i, j in pairs[:3]:
        if size > 12:
            stop = "size"
            break
        if expired():
            stop = "deadline"
            break
        attempted += 1
        split = repartition(best.instance, initial[i] + initial[j], expired)
        if split is None or expired():
            stop = "deadline"
            break
        candidate = best.copy()
        candidate.routes[i].customers = list(split[0])
        candidate.routes[j].customers = list(split[1])
        candidate.rebuild_index()
        if len(candidate.routes_as_tuples()) != len(initial) or not candidate.is_feasible():
            raise ValueError("invalid repartition")
        completed += 1
        remaining = context.remaining_time()
        if remaining <= floor:
            stop = "deadline"
            break
        if candidate.total_cost < best.total_cost:
            commit = remaining
            delta = best.total_cost - candidate.total_cost
            best = candidate
            context.record_best_update(
                best.routes_as_tuples(), phase="tail", delta_from_previous_best=delta
            )
            stop = "improved"
            break
    context.record_objective_probe(
        "tail_after",
        best,
        metadata={
            "stop": stop,
            "attempted": attempted,
            "completed": completed,
            "commit": commit,
            "remaining": context.remaining_time(),
        },
    )
    return best


def programs(arm):
    tree = ref.programs("A")
    require(arm in ("R", "T"), "arm")
    if arm == "R":
        return tree
    helper = "import json\nfrom itertools import combinations\n\n"
    helper += inspect.getsource(repartition) + "\n\n" + inspect.getsource(refine)
    tree["policies/baseline_modules/tail.py"] = helper.encode()
    source = tree[ref.SCHEDULER].decode()
    insertions = {
        "from .acceptance import": "from .tail import refine\n",
        "        while self._within_budget(start_ms, reserve):": (
            "        original_reserve = reserve\n        reserve += 0.030\n"
        ),
        "        budget_hit = self.context.remaining_time() <= reserve": (
            "        reserve = original_reserve\n        best = refine(best, self.context, reserve)\n"
        ),
    }
    for anchor, text in insertions.items():
        require(source.count(anchor) == 1, "scheduler")
        source = source.replace(anchor, text + anchor)
    tree[ref.SCHEDULER] = source.encode()
    return tree


def matrix():
    return [
        {"case": case, "seed": seed, "order": order, "arm": arm}
        for case, seeds in SEEDS.items()
        for seed in seeds
        for order in ("RT", "TR")
        for arm in order
    ]


def controls(case):
    n = 4 * len(SEEDS[case])
    return replace(
        load_public_research(B / "inputs/grouped.json").budget,
        max_subject_runs=n,
        max_checker_runs=n,
        total_wall_seconds=n * LIMITS.wall_seconds,
        total_cpu_seconds=n * LIMITS.cpu_seconds,
        max_storage_bytes=512 * 1024**2,
    )


def source(arm):
    return SourceBinding(
        OUT / "trees" / arm, "base" if arm == "R" else "draft", "offline/" + arm, {}
    )


def check_io(directory, instance, seed, arm):
    request = {
        "schema_version": 1,
        "instance": instance,
        "public_args": ref.ARGS,
        "source_config": {},
        "seed": seed,
    }
    require(
        read(directory / "input/request.json") == request
        and read(directory / "input/instance.json") == instance
        and read(directory / "public" / PUBLIC_FILE) == instance,
        "input mismatch",
    )
    tree = programs(arm)
    require(
        files(directory / "subject") == tree
        and sorted(read(directory / "source_files.json")) == sorted(tree),
        "subject mismatch",
    )
    for name in ("runner", "checker"):
        require(files(directory / name) == files(HISTORY / name), name + " changed")
    output = read(directory / "subject.result")
    solution = output["solution"]
    require(
        output["outcome"] == "returned"
        and read(directory / "checker_input/request.json")
        == {"instance": instance, "solution": solution},
        "checker request",
    )
    checked = read(directory / "checker.result")
    distance = ref.checked(instance, solution, checked)
    diag = output["diagnostics"]
    require(
        diag["solver_algorithm_active"]
        and diag["solver_algorithm_solution_valid"]
        and not diag["solver_algorithm_errors"]
        and diag["solver_algorithm_time_limit_ms"] == 250
        and diag["solver_algorithm_objective"] == checked["recomputed_objective"]
        and diag["solver_algorithm_solution_progress"]["final_total_distance"] == distance,
        "objective",
    )
    return distance, solution["routes"], diag


def prior():
    inputs = {case: read(path / PUBLIC_FILE) for case, path in FIXTURE.items()}
    for case, slot, note_id, runs in (
        ("full", 3, 10, [(1, 1, 599), (4, 2, 599), (9, 3, 584)]),
        ("full", 4, 9, [(2, 17, 599), (6, 31, 599), (5, 41, 599)]),
        ("old", 1, 5, [(2, 17, 537)]),
    ):
        study = B if case == "full" else A
        public = study / f"runs/slot-{slot:02d}/public_research"
        execution = study / "operator/execution"
        row = read(execution / "results.json")["dispositions"][slot - 1]
        count = 4 if case == "full" else 8
        require(
            read(execution / "batch-terminal.json")["dispositions"] == {"no_candidate": count}
            and row["run_ref"] == f"slot-{slot:02d}"
            and row["terminal_reason"] == "research_concluded",
            "prior terminal",
        )
        note = f"materials/{note_id:06d}.note"
        final = read(Path(row["trace_refs"][-1]))["response"]
        require(
            final["action"] == "conclude_research"
            and final["note_refs"] == [note]
            and any(
                read(Path(path))["response"].get("content") == (public / note).read_text()
                for path in row["trace_refs"][-4:-1]
            ),
            "prior note",
        )
        instance = inputs[case]
        require(
            read(public / "materials/000001.input") == instance
            and sum(x["demand"] for x in instance["nodes"]) == (54 if case == "full" else 48),
            "prior instance",
        )
        for number, seed, expected in runs:
            d = public / f"observation-{number:06d}"
            req = read(d / "public_request.json")
            require(
                req["input_ref"] == "materials/000001.input"
                and req["source_role"] == "current"
                and req["public_args"] == ref.ARGS
                and req["seed"] == seed
                and read(d / "record.json")["reason_code"] == "COMPLETED"
                and check_io(d, instance, seed, "R")[0] == expected,
                "prior execution",
            )
    return inputs


def verify_tail(instance, final, distance, diag):
    before, after = diag["solver_algorithm_objective_probes"][-2:]
    require([before["name"], after["name"]] == ["tail_before", "tail_after"], "tail probes")
    start = before["metadata"]["start"]
    initial = json.loads(before["metadata"]["routes"])
    initial_distance = ref.checked(instance, {"routes": initial})
    meta = after["metadata"]
    require(
        before["total_distance"] == initial_distance
        and after["total_distance"] == distance <= initial_distance
        and 0 <= meta["remaining"] <= start <= 0.080
        and 0 <= meta["completed"] <= meta["attempted"] <= 3
        and meta["stop"] in ("deadline", "size", "exhausted", "improved"),
        "tail accounting",
    )
    updates = [e for e in diag["solver_algorithm_best_update_trace"] if e["phase"] == "tail"]
    if distance < initial_distance:
        require(
            meta["stop"] == "improved"
            and meta["completed"] > 0
            and start >= meta["commit"] > max(0.05, start - 0.03) + 0.0015
            and len(updates) == 1
            and updates[0]["total_distance"] == distance
            and updates[0]["delta_from_previous_best"] == initial_distance - distance
            and any(a == b for a, b in zip(initial, final, strict=True)),
            "invalid tail improvement",
        )
    else:
        require(
            final == initial
            and not updates
            and meta["stop"] != "improved"
            and meta["commit"] is None,
            "invalid fallback",
        )
    elapsed_ms = (start - meta["remaining"]) * 1000
    return dict(
        before=initial_distance,
        phase_ms=elapsed_ms,
        tail_overrun=elapsed_ms > 30 or diag["solver_algorithm_runtime_budget_hit"],
        **meta,
    )


def measure(directory, spec, instance, observed_s):
    rec = read(directory / "record.json")
    arm = spec["arm"]
    binding = source(arm)
    usage = rec["usage"]
    require(
        rec["mode"] == "subject_run"
        and rec["source_condition"] == {"role": binding.role, "source_ref": binding.source_ref}
        and rec["requested_limits"] == asdict(LIMITS)
        and [rec[k] for k in ("execution", "capture", "data", "reason_code")]
        == ["completed", "complete", "valid", "COMPLETED"],
        "incomplete record " + rec["reason_code"],
    )
    for name in ("subject", "checker"):
        stage = usage[name]
        require(
            stage["started"]
            and stage["returncode"] == 0
            and stage["reason_code"] == "COMPLETED"
            and stage["limits"]["wall_seconds"] == 3
            and stage["limits"]["cpu_seconds"] == 2,
            "execution " + name,
        )
    distance, routes, diag = check_io(directory, instance, spec["seed"], arm)
    trace = diag["solver_algorithm_alns_iteration_trace"]
    probes = diag["solver_algorithm_objective_probes"]
    vns = [p["metadata"]["iteration"] for p in probes if p["name"] == "vns_embedded_after"]
    count = len(trace)
    updates = [
        [e["iteration"], e["total_distance"]]
        for e in diag["solver_algorithm_best_update_trace"]
        if e["phase"] == "alns"
    ]
    initial = diag["solver_algorithm_solution_progress"]["initial_total_distance"]
    require(
        count == diag["solver_algorithm_search_iterations"]
        and [t["iteration"] for t in trace] == list(range(1, count + 1))
        and len(vns) == diag["solver_algorithm_context_records"].get("vns_embedded", 0)
        and probes[2]["name"] == "vns_initial_after"
        and probes[2]["total_distance"] == initial
        and updates
        == [
            [t["iteration"], t["candidate_after_polish_distance"]]
            for t in trace
            if t["best_improved"]
        ],
        "search trace",
    )
    tail = verify_tail(instance, routes, distance, diag) if arm == "T" else None
    require(
        (updates[-1][1] if updates else initial) == (tail["before"] if tail else distance),
        "handoff",
    )
    elapsed = diag["solver_algorithm_elapsed_ms"]
    subject = usage["subject"]["wall_seconds"]
    checker = usage["checker"]["wall_seconds"]
    total = usage["total_wall_seconds"]
    require(0 < subject + checker <= total <= observed_s and elapsed > 0, "elapsed")
    return {
        "distance": distance,
        "initial": initial,
        "rounds": count,
        "vns": len(vns),
        "polished_first_ten": vns[:10] == list(range(1, 11)),
        "updates": updates,
        "tail": tail,
        "solve_ms": elapsed,
        "budget_hit": diag["solver_algorithm_runtime_budget_hit"],
        "solver_stop": diag["solver_algorithm_stop_reason"],
        "solve_overrun": elapsed > 250,
        "subject_s": subject,
        "checker_s": checker,
        "service_s": total,
        "process_overrun": max(subject, checker) > 3,
        "observation_overrun": max(total, observed_s) > 8,
    }


def opening(left, right):
    def prefix(directory):
        data = read(directory / "subject.result")["diagnostics"]
        fields = (
            "q",
            "destroy_operator",
            "repair_operator",
            "candidate_after_repair_distance",
            "candidate_after_polish_distance",
            "accepted",
            "acceptance_reason",
            "best_improved",
        )
        return [
            [e.get(k) for k in fields] for e in data["solver_algorithm_alns_iteration_trace"][:10]
        ]

    r, t = (item["result"] for item in (left, right))
    return (
        r["initial"] == t["initial"]
        and min(r["rounds"], t["rounds"]) >= 10
        and r["polished_first_ten"]
        and t["polished_first_ten"]
        and prefix(OUT / left["directory"]) == prefix(OUT / right["directory"])
    )


def compare(records):
    require([r["plan"] for r in records] == matrix(), "allocation")
    pairs = []
    for i in range(0, len(records), 2):
        r, t = sorted(records[i : i + 2], key=lambda item: item["plan"]["arm"])
        pair = dict(r["plan"])
        del pair["arm"]
        pairs.append(pair)
        if "result" not in r or "result" not in t:
            pair["outcome"] = "incomplete"
            continue
        a, b = r["result"], t["result"]
        handoff = b["tail"]["before"]
        net = a["distance"] - b["distance"]
        late = b["tail"]["tail_overrun"] or any(
            e[key]
            for e in (a, b)
            for key in ("solve_overrun", "process_overrun", "observation_overrun")
        )
        outcome = "incomplete" if late else "gain" if net > 0 else "loss" if net < 0 else "tie"
        pair.update(
            R=a["distance"],
            T=b["distance"],
            net=net,
            local=handoff - b["distance"],
            gap=handoff - a["distance"],
            common_opening=opening(r, t),
            outcome=outcome,
        )
    repeated = [
        seed
        for seed in SEEDS["full"]
        if all(
            p["outcome"] == "gain" and p["local"] > 0
            for p in pairs
            if p["case"] == "full" and p["seed"] == seed
        )
    ]
    stable = repeated == list(SEEDS["full"]) and all(
        p["outcome"] in ("gain", "tie") and p["common_opening"] for p in pairs
    )
    return {"pairs": pairs, "repeated": repeated, "stable": stable}


def plan():
    return {
        "matrix": matrix(),
        "arguments": ref.ARGS,
        "limits": asdict(LIMITS),
        "budgets": {c: asdict(controls(c)) for c in SEEDS},
        "fixtures": {c: str(path) for c, path in FIXTURE.items()},
    }


def validate_freeze():
    require((HERE / "cv.md").read_bytes().startswith((OUT / "design.md").read_bytes()), "design")
    require(read(OUT / "matrix.json") == matrix() and read(OUT / "plan.json") == plan(), "plan")
    for arm in "RT":
        require(files(source(arm).root) == programs(arm), "frozen tree " + arm)
    return prior()


def freeze():
    prior()
    require(read(OUT / "matrix.json") == matrix(), "initial matrix")
    require((HERE / "cv.md").read_bytes() == (OUT / "design.md").read_bytes(), "initial design")
    for path in (Path(__file__), HERE / "test_cv_delivery.py", Path(ref.__file__)):
        with (OUT / path.name).open("xb") as f:
            f.write(path.read_bytes())
    for arm in "RT":
        for name, raw in programs(arm).items():
            target = source(arm).root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as f:
                f.write(raw)
    save(OUT / "plan.json", plan())
    validate_freeze()


def observer(case):
    root = FIXTURE[case]
    return ObservationService(
        provider=CvrpPublicObservationProvider(),
        problem_root=root,
        framework_root=ref.FRAMEWORK,
        output_root=OUT / case,
        budget=controls(case),
        forbidden_files=tuple(
            path for path in (root / "data").glob("*.json") if path.name != "tiny_development.json"
        ),
    )


def run():
    inputs = validate_freeze()
    for path in (Path(__file__), Path(ref.__file__)):
        require(path.read_bytes() == (OUT / path.name).read_bytes(), "program changed")
    save(OUT / "started.json", {"start_ns": time.time_ns(), "python": sys.version})
    services = {case: observer(case) for case in SEEDS}
    records = []
    stop = None
    for spec in matrix():
        item = {"plan": spec}
        records.append(item)
        if stop:
            item["not_run"] = stop
            continue
        case = spec["case"]
        service = services[case]
        try:
            binding = source(spec["arm"])
            raw = (FIXTURE[case] / PUBLIC_FILE).read_bytes()
            require(json.loads(raw) == inputs[case], "changed input")
            start = time.monotonic()
            try:
                outcome = service.observe(
                    binding=binding,
                    raw_input=raw,
                    public_args=ref.ARGS,
                    seed=spec["seed"],
                    limits=LIMITS,
                )
            finally:
                item["observe_s"] = time.monotonic() - start
            item["directory"] = str(Path(case) / Path(outcome["ref"]).parent)
            item["reason"] = outcome["reason_code"]
            item["result"] = measure(OUT / item["directory"], spec, inputs[case], item["observe_s"])
            require(not service.stopped, "global stop")
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            RuntimeError,
            KeyboardInterrupt,
        ) as exc:
            stop = item["failure"] = repr(exc)
        print(len(records), item, flush=True)
    save(
        OUT / "results.json",
        {
            "records": records,
            "stop": stop,
            "usage": {c: s.usage for c, s in services.items()},
            **compare(records),
        },
    )


def check():
    inputs = validate_freeze()
    data = read(OUT / "results.json")
    records = data["records"]
    seen = {case: 0 for case in SEEDS}
    stop = None
    for spec, item in zip(matrix(), records, strict=True):
        require(item["plan"] == spec, "allocation")
        if stop:
            require(item == {"plan": spec, "not_run": stop}, "skipped row")
            continue
        case = spec["case"]
        if "directory" in item:
            seen[case] += 1
            relative = f"{case}/observation-{seen[case]:06d}"
            require(item["directory"] == relative, "record order")
            require(read(OUT / relative / "record.json")["reason_code"] == item["reason"], "reason")
            if "result" in item:
                require(
                    item["result"]
                    == measure(OUT / relative, spec, inputs[case], item["observe_s"]),
                    "record",
                )
        stop = item.get("failure")
        require(stop or "result" in item, "missing evidence")
    for case, count in seen.items():
        paths = list((OUT / case).glob("observation-*/record.json"))
        require(len(paths) == count, "observation count")
        usage, budget = data["usage"][case], controls(case)
        for stage in ("subject", "checker"):
            starts = sum(read(p)["usage"].get(stage, {}).get("started", False) for p in paths)
            require(starts == usage["started_" + stage + "s"] <= budget.max_subject_runs, "starts")
        require(
            not usage["started_analyses"]
            and usage["wall_seconds"] <= budget.total_wall_seconds
            and usage["cpu_seconds"] <= budget.total_cpu_seconds,
            "budget",
        )
    require(
        data == {"records": records, "stop": stop, "usage": data["usage"], **compare(records)},
        "summary",
    )
    print(data["usage"], stop, data["repeated"], data["stable"])


if __name__ == "__main__":
    os.umask(0o077)
    actions = {"prior": prior, "freeze": freeze, "run": run, "check": check}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
