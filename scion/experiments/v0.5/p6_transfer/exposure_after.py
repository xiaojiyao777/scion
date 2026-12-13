"""Post-terminal public input inventory for this diagnostic only, evaluator side.

Run with PYTHONPATH=scion:. and -B. --self-test uses the eight offline fixtures.
Neither frozen results nor the preflight inventory are altered.
"""

import argparse
import os
from collections import Counter, defaultdict

import exposure
import study
from exposure import require

ROOT = study.ROOT
EXEC = ROOT / "operator/execution"


class Inventory:
    def __init__(self):
        panel = exposure.sealed_reader().evaluator()
        self.parser = panel.normalize_module()
        self.keys = lambda value: panel.keys(value, self.parser)
        self.known = {
            self.keys(case[role])[-1]: f"{case['id']}.{role}"
            for case in study.cases().values()
            for role in ("prior", "current")
        }
        require(len(self.known) == 8, "Unexpected preset inventory")
        self.additional = {}
        self.overlap = defaultdict(set)
        groups = {"formal": exposure.formal_paths()}
        for problem in study.FIXTURES:
            groups.update(exposure.panel_paths(panel, problem))
        self.reference = {}
        for name, paths in groups.items():
            require(all(len(self.parser.file_cases(p)) == 1 for p in paths), "Unknown reference")
            self.reference[name] = (
                paths,
                {p.read_bytes() for p in paths},
                panel.keys_for_paths(paths, self.parser),
            )

    def lookup(self, path, script=False):
        values = self.parser.file_cases(path)
        if script:
            values = (*values, *self.parser.literal_source_cases(path))
        names, keys = set(), set()
        for value in values:
            labels = self.keys(value)
            if not labels:
                continue
            keys.update(labels)
            key = labels[-1]
            name = self.known.get(key)
            if name is None:
                name = self.additional.setdefault(key, f"extra-{len(self.additional) + 1:03d}")
            names.add(name)
        blob = path.read_bytes()
        for scope, (paths, data, normalized) in self.reference.items():
            if path in paths or blob in data or normalized.intersection(keys):
                self.overlap[scope].add(str(path.relative_to(ROOT)))
        return sorted(names)


def collect(inventory, public, row, costs=None):
    """Count content once per physical file, and subject starts independently."""
    counts = Counter()
    issues = []
    files = {}
    inputs, subjects = [], []
    by_source = defaultdict(set)

    def inspect(path, kind, source):
        require(path.is_relative_to(public) and path.resolve() == path, "Unsafe reference")
        ref = str(path.relative_to(public))
        if not path.is_file():
            issues.append(["missing", ref])
            return []
        if ref not in files:
            names = inventory.lookup(path, script=kind == "script")
            files[ref] = names
            if names:
                counts["case_bearing_files"] += 1
            if kind == "input" and not names:
                issues.append(["unsupported_input", ref])
            if kind == "script":
                counts["scripts_with_literals" if names else "scripts_without_literals"] += 1
        names = files[ref]
        by_source[source].update(names)
        return names

    indices = sorted(public.glob("session-*-index.json"))
    if not indices:
        issues.append(["no_session_index", "."])
    closing = public / "continuity/index.json"
    if closing.is_file():
        indices.append(closing)
    for path in indices:
        counts["material_indices"] += 1
        for entry in study.read(path)["entries"]:
            if entry.get("availability", "available") != "available":
                counts["unavailable_entries"] += 1
                continue
            source = (
                "import"
                if (entry.get("origin_scope") or "").startswith("import-")
                else "local_index"
            )
            kind = entry["kind"]
            if kind == "source" and entry.get("source_path", "").endswith(".py"):
                kind = "script"
            names = inspect(path.parent / entry["ref"], kind, source)
            if (
                kind == "input"
                and source == "import"
                and (not row["imported"] or names != [row["pair"] + ".prior"])
            ):
                issues.append(["unexpected_import", entry["ref"]])
    # Local material writes are distinct from continuity copies and prompt repetitions.
    for path in sorted((public / "materials").glob("*")):
        kind = path.suffix[1:]
        names = inspect(path, kind, "local_material")
        if kind == "input":
            inputs.append({"file": path.name, "cases": names})

    if not inputs or inputs[0]["cases"] != [row["pair"] + ".current"]:
        issues.append(["missing_current_fixture", "."])
    if row["imported"] and row["pair"] + ".prior" not in by_source["import"]:
        issues.append(["missing_prior_input", "."])
    for folder in sorted(public.glob("observation-*")):
        if not (folder / "record.json").is_file():
            issues.append(["no_record", folder.name])
            continue
        record = study.read(folder / "record.json")
        request = study.read(folder / "public_request.json")
        counts["observation_records"] += 1
        usage = record["usage"]
        started = {
            mode
            for mode in ("subject", "checker", "analysis")
            if (usage.get(mode) or {}).get("started") is True
        }
        counts.update(sorted(started))
        if "subject" in started:
            path = folder / "input/instance.json"
            names = inspect(path, "input", "subject")
            subjects.append(
                {
                    "observation": folder.name,
                    "cases": names,
                    "checker_started": "checker" in started,
                }
            )
            source = public / request["input_ref"]
            inspect(source, "input", "subject_ref")
            if path.is_file():
                actual = study.read(path)
                request_path = folder / "input/request.json"
                if (
                    not source.is_file()
                    or not request_path.is_file()
                    or actual != study.read(request_path)["instance"]
                    or actual != study.read(source)
                ):
                    issues.append(["subject_binding", folder.name])
                check_path = folder / "checker_input/request.json"
                if "checker" in started and (
                    not check_path.is_file() or actual != study.read(check_path)["instance"]
                ):
                    issues.append(["checker_binding", folder.name])
        if "analysis" in started:
            inspect(folder / "input/analysis.py", "script", "analysis_literal")
            for ref in request["input_refs"]:
                inspect(public / ref, "input_ref", "analysis_argument")
        for ref in study.read(folder / "public.json")["output_refs"]:
            inspect(public / ref, "output", "public_output")

    if costs is not None:
        for mode, key in (
            ("subject", "started_subjects"),
            ("checker", "started_checkers"),
            ("analysis", "started_analyses"),
        ):
            if costs.get(key) != counts[mode]:
                issues.append(["counter_mismatch", key])
    counts["files_checked"] = len(files)
    return {
        "counts": counts,
        "issues": issues,
        "local_inputs": inputs,
        "subjects": subjects,
        "observed_by_source": {kind: sorted(values) for kind, values in by_source.items()},
        "case_refs": {name: refs for name, refs in files.items() if refs},
    }


