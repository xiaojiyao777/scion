"""One evaluator-only CVRP matrix. The unchanged checker runs in its own sandbox."""

import argparse
import base64
import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path

from scion.observation.config import load_public_research
from scion.observation.sandbox import RunLimits
from scion.observation.service import ObservationService
from scion.observation.source import SourceBinding
from scion.problems.cvrp.public_checker import check
from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider

HERE = Path(__file__).resolve().parent
BASE = Path("/home/clawd/research/scion-experiments")
STUDY = BASE / "v05-p6-continuation-sol62-20261213"
PUBLIC = STUDY / "runs/slot-01/public_research"
OUT = BASE / "v05-p6-inquiry-offline-20261213/cv"
FRAMEWORK = HERE.parents[2] / "scion"
PROBLEM = FRAMEWORK / "problems/cvrp"
ARGS = {"time_limit_sec": 0.25}
LIMITS = RunLimits(8, 5, 512 * 1024**2, 1024**2, 16 * 1024**2)
FULL = "materials/000010.input"
INPUTS = {"full": FULL, "original": "materials/000001.input"}
SCHEDULER = "policies/baseline_modules/scheduler.py"


def read(p):
    return json.loads(p.read_bytes())


def save(p, data):
    with p.open("x") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def files(directory):
    return {
        str(p.relative_to(directory)): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def matrix():
    return [
        {"case": case, "seed": seed, "order": order, "arm": arm}
        for case in INPUTS
        for seed in (17, 23)
        for order in ("ABC", "CBA")
        for arm in order
    ]


def programs(arm):
    """Keep all editable policies. Construct each independent tree from repository source."""
    tree = {"policies/" + path: raw for path, raw in files(PROBLEM / "policies").items()}
    if arm == "A":
        return tree
    require(arm in ("B", "C"), "arm")
    scheduler = tree[SCHEDULER].decode()
    start = "        while self._within_budget(start_ms, reserve):"
    end = "        budget_hit = self.context.remaining_time() <= reserve"
    require(scheduler.count(start) == scheduler.count(end) == 1, "scheduler changed")
    scheduler = scheduler.replace(
        start, "        exit_reserve = reserve\n        reserve += 0.040\n" + start
    )
    hook = "        reserve = exit_reserve\n"
    if arm == "C":
        tree["policies/baseline_modules/cv_pair.py"] = (HERE / "cv_pair.py").read_bytes()
        scheduler = scheduler.replace(
            "from .acceptance import", "from .cv_pair import finish\nfrom .acceptance import"
        )
        hook += "        best = finish(best, self.context, reserve)\n"
    tree[SCHEDULER] = scheduler.replace(end, hook + end).encode()
    return tree


def checked(instance, solution, result=None):
    replayed = check(instance, solution)
    if result is not None:
        require(result == replayed, "checker replay")
    result = replayed
    require(result["consistency"] == result["feasibility"] == "pass", "infeasible")
    score = result["recomputed_objective"]
    require(score["routes"] == 3 and score["fleet_violation"] == 0, "fleet")
    return score["total_distance"]


def execution(d, instance, seed, tree, role, ref):
    rec = read(d / "record.json")
    require(
        rec["mode"] == "subject_run"
        and rec["execution"] == "completed"
        and rec["capture"] == "complete"
        and rec["data"] == "valid"
        and rec["reason_code"] == "COMPLETED",
        "incomplete execution",
    )
    require(rec["source_condition"] == {"role": role, "source_ref": ref}, "source reference")
    require(rec["requested_limits"] == asdict(LIMITS), "limits")
    require(
        all(
            rec["usage"][name]["started"] and rec["usage"][name]["returncode"] == 0
            for name in ("subject", "checker")
        ),
        "work accounting",
    )
    expected = {
        "schema_version": 1,
        "instance": instance,
        "seed": seed,
        "public_args": ARGS,
        "source_config": {},
    }
    require(
        read(d / "input/request.json") == expected and read(d / "input/instance.json") == instance,
        "request mismatch",
    )
    require(
        files(d / "subject") == tree and sorted(read(d / "source_files.json")) == sorted(tree),
        "source mismatch",
    )
    for name in ("runner", "checker"):
        require(files(d / name) == files(PUBLIC / "observation-000015" / name), name + " changed")
    result = read(d / "subject.result")
    require(result["outcome"] == "returned", "no result")
    sol = result["solution"]
    require(
        read(d / "checker_input/request.json") == {"instance": instance, "solution": sol},
        "checker input",
    )
    distance = checked(instance, sol, read(d / "checker.result"))
    diag = result["diagnostics"]
    require(
        diag["solver_algorithm_active"]
        and diag["solver_algorithm_errors"] == 0
        and diag["solver_algorithm_time_limit_ms"] == 250
        and 0 < diag["solver_algorithm_elapsed_ms"] <= 250
        and diag["solver_algorithm_objective"] == read(d / "checker.result")["recomputed_objective"]
        and diag["solver_algorithm_solution_progress"]["final_total_distance"] == distance,
        "runtime",
    )
    return distance, sol, diag


def analysis(number, refs):
    d = PUBLIC / f"observation-{number:06d}"
    rec = read(d / "record.json")
    require(
        rec["mode"] == "analysis"
        and rec["execution"] == "completed"
        and rec["capture"] == "complete"
        and rec["reason_code"] == "COMPLETED",
        "prior analysis failed",
    )
    req = read(d / "public_request.json")
    params = read(d / "input/request.json")["instance"]
    require(req["input_refs"] == refs and set(params) == set(refs), "analysis parameters")
    require(
        (d / "input/analysis.py").read_bytes() == (PUBLIC / req["script_ref"]).read_bytes(),
        "analysis source",
    )
    for ref in refs:
        require(
            base64.b64decode(params[ref]["data"], validate=True) == (PUBLIC / ref).read_bytes(),
            "old input",
        )
    return read(d / "analysis.result")


def prior():
    disposition = read(STUDY / "operator/execution/results.json")["dispositions"][0]
    require(
        disposition["run_ref"] == "slot-01"
        and disposition["terminal_reason"] == "research_concluded",
        "prior status",
    )
    note = read(Path(disposition["trace_refs"][60]))["response"]
    require(
        note["action"] == "write_research"
        and note["kind"] == "note"
        and note["content"] == (PUBLIC / "materials/000013.note").read_text()
        and "双路线" in note["content"],
        "T061",
    )
    cases = {k: read(PUBLIC / v) for k, v in INPUTS.items()}
    for number, key, seed, target in [
        (2, "original", 17, 537),
        (15, "full", 17, 599),
        (18, "full", 23, 599),
    ]:
        d = PUBLIC / f"observation-{number:06d}"
        req = read(d / "public_request.json")
        require(
            req["input_ref"] == INPUTS[key] and req["seed"] == seed and req["public_args"] == ARGS,
            "prior request",
        )
        actual, _, _ = execution(
            d, cases[key], seed, programs("A"), "current", "session-000001/current"
        )
        require(actual == target, "prior distance")
    candidate = analysis(17, [FULL])[FULL]
    routes = candidate["optimal_routes"]
    require(
        checked(cases["full"], {"routes": routes}) == 583,
        "old feasible target",
    )
    diagnostic = analysis(20, [FULL, "observation-000015/subject.result"])
    original = read(PUBLIC / "observation-000015/subject.result")["solution"]["routes"]
    require(
        diagnostic["incumbent_routes"] == original
        and diagnostic["incumbent_distance"] == 599
        and original[2] in routes
        and diagnostic["two_route_exact_diagnostic"][0]["best_total_with_third_fixed"] == 583,
        "fixed third route",
    )
    return cases


def assignment(row):
    return ("base" if row["arm"] == "A" else "draft"), "offline/" + row["arm"]


def verify_probe(instance, distance, solution, diag):
    probes = diag["solver_algorithm_objective_probes"]
    require(len(probes) >= 2, "missing pair probe")
    prev, after = probes[-2:]
    require(
        [p["name"] for p in probes if p["name"].startswith("pair_")]
        == ["pair_before", "pair_after"]
        and [prev["name"], after["name"]] == ["pair_before", "pair_after"],
        "missing pair probe",
    )
    routes = json.loads(prev["metadata"]["routes"])
    before = checked(instance, {"routes": routes})
    meta = after["metadata"]
    require(
        before == prev["total_distance"] and after["total_distance"] == distance <= before,
        "phase distance",
    )
    require(
        0 <= meta["completed"] <= meta["attempted"] <= 3
        and meta["stop"] in {"improved", "deadline", "exhausted"},
        "work",
    )
    updates = [u for u in diag["solver_algorithm_best_update_trace"] if u["phase"] == "pair"]
    if before > distance:
        require(
            meta["stop"] == "improved"
            and meta["completed"] > 0
            and len(updates) == 1
            and updates[0]["delta_from_previous_best"] == before - distance
            and updates[0]["total_distance"] == distance
            and any(a == b for a, b in zip(routes, solution["routes"], strict=True)),
            "pair provenance",
        )
    else:
        require(
            routes == solution["routes"] and not updates and meta["stop"] != "improved",
            "false improvement",
        )
    return {"before": before, "phase_ms": after["elapsed_ms"] - prev["elapsed_ms"], **meta}


def audit_row(row, d, cases):
    arm = row["arm"]
    tree = programs(arm)
    require(files(OUT / "trees" / arm) == tree, "arm tree")
    instance = cases[row["case"]]
    distance, sol, diag = execution(d, instance, row["seed"], tree, *assignment(row))
    summary = {
        "distance": distance,
        "elapsed_ms": diag["solver_algorithm_elapsed_ms"],
        "alns_iterations": len(diag["solver_algorithm_alns_iteration_trace"]),
    }
    if arm == "C":
        summary.update(verify_probe(instance, distance, sol, diag))
    return summary


def comparisons(rows):
    require([item["plan"] for item in rows] == matrix(), "allocation")
    pairs = []
    for index in range(0, len(rows), 3):
        unit = rows[index : index + 3]
        plan = unit[0]["plan"]
        entry = {k: plan[k] for k in ("case", "seed", "order")}
        arms = {x["plan"]["arm"]: x["evidence"] for x in unit if "evidence" in x}
        if len(arms) < 3:
            entry["incomplete"] = "no valid triple"
        elif not 0 <= arms["C"]["phase_ms"] <= 40:
            entry["incomplete"] = "pair phase outside 40 ms"
        else:
            a, b, c = (arms[name]["distance"] for name in "ABC")
            entry.update(
                A=a, B=b, C=c, net=a - c, reservation_cost=b - a, phase_gain=arms["C"]["before"] - c
            )
        pairs.append(entry)
    return pairs


def run():
    require(
        (HERE / "cv.md").read_bytes().startswith((OUT / "design.md").read_bytes()),
        "design mismatch",
    )
    cases = prior()
    save(OUT / "plan.json", matrix())
    for p in ("cv_probe.py", "cv_pair.py"):
        shutil.copyfile(HERE / p, OUT / p)
    for arm in "ABC":
        for name, raw in programs(arm).items():
            path = OUT / "trees" / arm / name
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as fp:
                fp.write(raw)
    budget = load_public_research(STUDY / "inputs/public.json").budget
    service = ObservationService(
        provider=CvrpPublicObservationProvider(),
        problem_root=PROBLEM,
        framework_root=FRAMEWORK,
        output_root=OUT / "records",
        budget=budget,
        forbidden_files=tuple(
            p for p in (PROBLEM / "data").glob("*.json") if p.name != "tiny_development.json"
        ),
    )
    rows = []
    stop = None
    for n, row in enumerate(matrix(), 1):
        result = {"plan": row}
        if not stop:
            try:
                raw = (PUBLIC / INPUTS[row["case"]]).read_bytes()
                out = service.observe(
                    binding=SourceBinding(OUT / "trees" / row["arm"], *assignment(row), {}),
                    raw_input=raw,
                    public_args=ARGS,
                    seed=row["seed"],
                    limits=LIMITS,
                )
                result.update(ref=out["ref"], reason=out["reason_code"])
                if out["reason_code"] == "COMPLETED":
                    result["evidence"] = audit_row(
                        row, (OUT / "records" / out["ref"]).parent, cases
                    )
                if service.stopped:
                    stop = out["reason_code"]
            except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError) as exc:
                result["error"] = repr(exc)
                stop = repr(exc)
        else:
            result["not_run"] = stop
        print(n, result, flush=True)
        rows.append(result)
    save(
        OUT / "results.json",
        {"rows": rows, "stop": stop, "usage": service.usage, "pairs": comparisons(rows)},
    )


