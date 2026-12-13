"""Evaluator-only Songlan diagnostic. Never import code from research materials."""

import argparse
import itertools
import os
import shutil
import sys
from dataclasses import asdict, replace
from pathlib import Path

from scion.observation.config import load_public_research
from scion.observation.service import ObservationService
from scion.observation.source import SourceBinding
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from p6_inquiry import cv_probe as ref

sys.path.pop(0)

read, save, require, files = ref.read, ref.save, ref.require, ref.files
STUDY = ref.BASE / "v05-p6-pursuit-sol62-20261213"
PUBLIC = STUDY / "runs/slot-06/public_research"
INSTANCE = PUBLIC / "materials/000001.input"
OUT = ref.BASE / "v05-p6-focus-offline-20261213/cv"
FIXTURE = STUDY / "fixtures/cv/current/tree"
CONFIG = "policies/baseline_modules/config.py"


def controls():
    budget = load_public_research(STUDY / "inputs/public.json").budget
    return replace(
        budget,
        max_subject_runs=24,
        max_checker_runs=24,
        total_wall_seconds=192,
        total_cpu_seconds=120,
    )


def programs(arm, cap):
    tree = ref.programs("A")
    require(arm in ("A", "B"), "arm")
    if arm == "B":
        for before, after in [
            (b"EMBEDDED_VNS_CADENCE = 1\n", b"EMBEDDED_VNS_CADENCE = 4\n"),
            (
                b"EMBEDDED_VNS_EARLY_ALWAYS_ITERATIONS = 0\n",
                b"EMBEDDED_VNS_EARLY_ALWAYS_ITERATIONS = 10\n",
            ),
        ]:
            require(tree[CONFIG].count(before) == 1, "configuration changed")
            tree[CONFIG] = tree[CONFIG].replace(before, after)
    if cap is not None:
        require(type(cap) is int and cap >= 10, "iteration cap")
        loop = b"while self._within_budget(start_ms, reserve):"
        require(tree[ref.SCHEDULER].count(loop) == 1, "scheduler changed")
        tree[ref.SCHEDULER] = tree[ref.SCHEDULER].replace(
            loop,
            f"while iteration < {cap} and self._within_budget(start_ms, reserve):".encode(),
        )
    return tree


def rows(stage="delivery", seeds=(17, 23), horizons=None):
    return [
        {
            "stage": stage,
            "seed": seed,
            "cap": cap,
            "seconds": 1.0 if cap else 0.25,
            "order": order,
            "arm": arm,
        }
        for seed in seeds
        for cap in (horizons[seed] if horizons else [None])
        for order in ("AB", "BA")
        for arm in order
    ]


def pairs(records):
    out = []
    for i in range(0, len(records), 2):
        x, y = records[i : i + 2]
        a, b = sorted((x, y), key=lambda r: r["plan"]["arm"])
        spec = dict(a["plan"])
        require(spec.pop("arm") == "A" and b["plan"] == dict(spec, arm="B"), "pair")
        if "result" not in a or "result" not in b:
            out.append(dict(spec, incomplete=True))
            continue
        left, right = a["result"], b["result"]
        delta = left["distance"] - right["distance"]
        work = right["rounds"] - left["rounds"]
        out.append(dict(spec, gain=delta, extra_rounds=work))
    return out


def next_step(primary):
    require([r["plan"] for r in primary] == rows(), "primary allocation")
    contrasts = pairs(primary)
    if any(p.get("incomplete") for p in contrasts):
        return {"choice": "incomplete", "comparisons": contrasts, "plan": []}
    if all(p["gain"] > 0 and p["extra_rounds"] > 0 for p in contrasts):
        return {
            "choice": "transfer",
            "comparisons": contrasts,
            "plan": rows("transfer", (31, 41)),
        }
    horizons = {}
    for seed in (17, 23):
        n = [r["result"]["rounds"] - 1 for r in primary if r["plan"]["seed"] == seed]
        if min(n) < 10 or min(n) == max(n):
            return {"choice": "no_contrast", "comparisons": contrasts, "plan": []}
        horizons[seed] = (min(n), max(n))
    return {
        "choice": "matched",
        "comparisons": contrasts,
        "plan": rows("matched", horizons=horizons),
    }


