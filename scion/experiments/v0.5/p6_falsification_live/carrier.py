"""One conditional batch. Reuse the audited isolated operator, supervision and settlement."""

import json
import os
import re
import signal
import sys
import time
from collections import Counter
from pathlib import Path

import custody
import execution as native
import launch
import pair
import retention
from launch import now, publish
from scion.observation.config import load_public_research
from stop_policy import CEILING, SLOTS, check_argv, check_plan, no_run, settle, tally
from study import CHECK, HERE, PYTHON, ROOT, plan, prepare, require, save
from supervisor import enable_batch_reaper
from tools.p6_loop_evidence import read, same

UNAVAILABLE = "no_eligible_publication"


def allocation(root, row):
    require(
        same(row, plan(root)["sequential_runs"][row["sequence"] - 1]),
        "assignment drift",
    )
    opts = check_argv(row["argv"])
    p = row["problem"]
    tree = custody.child(root, f"fixtures/{row['pair'][:2]}/{row['role']}/tree")
    out = custody.child(root, "runs/" + row["run_ref"])
    imported = (
        custody.child(root, "operator/pairs/" + row["run_ref"])
        if row["imported"]
        else None
    )
    require(
        str(tree) == row["initial_tree_ref"] == opts["--source-tree"]
        and str(out) == row["campaign_dir"] == opts["--campaign-dir"]
        and opts.get("--research-materials")
        == row["previous_library"]
        == (str(imported) if imported else None)
        and opts["--public-research"] == str(root / f"inputs/{row['arm']}.json"),
        "path drift",
    )
    return custody.Plan(
        root,
        tree,
        out,
        root / "inputs" / p,
        "cvrp" if p == "cvrp" else "warehouse_delivery",
        "p6",
        5,
        imported=imported,
    )


def config(root, row):
    cfg = load_public_research(root / f"inputs/{row['arm']}.json")
    require(
        cfg.matched_observations
        and cfg.public_abandon_note
        and cfg.counterevidence_guidance is (row["arm"] == "guide"),
        "wrong options",
    )
    return cfg.recorded_options()


def selected(row, authors):
    require(row["imported"] and len(row["authors"]) == 2, "not a reserved pair")
    require(all(ref in authors for ref in row["authors"]), "missing author")
    return next((ref for ref in row["authors"] if authors[ref]["eligible"]), None)


def author(root, ref):
    return custody.child(root, "runs/" + ref)


