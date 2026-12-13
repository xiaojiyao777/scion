"""Offline source audit of the four imported H sessions in the closed transfer study."""

import argparse
import base64
import json
import os
from collections import defaultdict
from pathlib import Path

from scion.observation.continuity import relative, validate_entry

BASE = Path("/home/clawd/research/scion-experiments")
STUDY = BASE / "v05-p6-transfer-sol62-20261213"
REPORT = BASE / "v05-p6-continuation-sol62-20261213/private/source/origins.json"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def raw(root, ref):
    path = root / ref
    require(relative(ref) and path.resolve() == path and path.is_file(), "unsafe or missing file")
    return path.read_bytes()


def read(root, ref):
    return json.loads(raw(root, ref))


def origin(row):
    return row.get("origin_scope", ""), row.get("origin_ref", row["ref"])


class Catalog:
    """Only H-visible rows and their authorized public bodies. No operator originals."""

    def __init__(self, rows, fetch):
        self.rows = {}
        self.by_origin = {}
        self.fetch = fetch
        for row in rows:
            validate_entry(row)
            require(row["ref"] not in self.rows, "duplicate visible ref")
            require(origin(row) not in self.by_origin, "ambiguous scoped ref")
            self.rows[row["ref"]] = row
            self.by_origin[origin(row)] = row
            scope, name = origin(row)
            if scope:
                require(
                    {"scope": scope, "ref": name} in row.get("reference_origins", []),
                    "origin mismatch",
                )
            else:
                require(
                    not row["ref"].startswith("continuity/") and name == row["ref"], "missing scope"
                )

    def body(self, ref):
        row = self.rows[ref]
        require(
            row.get("availability", "available") == "available"
            and not row.get("missing_dependencies"),
            "unavailable",
        )
        data = self.fetch(ref)
        require(len(data) == row["bytes"], "length mismatch")
        return data

    def resolve(self, observation):
        row = self.rows[observation]
        scope, name = origin(row)
        pub = json.loads(self.body(observation))
        require(row["kind"] == "observation" and pub["ref"] == name, "wrong observation")
        require(
            pub["mode"] == "subject_run"
            and pub["execution"] == "completed"
            and pub["capture"] == "complete"
            and pub["data"] == "valid",
            "incomplete measurement",
        )
        prefix = name.removesuffix("public.json")
        require(
            name == prefix + "public.json" and pub["request_ref"] == prefix + "public_request.json",
            "wrong request",
        )
        condition = dict(pub["source_condition"])
        if scope:
            condition["source_ref"] = scope.split("/")[0] + "/" + condition["source_ref"]
        require(condition == row["source_condition"], "wrong source")
        deps = row.get("dependencies", [])
        for d in deps:
            require(
                d in self.rows and self.rows[d].get("availability", "available") == "available",
                "missing dependency",
            )

        def select(ref, kind):
            item = self.by_origin.get((scope, ref))
            require(
                item is not None and item["ref"] in deps and item["kind"] == kind,
                "missing scoped dependency",
            )
            if kind != "input":
                require(item["source_condition"] == condition, "wrong source")
            return item["ref"]

        request = select(pub["request_ref"], "request")
        req = json.loads(self.body(request))
        require(
            req["mode"] == pub["mode"] and req["source_role"] == condition["role"], "wrong role"
        )
        refs = {
            "observation": observation,
            "request": request,
            "input": select(req["input_ref"], "input"),
        }
        for kind in ("subject", "checker"):
            path = prefix + kind + ".result"
            require(path in pub["output_refs"], "missing output")
            refs[kind] = select(path, "output")
        data = {key: json.loads(self.body(ref)) for key, ref in refs.items()}
        require(
            data["subject"]["outcome"] == "returned"
            and data["checker"]["feasibility"] == data["checker"]["consistency"] == "pass",
            "unsuccessful result",
        )
        return refs, data