def audit_source(d, row, instance, source):
    rec = read(d / "record.json")
    require(rec["mode"] == "subject_run" and rec["source_condition"] == source, "role")
    require(
        [rec[k] for k in ("execution", "capture", "data", "reason_code")]
        == ["completed", "complete", "valid", "COMPLETED"],
        "execution",
    )
    for stage in ("subject", "checker"):
        u = rec["usage"][stage]
        require(
            u["started"] and u["returncode"] == 0 and u["reason_code"] == "COMPLETED",
            stage,
        )
    require(
        read(d / "input/request.json")
        == {
            "schema_version": 1,
            "instance": instance,
            "seed": row["seed"],
            "public_args": {"time_limit_sec": row["seconds"]},
            "source_config": {},
        }
        and read(d / "input/instance.json") == instance,
        "request",
    )
    tree = programs(row["arm"], row["cap"])
    require(
        files(d / "subject") == tree and sorted(read(d / "source_files.json")) == sorted(tree),
        "tree",
    )
    for part in ("runner", "checker", "public"):
        require(
            files(d / part) == files(PUBLIC / "observation-000001" / part),
            part + " changed",
        )
    result = read(d / "subject.result")
    require(result["outcome"] == "returned", "no solution")
    sol = result["solution"]
    require(
        read(d / "checker_input/request.json") == {"instance": instance, "solution": sol},
        "checker input",
    )
    distance = ref.checked(instance, sol, read(d / "checker.result"))
    diag = result["diagnostics"]
    limit = row["seconds"] * 1000
    require(
        diag["solver_algorithm_active"]
        and not diag["solver_algorithm_errors"]
        and diag["solver_algorithm_time_limit_ms"] == limit
        and 0 < diag["solver_algorithm_elapsed_ms"] <= limit
        and diag["solver_algorithm_objective"] == read(d / "checker.result")["recomputed_objective"]
        and diag["solver_algorithm_solution_progress"]["final_total_distance"] == distance,
        "runtime",
    )
    return summarize(diag, distance, row["cap"])


def summarize(d, distance, cap):
    trace = d["solver_algorithm_alns_iteration_trace"]
    work = d["solver_algorithm_context_records"]
    n = len(trace)
    require(
        n == work["alns_iterations"] == d["solver_algorithm_search_iterations"]
        and [t["iteration"] for t in trace] == list(range(1, n + 1)),
        "iteration count",
    )
    polished = [
        e["metadata"]["iteration"]
        for e in d["solver_algorithm_objective_probes"]
        if e["name"] == "vns_embedded_after"
    ]
    require(
        polished == sorted(set(polished))
        and len(polished) == work["vns_embedded"]
        and polished[:10] == list(range(1, 11))
        and max(polished) <= n,
        "VNS prefix",
    )
    if cap is not None:
        require(
            n == cap
            and d["solver_algorithm_stop_reason"] == "completed"
            and not d["solver_algorithm_runtime_budget_hit"],
            "cap not reached",
        )
    updates = [
        (u["iteration"], u["total_distance"]) for u in d["solver_algorithm_best_update_trace"]
    ]
    require(
        updates
        == [
            (e["iteration"], e["candidate_after_polish_distance"])
            for e in trace
            if e["best_improved"]
        ],
        "updates",
    )
    start = d["solver_algorithm_solution_progress"]["initial_total_distance"]
    values = [start] + [u[1] for u in updates]
    require(
        values[-1] == distance and all(a > b for a, b in itertools.pairwise(values)),
        "final update",
    )
    return {
        "distance": distance,
        "rounds": n,
        "embedded": len(polished),
        "embedded_ms": d["solver_algorithm_phase_runtime_ms"]["vns_embedded"],
        "elapsed_ms": d["solver_algorithm_elapsed_ms"],
        "updates": [list(e) for e in updates],
    }