def check_closure():
    """Compare the original T061 evidence with its single-session public projection."""
    library = PUBLIC / "continuity"
    entries = read(library / "index.json")["entries"]
    rows = [e for e in entries if e.get("origin_scope") == "session-000001"]
    by_origin = {e["origin_ref"]: e for e in rows}
    require(
        len(rows) == len(by_origin) == len({e["ref"] for e in rows}), "ambiguous projected origin"
    )

    def resolve(name):
        item = by_origin[name]
        require(
            item["availability"] == "available" and not item["missing_dependencies"],
            "missing original",
        )
        file = library / item["ref"]
        require(
            file.is_relative_to(library)
            and file.resolve() == file
            and file.stat().st_size == item["bytes"]
            and file.read_bytes() == (PUBLIC / name).read_bytes(),
            "projection differs",
        )
        return item

    note = resolve("materials/000013.note")
    require(note["supersedes_ref"] == resolve("materials/000011.note")["ref"], "revision")
    for num in (2, 15, 17, 18, 20):
        leaf = f"observation-{num:06d}"
        observation = resolve(f"{leaf}/public.json")
        req = f"{leaf}/public_request.json"
        request = read(PUBLIC / req)
        refs = {req, *read(PUBLIC / f"{leaf}/public.json")["output_refs"]}
        refs.update(f"{leaf}/subject/{name}" for name in read(PUBLIC / f"{leaf}/source_files.json"))
        if request["mode"] == "subject_run":
            refs.add(request["input_ref"])
        else:
            refs.update([request["script_ref"], *request["input_refs"]])
        require(
            {resolve(ref)["ref"] for ref in refs} == set(observation["dependencies"]),
            "dependencies",
        )