def verify_originals(catalog, old):
    """Check all projected files of the original H, including the old local input."""
    corpus = old / "continuity"
    closed = {e["ref"]: e for e in read(corpus, "index.json")["entries"]}
    links = {}
    for ref, row in catalog.rows.items():
        scope, name = origin(row)
        if not scope.startswith("import-"):
            continue
        edge = row["reference_origins"][-1]
        src = closed[edge["ref"]]
        prefix = edge["scope"] + "/"
        require(
            scope == prefix + src["origin_scope"] and name == src["origin_ref"],
            "wrong origin version",
        )
        source = src["source_condition"]
        if source:
            source = {**source, "source_ref": prefix + source["source_ref"]}
        require(row["source_condition"] == source, "wrong imported source")
        require(
            all(
                row[k] == src[k]
                for k in ("branch", "phase", "session", "kind", "bytes", "availability")
            ),
            "version mismatch",
        )
        require(edge["ref"] not in links, "duplicate projection")
        links[edge["ref"]] = ref
        body = catalog.body(ref)
        require(body == raw(corpus, edge["ref"]), "changed projection bytes")
        if row["session"] == 1:
            require(body == raw(old, name), "changed original bytes")
    require(set(links) == set(closed), "incomplete import")
    for key, ref in links.items():
        require(
            [links[k] for k in closed[key]["dependencies"]] == catalog.rows[ref]["dependencies"],
            "remapped dependency",
        )
    return len(links)


def verify_run(root, data):
    """Operator-side check of the recorded solver and checker invocation, never fed to H."""
    directory = root / Path(data["observation"]["ref"]).parent
    run = read(directory, "input/request.json")
    check = read(directory, "checker_input/request.json")
    rec = read(directory, "record.json")
    for field, path in (
        ("checker", "checker.result"),
        ("subject", "subject.result"),
        ("observation", "public.json"),
        ("request", "public_request.json"),
    ):
        require(data[field] == read(directory, path), "different " + field)
    require(
        run["instance"]
        == check["instance"]
        == data["input"]
        == read(directory, "input/instance.json"),
        "different input",
    )
    require(
        run["seed"] == data["request"]["seed"]
        and run["public_args"] == data["request"]["public_args"],
        "different configuration",
    )
    require(check["solution"] == data["subject"]["solution"], "different solution")
    require(
        all(
            rec[k] == data["observation"][k]
            for k in ("mode", "execution", "capture", "data", "source_condition")
        ),
        "different record",
    )
    require(
        all(
            rec["usage"][k]["started"] and rec["usage"][k]["returncode"] == 0
            for k in ("subject", "checker")
        ),
        "execution failed",
    )


def delivered(ranges, total):
    """Earliest T with contiguous coverage from byte zero. A suffix alone is insufficient."""
    intervals = []
    for tag, a, b in ranges:
        intervals.append((a, b))
        end = 0
        for start, stop in sorted(intervals):
            if start > end:
                break
            end = max(end, stop)
        if total and end == total:
            return tag
    return None


