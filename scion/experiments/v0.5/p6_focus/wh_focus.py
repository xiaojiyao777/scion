"""Evaluator only. Separate carried solutions, random draws and the cost of short runs."""

import argparse
import base64
import importlib.util
import os
import sys
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
INQUIRY = HERE.parent / "p6_inquiry"
SEALED = HERE.parents[4] / "scion-experiments/v05-p6-pursuit-sol62-20261213"
OUTPUT = SEALED.parent / "v05-p6-focus-offline-20261213/wh"
TARGET = [1, 6600]


def helpers(output):
    # Use a private instance of the versioned evaluator, with a fresh output root.
    spec = importlib.util.spec_from_file_location("inquiry_wh", INQUIRY / "wh_probe.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(INQUIRY))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    module.OUTPUT = output
    return module


old = helpers(OUTPUT)
require, load, save = old.require, old.load, old.save


def matrix():
    settings = [("short", n) for n in range(1, 7)]
    settings += [(k, n) for n in (1, 2) for k in ("carry", "pool", "rng")]
    return [
        {
            "pair": i,
            "case": k,
            "seed": n,
            "cap": 30 if k == "short" else 150,
            "seconds": 2,
            "limit": 30 if k == "short" else 200,
            "trace": traced,
        }
        for i, (k, n) in enumerate(settings, 1)
        for traced in (False, True)
    ]


def reference(original):
    start = SEALED / "operator/execution"
    disposition = load(start / "results.json")["dispositions"][0]
    require(
        load(start / "batch-terminal.json")["started"] == 6
        and disposition["run_ref"] == "slot-01"
        and disposition["terminal_reason"] == "research_concluded",
        "previous disposition",
    )
    public = SEALED / "runs/slot-01/public_research"
    closure = public / "continuity"
    entries = {
        row["origin_ref"]: row
        for row in load(closure / "index.json")["entries"]
        if row["origin_scope"] == "session-000001"
    }

    def verify(name):
        entry = entries[name]
        path = public / name
        other = closure / entry["ref"]
        require(
            other.resolve() == other
            and other.is_relative_to(closure)
            and path.read_bytes() == other.read_bytes()
            and path.stat().st_size == entry["bytes"],
            "published evidence differs",
        )
        return path

    note = "materials/000005.note"
    claim = load(Path(disposition["trace_refs"][34]))["response"]
    require(
        claim["action"] == "write_research"
        and claim["kind"] == "note"
        and claim["content"] == verify(note).read_text()
        and "test longer patience under the actual SLA" in claim["content"]
        and "observation-000008/analysis.result" in claim["evidence_refs"]
        and entries[note]["dependencies"]
        == [entries[ref]["ref"] for ref in claim["evidence_refs"]],
        "prior wording or references changed",
    )
    for ref in claim["evidence_refs"]:
        verify(ref)
    instance = load(verify("materials/000001.input"))
    require(
        instance == load(SEALED / "private/wh-case.json")["instance"]
        and [sum(s["quantity"] for s in o["spu_list"]) for o in instance["orders"]]
        == [6, 10, 8, 9, 8, 11, 7, 9, 11],
        "wrong Elara order",
    )
    for n, seed, expected in ((1, 1, [2, 8400]), (2, 17, TARGET)):
        folder = f"observation-{n:06}"
        old.match_source(public / folder, original)
        request = load(verify(folder + "/public_request.json"))
        for file in ("/subject.result", "/checker.result"):
            verify(folder + file)
        args = {"time_limit_sec": 2, "max_iterations": 200}
        outcome = old.checked(public / folder, instance, seed, args)
        require(
            request["input_ref"] == "materials/000001.input"
            and request["source_role"] == "current"
            and request["mode"] == "subject_run"
            and request["seed"] == seed
            and request["public_args"] == args
            and outcome["objective"] == expected,
            "prior run changed",
        )
    result_ref = "observation-000008/analysis.result"
    prior = load(verify(result_ref))
    diagnostic = public / "observation-000008"
    request = load(verify("observation-000008/public_request.json"))
    inputs = load(diagnostic / "input/request.json")["instance"]
    refs = {
        "materials/000001.input",
        *(f"observation-000001/subject/{name}" for name in original["subject"]),
    }
    require(
        request == load(Path(disposition["trace_refs"][32]))["response"]
        and request["mode"] == "analysis"
        and request["script_ref"] == "materials/000004.script"
        and verify(request["script_ref"]).read_bytes()
        == (diagnostic / "input/analysis.py").read_bytes()
        and set(request["input_refs"]) == set(inputs) == refs
        and inputs == load(diagnostic / "input/instance.json")
        and all(unpack(inputs[ref]) == verify(ref).read_bytes() for ref in refs),
        "prior replay inputs",
    )
    current = load(Path(disposition["trace_refs"][34]))["structured_context"]
    arrived = current["public_observation"]["tool_results"][-1]
    delivered(arrived, result_ref, verify(result_ref).read_bytes())
    require(
        any(
            v["seed"] == 1
            and v["patience"] == 200
            and v["cap"] == 200
            and v["seconds"] == 2
            and v["changes"] == [[1, 2, 8400], [133, 1, 6600]]
            for v in prior
        ),
        "missing prior diagnostic",
    )
    return instance


def unpack(item):
    require(item["encoding"] == "base64", "wrong encoding")
    return base64.b64decode(item["data"], validate=True)


def delivered(item, ref, raw):
    require(
        item["action"] == "read_research"
        and item["ok"]
        and item["complete"]
        and item["ref"] == ref
        and item["offset"] == 0
        and item["next_offset"] == item["total_bytes"] == len(raw)
        and unpack(item) == raw,
        "incomplete delivery",
    )


def overlay(original, item):
    prepared = old.overlay(original, item)
    code = prepared["subject"]["vns.py"].decode()
    intervention = {
        "short": "",
        "carry": "",
        "pool": "pool.initialize([s.deep_copy() for s in seeds], instance)",
        "rng": "rng.seed(cfg.random_seed)",
    }[item["case"]]
    when = "if iteration and iteration % 30 == 0 and no_improve_count == iteration:"
    extra = ""
    if item["trace"]:
        extra += """        if iteration and iteration % 30 == 0:
            count = sum(layout(sol) == tape["layout"] for sol in pool.all())
            tape.setdefault("boundaries", []).append([iteration, count])
"""
    if intervention:
        extra += f"        {when}\n            {intervention}\n"
        if item["trace"]:
            extra += '            tape.setdefault("resets", []).append(iteration)\n'
    anchor = "        current_pool = pool.all()"
    code = old.replace_once(code, anchor, extra + anchor)
    compile(code, "vns.py", "exec")
    prepared["subject"]["vns.py"] = code.encode()
    return prepared


def validate(tape, item, result):
    require(result["rounds"] == item["cap"], "incomplete work")
    boundaries = list(range(30, item["cap"], 30))
    checkpoints = tape.get("boundaries", [])
    require(
        [n for n, _ in checkpoints] == boundaries and all(0 <= x <= 40 for _, x in checkpoints),
        "pool checkpoints",
    )
    first = min((u["round"] for u in result["updates"]), default=item["cap"] + 1)
    resets = [n for n in boundaries if n < first and item["case"] in ("pool", "rng")]
    require(tape.get("resets", []) == resets, "wrong reset condition")
    return {"boundaries": checkpoints, "resets": resets}


def portfolio(group):
    # Charge every process. The first-hit count is retrospective, not an early stop.
    rounds = 0
    first = None
    for run in group:
        for step in run["updates"]:
            if first is None and step["to"][:2] == TARGET:
                first = (rounds + step["round"]) * 40
        rounds += run["rounds"]
    require(rounds == 150, "work differs")
    return {
        "objective": min(run["objective"] for run in group),
        "proposals": rounds * 40,
        "first_target_round_end": first,
        **{k: sum(run[k] for run in group) for k in ("subject_wall", "subject_cpu")},
    }


def compare(runs, tapes, seed):
    def rows(name):
        return tapes[name, seed]["rounds"]

    baseline = rows("carry")
    require(len(baseline) == 150, "wrong horizon")
    for name in ("carry", "pool", "rng"):
        require(rows(name)[:30] == rows("short"), "short prefix mismatch")
    different = {}
    for name in ("pool", "rng"):
        pairs = zip(baseline, rows(name), strict=True)
        differences = [i for i, (a, b) in enumerate(pairs, 1) if a != b]
        different[name] = differences[0] if differences else None
    # Compare actual proposals and results, excluding the intentionally cumulative stale count.
    repeats = all(
        {k: row[k] for k in ("proposals", "objective", "layout")}
        == {k: baseline[i % 30][k] for k in ("proposals", "objective", "layout")}
        for i, row in enumerate(rows("rng"))
    )
    return {
        "first_difference": different,
        "rng_repeats_first_block": repeats,
        "shorts": portfolio([runs["short", n] for n in range(seed, seed + 5)]),
        **{k: portfolio([runs[k, seed]]) for k in ("carry", "pool", "rng")},
    }


def budget():
    prior = old.load_public_research(SEALED / "inputs/public.json").budget
    return replace(
        prior,
        per_action=replace(prior.per_action, wall_seconds=10, cpu_seconds=7),
        max_subject_runs=24,
        max_checker_runs=24,
        total_wall_seconds=240,
        total_cpu_seconds=168,
    )


def run(check):
    root = OUTPUT / "records"
    limits = budget()
    plan = {"budget": asdict(limits), "runs": matrix()}
    service = None
    rows = [{"number": i, "status": "not_run"} for i in range(1, len(matrix()) + 1)]
    if check:
        require(load(OUTPUT / "plan.json") == plan, "plan differs")
    else:
        OUTPUT.mkdir(parents=True, exist_ok=False)
        (OUTPUT / "design.md").write_bytes((HERE / "wh.md").read_bytes())
        (OUTPUT / "wh_focus.py").write_bytes(Path(__file__).read_bytes())
        save(OUTPUT / "plan.json", plan)
    try:
        if check:
            with tempfile.TemporaryDirectory() as tmp:
                original = helpers(Path(tmp)).base_files()
        else:
            original = old.base_files()
        instance = reference(original)
        if not check:
            service = old.ObservationService(
                provider=old.PROVIDER,
                problem_root=old.SOURCE,
                framework_root=old.FRAMEWORK,
                output_root=root,
                forbidden_files=(),
                budget=limits,
            )
        runs, tapes = {}, {}
        plain = None
        for row, item in zip(rows, plan["runs"], strict=True):
            row["status"] = "attempted"
            source = overlay(original, item)
            if not check:
                old.measure(service, item, instance, source)
            folder = root / f"observation-{row['number']:06}"
            result, tape = old.inspect(folder, source, item, instance, plain)
            record = load(folder / "record.json")
            tree = f"{item['case']}-{item['limit']}-{int(item['trace'])}"
            subject = record["usage"]["subject"]
            require(
                record["requested_limits"] == asdict(limits.per_action)
                and subject["limits"]["wall_seconds"] == subject["limits"]["cpu_seconds"] == 5
                and record["source_condition"] == {"role": "current", "source_ref": tree}
                and load(folder / "public/data/instance_development.json") == instance,
                "execution scope",
            )
            row.update(
                status="valid",
                **result,
                subject_wall=subject["wall_seconds"],
                subject_cpu=subject["cpu_seconds"],
            )
            if tape is None:
                plain = result
            else:
                row.update(validate(tape, item, result))
                key = (item["case"], item["seed"])
                tapes[key] = tape
                runs[key] = {
                    **result,
                    **{k: rows[row["number"] - 2][k] for k in ("subject_wall", "subject_cpu")},
                }
        report = {
            "records": rows,
            "comparisons": {str(n): compare(runs, tapes, n) for n in (1, 2)},
        }
        usage = load(OUTPUT / "usage.json") if check else service.usage
        require(
            usage["started_subjects"] == usage["started_checkers"] == len(rows) == 24
            and usage["started_analyses"] == 0
            and usage["wall_seconds"] <= limits.total_wall_seconds
            and usage["cpu_seconds"] <= limits.total_cpu_seconds
            and len(list(root.glob("observation-*"))) == 24,
            "budget mismatch",
        )
        if check:
            require(load(OUTPUT / "results.json") == report, "results changed")
        else:
            save(OUTPUT / "usage.json", usage)
            save(OUTPUT / "results.json", report)
        print(usage, report["comparisons"])
    except BaseException as exc:
        if not check:
            save(
                OUTPUT / "failure.json",
                {
                    "failure": str(exc),
                    "records": rows,
                    "usage": service.usage if service else None,
                },
            )
        raise


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["run", "check"])
    run(parser.parse_args().mode == "check")