def replay():
    cases = prior()
    check_closure()
    require(read(OUT / "plan.json") == matrix(), "plan")
    data = read(OUT / "results.json")
    for n, (row, result) in enumerate(zip(matrix(), data["rows"], strict=True), 1):
        require(result["plan"] == row, "allocation")
        if "evidence" in result:
            require(result["ref"] == f"observation-{n:06d}/record.json", "record order")
            require(
                audit_row(row, (OUT / "records" / result["ref"]).parent, cases)
                == result["evidence"],
                "evidence",
            )
    require(data["pairs"] == comparisons(data["rows"]), "paired observations")
    if not data["stop"]:
        require(
            all(r.get("reason") == "COMPLETED" and "evidence" in r for r in data["rows"]),
            "expected the closed complete batch",
        )
        require(
            len(list((OUT / "records").glob("observation-*/record.json"))) == len(matrix()),
            "record count",
        )
        for name in ("subject", "checker"):
            count = sum(
                read(OUT / "records" / r["ref"])["usage"].get(name, {}).get("started", False)
                for r in data["rows"]
            )
            require(count == data["usage"]["started_" + name + "s"], "work totals")
    print(data["usage"], data["stop"], data["pairs"])


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["run", "check", "prior"])
    args = parser.parse_args()
    if args.command == "run":
        run()
    elif args.command == "check":
        replay()
    else:
        print(list(prior()))