def prompt_history(public, traces):
    receipts = defaultdict(list)
    seen = {}
    tools = []
    analyses = []
    for i, path in enumerate(traces, 1):
        trace = json.loads(path.read_bytes())
        ctx = trace["structured_context"]
        pub = ctx["public_observation"]
        require(
            trace["ok"] and ctx["hypothesis_research"]["turn_index"] == i - 1, "unexpected session"
        )
        require(pub["materials_enabled"] and pub["phase"] == "hypothesis", "not material-enabled H")
        for key in ("public_observation", "research_material_index"):
            compact = json.dumps(ctx[key], separators=(",", ":"))
            require('"' + key + '":' + compact in trace["user_prompt"], "not in prompt")
        catalog = Catalog(ctx["research_material_index"], lambda ref: raw(public, ref))
        require(all(catalog.rows.get(k) == v for k, v in seen.items()), "row drift")
        seen = catalog.rows
        tag = f"T{i:03d}"
        fresh = pub["tool_results"]
        require(fresh[: len(tools)] == tools, "unexpected history")
        for item in fresh[len(tools) :]:
            if not item["ok"]:
                continue
            ref = item["ref"]
            if item["action"] == "read_research":
                a, b = item["offset"], item["next_offset"]
                body = catalog.body(ref)
                require(
                    0 <= a <= b <= len(body) == item["total_bytes"]
                    and item["encoding"] == "base64",
                    "bad range",
                )
                require(
                    base64.b64decode(item["data"], validate=True) == body[a:b], "readback mismatch"
                )
                receipts[ref].append([tag, a, b])
            if item["action"] == "observe":
                reported = {k: v for k, v in item.items() if k not in ("action", "ok")}
                require(reported == json.loads(catalog.body(ref)), "observation mismatch")
                if item["mode"] == "analysis":
                    analyses.append((tag, reported))
        tools = fresh
    return catalog, receipts, analyses


def corroborates(pair, script, output, refs, old):
    """Narrow checks of the actual retained scripts and output. Never execute a script."""
    if not output:
        return False
    subject, checker = old["subject"], old["checker"]
    if pair == "cv1":
        # Several emit() calls produced adjacent JSON values.
        records = {}
        while output.strip():
            value, end = json.JSONDecoder().raw_decode(output.lstrip())
            records[value["ref"]] = value
            output = output.lstrip()[end:]
        result = records.get(refs["subject"], {})
        return (
            "for ref, v in files.items()" in script
            and result.get("routes") == subject["solution"]["routes"]
            and result.get("neutral_accepted_moves")
            == subject["diagnostics"]["solver_algorithm_neutral_accepted_moves"]
            and records.get(refs["checker"], {}).get("record") == checker
        )
    if pair == "cv2":
        prior = json.loads(output).get("prior", {})
        return (
            f"old=load('{refs['subject']}')" in script
            and f"b=solve(x,old,load('{refs['checker']}'))" in script
            and prior.get("routes") == subject["solution"]["routes"]
            and prior.get("checker") == checker
        )
    if pair == "wh2":
        result = json.loads(output)
        vehicles = subject["solution"]["vehicles"].values()
        return (
            "for ref, x in read_request()['instance'].items()" in script
            and result.get(refs["subject"], {}).get("loads")
            == sorted([v["vehicle_type"], sorted(v["order_ids"])] for v in vehicles)
            and result.get(refs["checker"], {}).get("recomputed_objective")
            == checker["recomputed_objective"]
            and result.get(refs["request"], {}).get("input_ref") == old["request"]["input_ref"]
        )
    return False


def analyses_with_prior(public, pair, catalog, receipts, analyses, refs, old):
    for tag, pub in analyses:
        request = json.loads(catalog.body(pub["request_ref"]))
        chosen = request["input_refs"]
        previous = [ref for ref in chosen if origin(catalog.rows[ref])[0].startswith("import-")]
        if not previous:
            continue
        folder = public / Path(pub["ref"]).parent
        bound = read(folder, "input/request.json")["instance"]
        require(set(bound) == set(chosen), "different analysis arguments")
        for ref, v in bound.items():
            require(
                v["encoding"] == "base64"
                and base64.b64decode(v["data"], validate=True) == catalog.body(ref),
                "different analysis bytes",
            )
        script = catalog.body(request["script_ref"])
        require(script == raw(folder, "input/analysis.py"), "different analysis code")
        result = folder.name + "/analysis.result"
        require(result in pub["output_refs"], "analysis output missing")
        data = catalog.body(result)
        arrived = delivered(receipts[result], len(data))
        completed = pub["execution"] == "completed" and pub["capture"] == "complete"
        used = (
            completed
            and {refs["subject"], refs["checker"]} <= set(previous)
            and corroborates(pair, script.decode(), data.decode(), refs, old)
        )
        yield {
            "feedback_at": tag,
            "result_ref": result,
            "prior_args": [origin(catalog.rows[r])[1] for r in previous],
            "execution": pub["execution"],
            "capture": pub["capture"],
            "read_complete_at": arrived,
            "prior_solution_and_check_in_delivered_analysis": bool(
                used and arrived and tag < arrived
            ),
        }