def prior():
    instance = read(INSTANCE)
    require(
        instance == read(FIXTURE / "data/tiny_development.json")
        and sum(n["demand"] for n in instance["nodes"]) == 54,
        "decision input",
    )
    disposition = read(STUDY / "operator/execution/results.json")["dispositions"][5]
    require(
        disposition["run_ref"] == "slot-06"
        and disposition["terminal_reason"] == "research_concluded",
        "prior",
    )
    note = read(Path(disposition["trace_refs"][35]))["response"]
    require(
        note["action"] == "write_research"
        and note["kind"] == "note"
        and note["content"] == (PUBLIC / "materials/000007.note").read_text()
        and "neither trace guarantees the gain" in note["content"],
        "T036",
    )
    library = PUBLIC / "continuity"
    entries = {
        r["origin_ref"]: r
        for r in read(library / "index.json")["entries"]
        if r["origin_scope"] == "session-000001"
    }

    def resolve(name):
        e = entries[name]
        require(
            e["availability"] == "available"
            and not e["missing_dependencies"]
            and (library / e["ref"]).read_bytes() == (PUBLIC / name).read_bytes(),
            "projection",
        )
        return e["ref"]

    resolve("materials/000007.note")
    require(
        set(entries["materials/000007.note"]["dependencies"])
        == {resolve(r) for r in note["evidence_refs"]},
        "old links",
    )
    for j, number in [(1, 599), (4, 597)]:
        d = PUBLIC / f"observation-{j:06d}"
        req = read(d / "public_request.json")
        require(
            req["input_ref"] == "materials/000001.input"
            and req["source_role"] == "current"
            and req["seed"] == 17
            and req["public_args"] == {"time_limit_sec": 0.25},
            "prior request",
        )
        evidence = audit_source(
            d,
            rows()[0],
            instance,
            {"role": "current", "source_ref": "session-000001/current"},
        )
        require(evidence["distance"] == number, "prior distance")
    return instance


def binding(row):
    arm, cap = row["arm"], row["cap"]
    name = arm if cap is None else f"{arm}-{cap}"
    return SourceBinding(
        OUT / "trees" / name, "base" if name == "A" else "draft", "offline/" + name, {}
    )


def audit_record(item, i, instance):
    row = item["plan"]
    refname = f"observation-{i:06d}/record.json"
    require(item["ref"] == refname, "order")
    d = (OUT / "records" / refname).parent
    saved = read(d / "record.json")
    require(
        saved["requested_limits"] == asdict(ref.LIMITS)
        and saved["usage"]["subject"]["limits"]["wall_seconds"] == 3,
        "limits",
    )
    src = binding(row)
    require(files(src.root) == programs(row["arm"], row["cap"]), "stored tree")
    return audit_source(d, row, instance, {"role": src.role, "source_ref": src.source_ref})


def divergence(a, b):
    keys = (
        "q",
        "destroy_operator",
        "repair_operator",
        "candidate_after_repair_distance",
        "candidate_after_polish_distance",
        "accepted",
        "acceptance_reason",
        "best_improved",
    )
    return next(
        (i for i, (u, v) in enumerate(zip(a, b), 1) if any(u.get(k) != v.get(k) for k in keys)),
        None,
    )


def paths(all_rows):
    """Verify within-arm prefixes by seed, excluding the deadline-sensitive final iteration."""
    prefixes = {}
    decisions = {}
    for item in all_rows:
        if "result" not in item:
            continue
        row = item["plan"]
        d = (OUT / "records" / item["ref"]).parent
        trace = read(d / "subject.result")["diagnostics"]["solver_algorithm_alns_iteration_trace"]
        if not row["cap"]:
            trace = trace[:-1]
        key = (row["arm"], row["seed"])
        prev = prefixes.get(key, [])
        require(divergence(prev, trace) is None, "inconsistent within-arm prefix")
        if len(trace) > len(prev):
            prefixes[key] = trace
    for seed in sorted({s for _, s in prefixes}):
        a, b = (prefixes.get((arm, seed), []) for arm in "AB")
        if not a or not b:
            continue
        first = divergence(a, b)
        require(
            min(len(a), len(b)) >= 10 and (first is None or first > 10),
            "different opening",
        )
        decisions[str(seed)] = {
            "first_difference": first,
            "common_horizon": min(len(a), len(b)),
        }
        if first:
            decisions[str(seed)].update({arm: trace[first - 1] for arm, trace in zip("AB", [a, b])})
    return decisions


def execute(service, schedule, instance, offset=0):
    records = []
    failure = None
    for i, row in enumerate(schedule, 1 + offset):
        item = {"plan": row}
        records.append(item)
        if failure:
            item["not_run"] = failure
            continue
        try:
            src = binding(row)
            tree = programs(row["arm"], row["cap"])
            if not src.root.exists():
                for key, data in tree.items():
                    p = src.root / key
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with p.open("xb") as f:
                        f.write(data)
            require(files(src.root) == tree, "tree before execution")
            out = service.observe(
                binding=src,
                raw_input=INSTANCE.read_bytes(),
                seed=row["seed"],
                public_args={"time_limit_sec": row["seconds"]},
                limits=ref.LIMITS,
            )
            item.update(ref=out["ref"], reason=out["reason_code"])
            require(
                out["reason_code"] == "COMPLETED" and not service.stopped,
                "stopped " + out["reason_code"],
            )
            item["result"] = audit_record(item, i, instance)
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            IndexError,
            TypeError,
        ) as error:
            failure = repr(error)
            item["failed"] = failure
        print(i, item, flush=True)
    return records