def summarize(rows, inventory):
    started = [r for r in rows if r["disposition"] != "not_run"]
    unit_counts = sum((row["counts"] for row in started), Counter())
    groups = {}
    for field in ("local_inputs", "subjects"):
        events = [event for row in started for event in row[field]]
        names = Counter(name for event in events for name in event["cases"])
        groups[field] = {
            "events": len(events),
            "unrecognized": sum(not e["cases"] for e in events),
            "distinct_recognized": len(names),
            "occurrences": names,
            "repeated_recognized_occurrences": sum(names.values()) - len(names),
            "within_slot_repeats": sum(
                len(seq) - len(set(seq))
                for row in started
                for seq in [[n for e in row[field] for n in e["cases"]]]
            ),
        }
    return {
        "counts": unit_counts,
        "recognized": groups,
        "additional_normalized_cases": len(inventory.additional),
        "issue_count": sum(len(r["issues"]) for r in started),
        "matches_by_reference": {
            scope: sorted(inventory.overlap[scope]) for scope in inventory.reference
        },
        "reference_path_counts": {
            scope: len(value[0]) for scope, value in inventory.reference.items()
        },
        "rows": rows,
        "unknown_historical_endpoints": 268,
        "p7_independence": "unverified",
        "limits": "Only staged public indices, retained local materials, public observation files and recognized structured or static literal cases. An indexed item need not have been read or used. A repeated normalized case may involve changed args, seed, order or independent replication. Script literals need not have executed. Dynamic derivation, arbitrary encodings, malformed fragments and semantic aliases remain outside this check.",
    }


def run(self_test):
    plan = study.read(ROOT / "run-plan.json")["sequential_runs"]
    if not self_test:
        require(
            (EXEC / "batch-terminal.json").is_file() and not (EXEC / "active-slot.json").exists(),
            "The diagnostic batch must have terminated first",
        )
        terminal = study.read(EXEC / "batch-terminal.json")
        dispositions = study.read(EXEC / "results.json")["dispositions"]
        require(
            Counter(r["disposition"] for r in dispositions) == terminal["dispositions"],
            "Disposition counts differ",
        )
    require(len(plan) == 8 and len({r["run_ref"] for r in plan}) == 8, "Incomplete plan")
    inventory = Inventory()
    rows = []
    for index, row in enumerate(plan):
        record = {"run_ref": row["run_ref"], "pair": row["pair"], "imported": row["imported"]}
        if self_test:
            side = "with" if row["imported"] else "empty"
            campaign = ROOT / "private/offline" / row["pair"] / side
            record["disposition"] = "scripted"
            costs = None
        else:
            result = dispositions[index]
            require(result["run_ref"] == row["run_ref"], "Disposition order differs")
            record["disposition"] = result["disposition"]
            campaign = ROOT / "runs" / row["run_ref"]
            require(str(campaign) == row["campaign_dir"], "Unexpected campaign path")
            if result["disposition"] == "not_run":
                require(not campaign.exists(), "Campaign on an unstarted row")
                rows.append(record)
                continue
            costs = result["costs"]
        public = campaign / "public_research"
        require(public.resolve() == public, "Redirected public directory")
        record.update(collect(inventory, public, row, costs))
        rows.append(record)
    report = summarize(rows, inventory)
    if self_test:
        require(
            not report["issue_count"]
            and not report["additional_normalized_cases"]
            and report["counts"]["subject"] == 8
            and report["counts"]["checker"] == 8
            and not any(report["matches_by_reference"].values()),
            "Fixture check failed",
        )
        for row in rows:
            require(
                row["subjects"][0]["cases"] == [row["pair"] + ".current"]
                and bool(row["observed_by_source"].get("import")) == row["imported"],
                "Role mismatch",
            )
    else:
        require(
            len(dispositions) == 8
            and terminal["started"] == sum(row["disposition"] != "not_run" for row in rows),
            "Incomplete dispositions",
        )
        report["stop_reason"] = terminal["stop_reason"]
    return report


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = run(args.self_test)
    target = exposure.OUTPUT / "postrun.json"
    if args.check:
        require(study.read(target) == data, "Postrun exposure inventory changed")
    elif not args.self_test:
        study.save(target, data)
    print(data["counts"], data["issue_count"], data["additional_normalized_cases"])
    require(not any(data["matches_by_reference"].values()), "Review case overlap")