def audit_slot(row, disposition):
    slot = row["run_ref"]
    pair = row["pair"]
    campaign = STUDY / "runs" / slot
    public = campaign / "public_research"
    old = STUDY / "prior" / pair / "public_research"
    argv = row["argv"]
    require(
        argv[argv.index("--research-materials") + 1] == str(old / "continuity"), "wrong old library"
    )
    require(
        disposition["terminal_reason"] == "research_concluded" and disposition["run_ref"] == slot,
        "unexpected disposition",
    )
    traces = sorted((campaign / "llm_traces").glob("*.json"))
    require([str(f) for f in traces] == disposition["trace_refs"], "missing trace")
    catalog, receipts, analyses = prompt_history(public, traces)
    runs = []
    for ref, entry in catalog.rows.items():
        if (
            entry["kind"] == "observation"
            and json.loads(catalog.body(ref))["mode"] == "subject_run"
        ):
            refs, data = catalog.resolve(ref)
            imported = origin(entry)[0].startswith("import-")
            runs.append((imported, refs, data))
    (prior,) = [(refs, data) for imported, refs, data in runs if imported]
    refs, original = prior
    # Access operator-only artifacts only after resolving against the H-visible corpus.
    imported_count = verify_originals(catalog, old)
    measures = []
    for imported, paths, data in runs:
        verify_run(old if imported else public, data)
        measures.append(
            {
                "imported": imported,
                "refs": paths,
                "complete_direct_read_at": {
                    k: delivered(receipts[r], catalog.rows[r]["bytes"]) for k, r in paths.items()
                },
                "same_bytes_as_prior": {
                    k: catalog.body(r) == catalog.body(refs[k]) for k, r in paths.items()
                },
                "same_instance_as_prior": data["input"] == original["input"],
                "objective": data["checker"]["recomputed_objective"],
            }
        )
    prior_reads = {
        origin(catalog.rows[r])[1]: spans
        for r, spans in receipts.items()
        if spans and origin(catalog.rows[r])[0].startswith("import-")
    }
    reports = list(analyses_with_prior(public, pair, catalog, receipts, analyses, refs, original))
    return {
        "slot": slot,
        "pair": pair,
        "prompts": len(traces),
        "verified_import_files": imported_count,
        "prior_read_ranges": prior_reads,
        "analyses_with_prior": reports,
        "prior_input_read": bool(receipts[refs["input"]]),
        "prior_input_in_analysis": any(
            original["request"]["input_ref"] in a["prior_args"] for a in reports
        ),
        "prior_input_in_local_subject": any(
            not x["imported"] and x["refs"]["input"] == refs["input"] for x in measures
        ),
        "measurements": measures,
    }


def audit():
    execution = STUDY / "operator/execution"
    plan = read(STUDY, "run-plan.json")["sequential_runs"]
    rows = read(execution, "results.json")["dispositions"]
    require(
        read(execution, "batch-terminal.json")["started"] == len(rows) == len(plan) == 8,
        "batch mismatch",
    )
    result = [
        audit_slot(row, disp) for row, disp in zip(plan, rows, strict=True) if row["imported"]
    ]
    require(len(result) == 4, "missing imported slot")
    return {
        "study": STUDY.name,
        "scope": "Imported H only. Availability, direct delivery, and narrow analysis-output evidence are separate. No inference of interpretation or causation.",
        "rows": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    report = audit()
    if args.check:
        require(report == json.loads(REPORT.read_bytes()), "replay differs")
    else:
        with REPORT.open("x") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    print(f"Checked {len(report['rows'])} imported sessions.")