def evaluate(records):
    try:
        return {"pairs": pairs(records), "paths": paths(records)}
    except ValueError as exc:
        return {"pairs": pairs(records), "inconclusive": str(exc)}


def choose(primary):
    status = evaluate(primary)
    if "inconclusive" in status:
        return {"choice": "inconclusive", "plan": [], "detail": status["inconclusive"]}
    return next_step(primary)


def plan():
    return {
        "schedule": rows(),
        "budget": asdict(controls()),
        "limits": asdict(ref.LIMITS),
    }


def run():
    instance = prior()
    OUT.mkdir(mode=0o700, parents=True)
    shutil.copyfile(HERE / "cv.md", OUT / "design.md")
    shutil.copyfile(Path(__file__), OUT / "cv_probe.py")
    save(OUT / "plan.json", plan())
    service = ObservationService(
        provider=CvrpPublicObservationProvider(),
        problem_root=FIXTURE,
        framework_root=ref.FRAMEWORK,
        output_root=OUT / "records",
        budget=controls(),
        forbidden_files=tuple(
            p for p in (FIXTURE / "data").glob("*.json") if p.name != "tiny_development.json"
        ),
    )
    primary = execute(service, rows(), instance)
    save(OUT / "delivery.json", primary)
    follow = choose(primary)
    save(OUT / "choice.json", follow)
    extra = execute(service, follow["plan"], instance, len(primary))
    records = primary + extra
    save(
        OUT / "results.json",
        {"records": records, "usage": service.usage, **evaluate(records)},
    )


def check():
    instance = prior()
    require((HERE / "cv.md").read_bytes().startswith((OUT / "design.md").read_bytes()), "design")
    require(read(OUT / "plan.json") == plan(), "plan")
    primary = read(OUT / "delivery.json")
    data = read(OUT / "results.json")
    recs = data["records"]
    require(recs[:8] == primary, "delivery")
    follow = read(OUT / "choice.json")
    require(follow == choose(primary), "branch")
    require([r["plan"] for r in recs] == rows() + follow["plan"], "schedule")
    failure = None
    for i, item in enumerate(recs, 1):
        if failure:
            require(item == {"plan": item["plan"], "not_run": failure}, "skipped assignment")
        elif "failed" in item:
            failure = item["failed"]
            require(failure and "result" not in item, "failure")
        else:
            require(
                item["reason"] == "COMPLETED" and item["result"] == audit_record(item, i, instance),
                "record",
            )
    # Recheck each side by side at identical budgets. The pooled first-difference
    # summary keeps the longest available prefix per arm, irrespective of its timing.
    for i in range(0, len(recs), 2):
        group = recs[i : i + 2]
        if all("result" in item for item in group) and "inconclusive" not in data:
            seed = str(group[0]["plan"]["seed"])
            pair = paths(group)[seed]
            first = data["paths"][seed]["first_difference"]
            expected = first if first and first <= pair["common_horizon"] else None
            require(pair["first_difference"] == expected, "paired divergence")
    records = list((OUT / "records").glob("observation-*/record.json"))
    require(len(records) == sum("ref" in r for r in recs) <= 24, "record count")
    for stage in ("subject", "checker"):
        starts = sum(read(p)["usage"].get(stage, {}).get("started", False) for p in records)
        require(starts == data["usage"]["started_" + stage + "s"], "count")
    require(
        not data["usage"]["started_analyses"]
        and data["usage"]["wall_seconds"] <= 192
        and data["usage"]["cpu_seconds"] <= 120,
        "budget",
    )
    require({"records": recs, "usage": data["usage"], **evaluate(recs)} == data, "summary")
    print(
        follow["choice"],
        data["usage"],
        data["pairs"],
        data.get("inconclusive"),
        failure,
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "prior", "check"))
    args = parser.parse_args()
    {"run": run, "prior": prior, "check": check}[args.command]()