def verify_slot(root, row, record, evidence, metrics, *, capture):
    p = allocation(root, row)
    p.disposition = record
    target = Path(row["operator_source_retention_root"])
    require(
        target == root / "operator/source-retention" / row["run_ref"], "retention path"
    )
    report = {
        "copies": {},
        "issues": [],
        "p4_trees": 0,
        "visible_turns": {"hypothesis": 0, "code": 0},
        "p7_admission": False,
    }
    if capture:
        retention._capture(p, target, report)
    else:
        for folder in ("champions", "candidate_workspaces", "workspaces"):
            for source in sorted((p.output / folder).glob("*")):
                rel = str(source.relative_to(p.output))
                before = retention._tree(source)
                require(retention._tree(target / rel) == before, "changed copy")
                report["copies"][rel] = len(before)
    retention._sources(p, metrics, report)
    # Same native account checks, with this batch's combined options checked separately.
    cfg = config(root, row)
    out = p.output
    require(
        not evidence["issues"]
        and evidence["terminal_projection_matches"]
        and evidence["trace_budget_matches"]
        and record["run_ref"] == row["run_ref"]
        and evidence["original_status"] == str(out / "status.json")
        and record["terminal_ref"]
        == evidence["original_summary"]
        == str(out / "campaign_summary.json")
        and record["trace_refs"]
        == list(map(str, sorted((out / "llm_traces").glob("*.json"))))
        and same(
            [
                custody.read(custody.child(out / "metrics", name))
                for name in evidence["metric_refs"]
            ],
            metrics,
        )
        and evidence["verification_diagnostic_refs"]
        == list(map(str, sorted((out / "metrics").glob("v8_failure_*.json"))))
        and same(
            read(out, "research_input.json"),
            {"current_question": row["question"], "observations": []},
        )
        and same(
            read(out, "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
        and same(
            read(out, "code_research_limits.json"), read(root, "inputs/limits.json")
        )
        and same(read(out, "public_research/configuration.json"), cfg),
        "account or options drift",
    )
    native._visibility(p, row, cfg, report)
    retention._isolation(p, report)
    if not row["imported"]:
        report["publication"] = pair.select(out)
    else:
        ref = read(root, "operator/selection.json")["chosen"][row["pair"]]
        require(ref in row["authors"], "wrong source")
        report["reception"] = pair.verify_import(
            author(root, ref), p.imported, out, visible=row["visible"]
        )
    return report


def retain(root, row, record, evidence, metrics):
    try:
        return verify_slot(
            root, row, record, evidence, metrics, capture=True
        ), record.get("batch_stop")
    except Exception as exc:  # noqa: BLE001 - stop on any unknown evidence gap
        import traceback

        return {
            "issues": ["retention"],
            "error": type(exc).__name__,
            "frames": [
                (Path(x.filename).name, x.lineno, x.name)
                for x in traceback.extract_tb(exc.__traceback__)
            ],
        }, "retention_failure"


def selection(root, rows):
    authors = {}
    chosen = {}
    for row in rows:
        if row["imported"]:
            chosen[row["pair"]] = selected(row, authors)
        else:
            ref = row["run_ref"]
            item = read(root, f"operator/execution/{row['sequence']:02}.json")
            original = pair.select(author(root, ref))
            require(same(original, item["retention"]["publication"]), "author drift")
            authors[ref] = original
    return {"authors": authors, "chosen": chosen}


def valid_record(record):
    if record["disposition"] == "not_run":
        return True
    for k, cap in settle.LIMITS.items():
        cost = record["costs"].get(k)
        if cost is None and k in ("research_wall_seconds", "research_cpu_seconds"):
            continue
        valid = settle.duration if k.endswith("_seconds") else settle.count
        if not valid(cost) or cost > cap:
            return False
    return (
        record["disposition"] in settle.NORMAL
        and not record["batch_stop"]
        and record["evidence_status"] == "usable"
        and record[settle.BOUND] == record["costs"]["physical_calls"]
        and record[settle.STAGES] == record["costs"]["formal_evaluated_rounds"]
    )


def terminal(rows, records, probe, elapsed, stop):
    """Keep the full roster and all native costs. Never count skipped pairs as started."""
    require(
        [r["run_ref"] for r in records] == [r["run_ref"] for r in rows], "lost position"
    )
    absent = []
    for row, item in zip(rows, records, strict=True):
        if item["disposition"] == "not_run" and item["terminal_reason"] == UNAVAILABLE:
            require(
                row["imported"] and same(item, no_run(row, UNAVAILABLE)),
                "bad conditional skip",
            )
            absent.append(row["run_ref"])
    result = tally(records, probe, elapsed, stop)
    result.update(execution_stop=stop, no_eligible_publication=absent)
    # Native accounting assumes all 16 positions mandatory and a contiguous prefix.
    # This additional field describes execution against the predeclared eligibility rule.
    result["conditional_schedule_complete"] = bool(
        stop is None
        and elapsed < CEILING["outer_wall_seconds"]
        and result["probe"]["success"]
        and result["started"] + len(absent) == SLOTS
        and result["generation_upper_bound"] <= CEILING["physical_calls"] + 1
        and result["formal_stage_upper_bound"] <= SLOTS
        and (absent or result["status"] == "complete")
        and all(valid_record(r) for r in records)
        and all(
            (rows[i]["run_ref"] in absent) == (rows[i + 1]["run_ref"] in absent)
            for i in range(8, 16, 2)
        )
    )
    return result


class Batch(native.Batch):
    def __init__(self, root, key):
        self.root = root
        schedule = read(root, "run-plan.json")
        check_plan(schedule)
        require(same(schedule, plan(root)), "allocation drift")
        self.rows = schedule["sequential_runs"]
        self.key = key
        self.originals = native.Originals(root)
        self.originals.program.update(
            {
                p: custody.raw(p)
                for p in HERE.rglob("*")
                if p.suffix in (".py", ".md", ".sh")
            }
        )
        self.retain = retain
        self.op = root / "operator"
        self.logs = self.op / "execution"
        self.records = []
        self.libraries = {}
        self.probe = self.stop = self.signal = self.deadline = None
        self.active = self.error = self.before = None
        self.facts = None
        self.first_import = {}
        self.chosen = None

    def library_intact(self, row):
        if not row["imported"]:
            return True
        require(same(self.facts, read(self.op, "selection.json")), "selection drift")
        campaign = author(self.root, self.chosen[row["pair"]])
        first = self.first_import.get(row["pair"])
        if first and first != row:
            pair.verify(
                campaign, Path(first["previous_library"]), visible=first["visible"]
            )
        pair.verify(campaign, Path(row["previous_library"]), visible=row["visible"])
        return True

    def reserve(self, row):
        if self.chosen is None:
            facts = selection(self.root, self.rows)
            save(self.op / "selection.json", facts)
            self.facts = facts
            self.chosen = facts["chosen"]
        require(same(self.facts, read(self.op, "selection.json")), "selection drift")
        ref = self.chosen[row["pair"]]
        if ref is None:
            self.records.append(no_run(row, UNAVAILABLE))
            self.progress()
            return False
        if self.poll("slot"):
            return False
        campaign = author(self.root, ref)
        self.first_import.setdefault(row["pair"], row)
        pair.prepare(campaign, Path(row["previous_library"]), visible=row["visible"])
        return True

    def run(self):
        require(
            not (self.root / "runs").exists() and not (self.root / "runs").is_symlink(),
            "already used",
        )
        self.op.mkdir(mode=0o700)
        self.logs.mkdir()
        self.before = time.monotonic()
        self.deadline = self.before + CEILING["outer_wall_seconds"]
        try:
            save(
                self.logs / "start.json",
                {
                    **self.status(),
                    "pid": os.getpid(),
                    "start_monotonic": self.before,
                    "deadline_monotonic": self.deadline,
                    "slots": [r["run_ref"] for r in self.rows],
                },
            )
            for path, body in self.originals.program.items():
                save(self.op / "program" / path.relative_to(HERE.parent), body)
            self.progress()
            for mode in ("route", "probe"):
                if self.poll("prelaunch"):
                    break
                if not self.originals.check():
                    self.halt("allocation_or_source_drift")
                    break
                self.supply(mode)
            for row in self.rows:
                if self.poll():
                    break
                if not self.originals.check():
                    self.halt("allocation_or_source_drift")
                    break
                if row["imported"] and not self.reserve(row):
                    continue
                if not self.admit(row):
                    break
                self.slot(row)
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - account for entire unstarted suffix
            self.error = type(exc).__name__
            self.halt(
                "operator_interrupt"
                if isinstance(exc, KeyboardInterrupt)
                else "executor_failure"
            )
            if isinstance(self, Exercise):
                import traceback

                traceback.print_exc()
        self.poll()
        records = self.records + [
            no_run(r, self.stop) for r in self.rows[len(self.records) :]
        ]
        publish(self.logs / "results.json", {"dispositions": records})
        self.poll()
        end = terminal(
            self.rows, records, self.probe, time.monotonic() - self.before, self.stop
        )
        end.update(finished_utc=now(), signal=self.signal, error_type=self.error)
        publish(self.logs / "batch-terminal.json", end)
        return end


class Exercise(Batch):
    supply = native.Exercise.supply

    def command(self, row):
        require(self.root.parent == CHECK and self.key == "offline", "offline only")
        _, env = super().command(row)
        env["SCION_BASE_URL"] = "http://127.0.0.1:1"
        args = [PYTHON, "-B", str(HERE / "rehearse.py"), self.root.name, row["run_ref"]]
        if row["sequence"] <= 2:
            args.append("--formal")
        return args, env


def status(root):
    log = root / "operator/execution"
    if not (log / "batch-terminal.json").exists():
        return native.snapshot(root)
    end = read(log, "batch-terminal.json")
    records = read(log, "results.json")["dispositions"]
    require(
        Counter(r["disposition"] for r in records) == end["dispositions"]
        and len(records) == SLOTS,
        "wrong dispositions",
    )
    return {
        k: end[k]
        for k in (
            "status",
            "stop_reason",
            "execution_stop",
            "conditional_schedule_complete",
            "no_eligible_publication",
            "started",
            "dispositions",
            "generation_upper_bound",
            "finished_utc",
        )
    }


def execute(args):
    require(sys.executable == PYTHON and __debug__, "interpreter")
    if args == ["--status"]:
        print(json.dumps(status(ROOT), indent=2))
        return 0
    if args == ["--run"]:
        from preflight import check_preparation

        check_preparation()
        root = ROOT
        launcher = Batch
    else:
        require(
            len(args) == 2
            and args[0] == "--rehearse"
            and re.fullmatch("carrier[0-9]+", args[1]),
            "invalid invocation",
        )
        root = CHECK / args[1]
        prepare(root)
        save(
            root / "scripted.json",
            {"real_requests": 0, "synthetic_probe_and_replies": True},
        )
        launcher = Exercise
    enable_batch_reaper()
    batch = launcher(root, launch.credential() if launcher is Batch else "offline")
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, batch.interrupt)
    end = batch.run()
    print(json.dumps(status(root), indent=2))
    return 0 if end["conditional_schedule_complete"] else 1


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(execute(sys.argv[1:]))
    except Exception as exc:
        if sys.argv[1:] == ["--run"]:
            print("Launch failed", type(exc).__name__)
            raise SystemExit(2) from None
        raise
