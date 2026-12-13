"""Post-run attribution of the actual solver inputs. No new scoring or execution."""

import argparse
import json
import os
from pathlib import Path

from pursuit import EXEC, PRIVATE, ROOT, files, fixture, read, save
from tools.p6_material_reuse import file_bytes, require


def inspect(row, disp):
    """Separate source role, public input and the input actually checked."""
    key = row["pair"]
    campaign = Path(row["campaign_dir"])
    public = campaign / "public_research"
    current = read(fixture(key) / "question.json")["current_question"]
    target = read(PRIVATE / f"{key}-case.json")["instance"]
    require(read(public / "materials/000001.input") == target, "wrong public instance")
    tree = files(fixture(key) / "tree")
    result = {
        "pair": key,
        "measurements": [],
        "problems": [],
        "notes": [],
        "conclusions": [],
    }
    seen = []
    for i, path in enumerate(disp["trace_refs"], 1):
        trace = read(Path(path))
        context = trace["structured_context"]
        entries = {e["ref"]: e for e in context["research_material_index"]}
        cap = context["public_observation"]
        require(current == cap["research_run"]["current_question"], "changed question")
        if context["hypothesis_research"]["turn_index"] == 0:
            seen = []
        require(cap["tool_results"][: len(seen)] == seen, "feedback")
        for fb in cap["tool_results"][len(seen) :]:
            if not fb["ok"] or fb.get("execution") not in (None, "completed"):
                result["problems"].append(
                    {"feedback": i, "code": fb["reason_code"], "ref": fb.get("ref")}
                )
            if not fb["ok"] or fb.get("mode") != "subject_run":
                continue
            require(
                i > 1 and fb["ref"] in entries,
                "observation has no prior request or entry",
            )
            folder = public / Path(fb["ref"]).parent
            require(
                folder.resolve(strict=True) == folder and folder.is_relative_to(public),
                "scope",
            )
            req = read(folder / "public_request.json")
            inp = read(folder / "input/request.json")
            ref = req["input_ref"]
            entry = entries[ref]
            require(
                fb["data"] == "valid" and req["source_role"] == "current",
                "invalid measurement",
            )
            require(
                read(Path(disp["trace_refs"][i - 2]))["response"] == req,
                "request correspondence",
            )
            require(
                all(req[k] == inp[k] for k in ["seed", "public_args"]),
                "arguments differ",
            )
            require(
                json.loads(file_bytes(public, ref))
                == read(folder / "input/instance.json")
                == inp["instance"],
                "instance mismatch",
            )
            subject = read(folder / "subject.result")
            require(
                read(folder / "checker_input/request.json")
                == {"instance": inp["instance"], "solution": subject["solution"]},
                "checker inputs",
            )
            checker = read(folder / "checker.result")
            require(
                checker["feasibility"] == checker["consistency"] == "pass", "checker"
            )
            source = files(folder / "subject")
            require(
                len(source) == {"wh": 16, "cv": 13}[key]
                and all(tree[k] == v for k, v in source.items()),
                "source changed",
            )
            inst = inp["instance"]
            result["measurements"].append(
                {
                    "request": i - 1,
                    "feedback": i,
                    "observation": fb["ref"],
                    "input": ref,
                    "origin": entry.get("origin_scope"),
                    "local": ref == "materials/000001.input",
                    "matches_current": inst == target,
                    "source_files": len(source),
                    "seed": req["seed"],
                    "args": req["public_args"],
                    "loads": [a["demand"] for a in inst["nodes"]]
                    if key == "cv"
                    else [
                        sum(x["quantity"] for x in a["spu_list"])
                        for a in inst["orders"]
                    ],
                    "objective": checker["recomputed_objective"],
                }
            )
        seen = cap["tool_results"]
        action = trace.get("response") or {}
        if action.get("action") == "write_research" and action.get("kind") == "note":
            result["notes"].append(
                {"turn": i, "links": action.get("evidence_refs", [])}
            )
        if action.get("action") == "conclude_research":
            result["conclusions"].append(i)
    require(
        len(result["measurements"])
        == disp["costs"]["started_subjects"]
        == disp["costs"]["started_checkers"],
        "missing starts",
    )
    return result


def reconcile():
    terminal = read(EXEC / "batch-terminal.json")
    require(
        terminal["started"] == 6 and terminal["stop_reason"] is None,
        "expect closed study",
    )
    slots = {}
    for row, disp in zip(
        read(ROOT / "run-plan.json")["sequential_runs"],
        read(EXEC / "results.json")["dispositions"],
        strict=True,
    ):
        require(row["run_ref"] == disp["run_ref"], "allocation")
        slots[row["run_ref"]] = inspect(row, disp)
    return slots


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    result = reconcile()
    out = PRIVATE / "postrun-scope.json"
    if args.check:
        require(result == read(out), "attribution differs")
    else:
        save(out, result)
    for name, row in result.items():
        print(
            name,
            sum(item["matches_current"] for item in row["measurements"]),
            len(row["measurements"]),
            row["problems"],
        )
