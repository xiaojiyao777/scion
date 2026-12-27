"""One-shot P6 inquiry carrier. The offline exercise never calls health or a provider."""

import json
import os
import re
import signal
import sys
import time
from collections import Counter
from pathlib import Path

import custody
import launch
import retention
from capture import Capture
from custody import child, raw, read, require
from inquiry_plan import CHECK, PYTHON, ROOT, plan, save
from launch import now, publish
from limits.replay import _predecessor
from scion.observation.config import load_public_research
from scion.observation.material_prompt import HEADER
from scion.observation.session import COUNTEREVIDENCE_GUIDE
from stop_policy import (
    BUDGET,
    CEILING,
    LIMITS_DIR,
    SLOTS,
    check_argv,
    check_plan,
    check_slot,
    no_run,
    storage_stop,
    tally,
)
from supervisor import enable_batch_reaper, supervise
from tools.p6_loop_evidence import handoff_copies, same, timeline

HERE = Path(__file__).resolve().parent


def allocation(root, row):
    """Bind I9 to one current input and the preassigned source of an import."""
    n = row["sequence"]
    rows = plan(root)["sequential_runs"]
    require(1 <= n <= SLOTS and same(row, rows[n - 1]))
    group = row["pair"]
    role = row["role"]
    problem = {"cv": "cvrp", "wh": "warehouse"}[group[:2]]
    require(row["problem"] == problem and row["condition"] == role)
    tree = child(root, f"fixtures/{group[:2]}/{role}/tree")
    output = child(root, f"runs/slot-{n:02}")
    config = child(root, f"inputs/{problem}")
    opts = check_argv(row["argv"])
    library = None
    if role == "current":
        (prior,) = [
            r for r in rows[: n - 1] if r["role"] == "prior" and r["pair"] == group
        ]
        library = child(root, f"runs/{prior['run_ref']}/public_research/continuity")
    else:
        require(role == "prior")
    require(row["imported"] is bool(library))
    require(
        row["previous_library"]
        == opts.get("--research-materials")
        == (str(library) if library else None)
    )
    require(row["initial_tree_ref"] == opts["--source-tree"] == str(tree))
    require(row["campaign_dir"] == opts["--campaign-dir"] == str(output))
    require(opts["--public-research"] == str(root / "inputs" / (row["arm"] + ".json")))
    return custody.Plan(
        root,
        tree,
        output,
        config,
        "cvrp" if problem == "cvrp" else "warehouse_delivery",
        "p6",
        5,
        imported=library,
    )


def _config(p, row):
    path = child(p.root / "inputs", row["arm"] + ".json")
    config = load_public_research(path)
    require(config.matched_observations is (row["arm"] == "match"))
    require(config.counterevidence_guidance is (row["arm"] == "guide"))
    require(config.public_abandon_note is (row["arm"] == "note"))
    return config.recorded_options()


def _account(p, row, evidence, metrics):
    out = p.output
    r = p.disposition
    require(
        not evidence["issues"]
        and evidence["terminal_projection_matches"] is True
        and evidence["trace_budget_matches"] is True
    )
    require(
        r["run_ref"] == row["run_ref"]
        and evidence["original_status"] == str(out / "status.json")
        and r["terminal_ref"]
        == evidence["original_summary"]
        == str(out / "campaign_summary.json")
    )
    require(
        r["trace_refs"] == list(map(str, sorted((out / "llm_traces").glob("*.json"))))
    )
    require(
        same(
            [read(child(out / "metrics", name)) for name in evidence["metric_refs"]],
            metrics,
        )
    )
    require(
        evidence["verification_diagnostic_refs"]
        == list(map(str, sorted((out / "metrics").glob("v8_failure_*.json"))))
    )
    require(
        same(
            read(out / "research_input.json"),
            {"current_question": row["question"], "observations": []},
        )
    )
    require(
        same(
            read(out / "investigation.json"),
            {"run_intent": "investigation", "formal_stage_limit": 1},
        )
    )
    require(
        same(
            read(out / "code_research_limits.json"), read(p.root / "inputs/limits.json")
        )
    )
    require(
        same(
            read(out / "public_research/configuration.json"),
            _config(p, row),
        )
    )


def _handoff_schema(schema, enabled):
    """Only offered H exports carry the group selector, even in the match arm."""
    for rule in schema.get("oneOf", []):
        fields = rule["properties"]
        action = fields.get("action", {}).get("enum")
        export = action in (["finalize_hypothesis"], ["select_hypothesis_candidate"])
        require(("handoff_observations" in fields) == (enabled and export))


def _handoff_projection(index, copies, selected, config):
    """Reproduce the frozen H metadata projection after checking copy bytes.

    Without match or public judgments, non-note copies retain the author's
    links. A link never adds its target to C's selection or readable index.
    """
    redact = config.get("matched_observations", False) or config.get(
        "public_abandon_note", False
    )
    expected = []
    for origin, target in copies.items():
        entry = index[origin]
        require(entry["ref"] == origin and entry["phase"] == "hypothesis")
        projected = dict(entry, ref=target, origin_ref=origin)
        if redact or (config["link_research_notes"] and entry["kind"] == "note"):
            projected.pop("dependencies", None)
            projected.pop("supersedes_ref", None)
        expected.append(projected)
    require(same(selected, expected))


def _visibility(p, row, config, report):
    log = timeline(p.output)
    imported = retention._imports(p)
    current = [
        {
            "ref": f"materials/{n:06}.input",
            "kind": "input",
            "bytes": len(raw(f)),
            "phase": "public",
            "source_condition": None,
        }
        for n, f in enumerate(sorted((p.tree / "data/research").iterdir()), 1)
    ]
    require(len(current) == 1)
    sessions = {}
    for t, path in zip(
        log.turns.values(),
        sorted((p.output / "llm_traces").glob("*.json")),
        strict=True,
    ):
        trace = read(path)
        c = trace["structured_context"]
        public = c["public_observation"]
        run = public["research_run"]
        require(t.question == row["question"] and same(t.limits, config["budget"]))
        require(
            public["materials_enabled"] is True
            and public["observation_enabled"] is True
        )
        require(
            run["run_intent"] == "investigation"
            and run["formal_stage_limit"] == 1
            and run["formal_stages_used"] == 0
            and run["formal_submission_allowed"] is True
        )
        require(run["provider_calls"]["cap"] == row["budget"]["physical_calls"])
        retention._access(c, t.phase, current, imported)
        ordinary = not trace["request_kind"].endswith("_finalize")
        is_h = t.phase == "hypothesis"
        matching = ordinary and config.get("matched_observations", False)
        expected = {
            "pages": ordinary and is_h and config["read_research_set"],
            "read_checker": ordinary and config["checker_readback"],
            "read_script": ordinary and config["script_readback"],
            "match_ref": matching,
            "public_judgment": not is_h and config.get("public_abandon_note", False),
        }
        require(all((k in t.options) == offered for k, offered in expected.items()))
        _handoff_schema(trace["tool_schema"], is_h and matching)
        guide = ordinary and config.get("counterevidence_guidance", False)
        # Inspect the instructions only. Free text in tool results may quote a prompt.
        instructions = (
            trace["user_prompt"]
            .rpartition(HEADER)[0]
            .rpartition("\nInvestigate the continuing algorithm question")[2]
        )
        require((COUNTEREVIDENCE_GUIDE in instructions) == guide)
        if not is_h and not t.state["turn_index"]:
            previous = log.at(t.number - 1)
            require(previous.phase == "hypothesis")
            selected = [t.index[name] for name in t.handoff]
            require(same(list(t.index.values()), current + selected))
            if selected:
                copies = handoff_copies(log, t, selected[0]["origin_ref"])
                _handoff_projection(previous.index, copies, selected, config)
            else:
                require(
                    not previous.response.get("handoff_refs")
                    and not previous.response.get("handoff_observations")
                )
        elif not is_h:
            require(t.handoff == log.turns[t.number - 1].handoff)
        if t.session not in sessions:
            sessions[t.session] = read(
                log.public / f"session-{t.session:06}-index.json"
            )
        closed = sessions[t.session]
        require(
            closed["phase"] == t.phase
            and same(closed["entries"][: len(t.index)], list(t.index.values()))
        )
        report["visible_turns"][t.phase] += 1
    report["imported_refs"] = len(imported)
    report["complete_readbacks"] = len(log.delivered)


def retain(
    root: Path, row: dict, record: dict, evidence: dict, metrics: list[dict]
) -> tuple[dict, str | None]:
    report = {
        "issues": [],
        "copies": {},
        "p4_trees": 0,
        "visible_turns": {"hypothesis": 0, "code": 0},
        "p7_admission": False,
    }
    stop = record.get("batch_stop")
    try:
        p = allocation(root, row)
        p.disposition = record
        target = child(root, "operator/source-retention/" + row["run_ref"])
        require(str(target) == row["operator_source_retention_root"])
    except custody.INVALID:
        report["issues"].append("allocation")
        return report, stop or "retention_failure"
    for label, check in (
        ("source_capture", lambda: retention._capture(p, target, report)),
        ("source_comparison", lambda: retention._sources(p, metrics, report)),
        ("native_account", lambda: _account(p, row, evidence, metrics)),
        (
            "visible_materials",
            lambda: _visibility(p, row, _config(p, row), report),
        ),
        ("isolated_execution", lambda: retention._isolation(p, report)),
    ):
        try:
            check()
        except custody.INVALID:
            report["issues"].append(label)
    return report, stop or ("retention_failure" if report["issues"] else None)


class Originals(launch.Originals):
    """Retain the inherited program and the new carrier beside the frozen study."""

    def __init__(self, root):
        super().__init__(root)
        folders = (HERE, launch.HERE, LIMITS_DIR)
        files = {
            p
            for folder in folders
            for p in folder.iterdir()
            if p.suffix in {".py", ".sh"}
            and not p.name.startswith(("test_", "review_"))
        }
        files.update((Path(custody.__file__), LIMITS_DIR.parent / "pilot_plan.py"))
        self.program = {p: raw(p) for p in sorted(files)}


def _published(library):
    """Compare both the index and bytes across all three fresh imports."""
    data = _predecessor(library)
    if data is None:
        return None
    return data, tuple(raw(child(library, e["ref"])) for e in data["entries"])


class Batch(launch.Batch):
    """Reuse the transfer operator's signals, route, probe, progress and command.

    The original methods for scheduling and settlement captured the old slot
    and batch caps at import time. These use the inquiry limits explicitly.
    """

    def __init__(self, root, schedule, key, originals, retain):
        check_plan(schedule)
        require(same(schedule, plan(root)))
        self.root = root
        self.op = root / "operator"
        self.logs = self.op / "execution"
        self.rows = schedule["sequential_runs"]
        self.key = key
        self.originals = originals
        self.retain = retain
        self.probe = None
        self.records = []
        self.libraries = {}
        self.stop = None
        self.signal = None
        self.deadline = None
        self.active = None
        self.error = None
        self.before = None

    def poll(self, phase="running", until=None, reason="slot_wall_cap"):
        if self.stop:
            return self.stop
        if self.signal or (self.logs / "stop-batch").exists():
            return self.halt("operator_interrupt")
        current = time.monotonic()
        if self.deadline is not None and current >= self.deadline:
            return self.halt("batch_wall_cap")
        if until is not None and current >= until:
            return self.halt(reason)
        return self.halt(storage_stop(self.root, phase))

    def admit(self, row):
        if self.poll("slot"):
            return False
        folder = Path(row["campaign_dir"])
        if folder.exists() or folder.is_symlink() or not self.originals.check():
            self.halt("allocation_or_source_drift")
            return False
        if not self.library_intact(row):
            self.halt("predecessor_unavailable")
            return False
        return not self.poll("slot")

    def library_intact(self, row):
        if not row["imported"]:
            return True
        directory, expected = self.libraries.get(row["pair"], (None, None))
        return (
            directory is not None
            and directory == Path(row["previous_library"])
            and _published(directory) == expected
        )

    def settle(self, row, code, elapsed, watcher):
        try:
            record, evidence, metrics, fault = check_slot(row, code, elapsed, self.stop)
        except Exception as exc:  # noqa: BLE001 - preserve full charge on settlement error
            # Never turn an attempted slot into a zero-cost unused position.
            self.halt("settlement_failure")
            record = {
                "run_ref": row["run_ref"],
                "disposition": "infra_failure",
                "terminal_reason": self.stop,
                "terminal_ref": None,
                "trace_refs": [],
                "costs": {},
                "missing_costs": {"all": "settlement unavailable"},
                "admitted_dispatch_accounting_upper_bound": BUDGET["physical_calls"],
                "formal_stage_upper_bound": 1,
            }
            evidence, metrics, fault = {"exception": type(exc).__name__}, [], self.stop
        self.halt(fault)
        self.records.append(record)
        try:
            capture, stop = self.retain(self.root, row, record, evidence, metrics)
            self.halt(stop)
            if not self.stop and row["role"] == "prior":
                path = Path(row["campaign_dir"]) / "public_research/continuity"
                entries = _published(path)
                if entries is None:
                    self.halt("predecessor_unavailable")
                else:
                    self.libraries[row["pair"]] = (path, entries)
            if not self.stop and not self.library_intact(row):
                self.halt("predecessor_unavailable")
            if not self.stop and not self.originals.check():
                self.halt("allocation_or_source_drift")
        except Exception as exc:  # noqa: BLE001 - never discard prior slot facts
            capture = {"exception": type(exc).__name__}
            self.halt("retention_failure")
        try:
            observed = watcher.finish()
            if observed["issues"]:
                self.halt("retention_failure")
        except Exception as exc:  # noqa: BLE001 - unavailable capture is a stop
            observed = {
                "issues": ["capture_unavailable"],
                "exception": type(exc).__name__,
            }
            self.halt("retention_failure")
        self.poll()
        if self.stop:
            record.update(batch_stop=self.stop, evidence_status="incomplete")
        publish(
            self.logs / f"{row['sequence']:02}.json",
            {
                "disposition": record,
                "evidence": evidence,
                "retention": capture,
                "observed_workspaces": observed,
                "start": self.active,
                "exit_code": code,
                "settled": self.status(),
            },
        )
        self.active = None
        (self.logs / "active-slot.json").unlink(missing_ok=True)
        self.progress()

    def slot(self, row):
        argv, env = self.command(row)
        begin = time.monotonic()
        end = begin + BUDGET["outer_wall_seconds"]
        self.active = {
            **self.status(),
            "run_ref": row["run_ref"],
            "sequence": row["sequence"],
            "deadline_monotonic": min(end, self.deadline),
        }
        watcher = Capture(self.root, row)

        def check():
            stage = "running" if "pid" in self.active else "slot"
            if self.poll(stage, until=end):
                return self.stop
            if stage == "running":
                try:
                    watcher.poll()
                except Exception as exc:  # noqa: BLE001 - stop and reap before reporting
                    self.error = type(exc).__name__
                    return self.halt("retention_failure")
                return self.poll(stage, until=end)
            return None

        code = None
        try:
            code, forced = supervise(
                argv,
                cwd=Path(row["cwd"]),
                env=env,
                log=self.logs / (row["run_ref"] + ".log"),
                poll=check,
                on_start=self.started,
            )
            self.halt(forced)
        except Exception as exc:  # noqa: BLE001 - uncertain dispatch must count
            self.error = type(exc).__name__
            self.halt("executor_failure")
            self.active.setdefault("pid", None)
        elapsed = time.monotonic() - begin
        self.poll(until=end)
        if "pid" not in self.active:
            if code is None:
                self.halt("executor_failure")
                self.active = None
                return
            self.halt("start_evidence_missing")
        self.settle(row, code, elapsed, watcher)

    def run(self):
        require(
            not (self.root / "runs").exists() and not (self.root / "runs").is_symlink()
        )
        self.op.mkdir(mode=0o700)  # exclusive, before either route check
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
                if not self.admit(row):
                    break
                self.slot(row)
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - publish the unstarted suffix
            self.error = type(exc).__name__
            self.halt(
                "operator_interrupt"
                if isinstance(exc, KeyboardInterrupt)
                else "executor_failure"
            )
        self.poll()
        rows = [
            *self.records,
            *(no_run(r, self.stop) for r in self.rows[len(self.records) :]),
        ]
        publish(self.logs / "results.json", {"dispositions": rows})
        self.poll()
        end = tally(rows, self.probe, time.monotonic() - self.before, self.stop)
        end.update(finished_utc=now(), signal=self.signal, error_type=self.error)
        publish(self.logs / "batch-terminal.json", end)
        return end


class Exercise(Batch):
    """A separate CLI exercise: no route, no probe and no live model."""

    def supply(self, mode):
        if mode == "probe":
            from limits.fixtures import PROBE

            self.probe = PROBE

    def command(self, row):
        require(self.root.parent == CHECK and self.key == "offline")
        _, env = super().command(row)
        env["SCION_BASE_URL"] = "http://127.0.0.1:1"
        args = [PYTHON, "-B", str(HERE / "exercise.py"), self.root.name, row["run_ref"]]
        if row["sequence"] <= 2:
            args.append("--formal")
        return args, env


def execute(args):
    require(sys.executable == PYTHON and __debug__)
    if args == ["--run"]:
        from freeze_inquiry import check_preparation

        root = ROOT
        check_preparation(root)
        carrier = Batch
    else:
        from inquiry_plan import prepare

        require(
            len(args) == 2
            and args[0] == "--rehearse"
            and re.fullmatch(r"carrier[0-9]+", args[1])
        )
        root = CHECK / args[1]
        prepare(root, "rehearsal")
        save(
            root / "scripted.json",
            {"real_requests": 0, "synthetic_probe_and_replies": True},
        )
        carrier = Exercise

    enable_batch_reaper()
    schedule = read(root / "run-plan.json")
    originals = Originals(root)
    check_plan(schedule)
    require(same(schedule, plan(root)) and originals.check())
    key = launch.credential() if carrier is Batch else "offline"
    batch = carrier(root, schedule, key, originals, retain)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, batch.interrupt)
    end = batch.run()
    print(
        json.dumps(
            {
                k: end[k]
                for k in ("status", "started", "stop_reason", "generation_upper_bound")
            }
        )
    )
    return 0 if end["status"] == "complete" else 1


def _optional(path):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}


def snapshot(root):
    log = root / "operator/execution"
    start = _optional(log / "start.json")
    plan = _optional(root / "run-plan.json")["sequential_runs"]
    names = [row["run_ref"] for row in plan]
    if names != [f"slot-{i:02}" for i in range(1, SLOTS + 1)] or (
        start and names != start["slots"]
    ):
        raise ValueError("allocation mismatch")
    end = _optional(log / "batch-terminal.json")
    progress = _optional(
        log / ("results.json" if end else "dispositions-progress.json")
    )
    rows = progress.get("dispositions", [])
    if [r["run_ref"] for r in rows] != names[: len(rows)] or (
        end and len(rows) != SLOTS
    ):
        raise ValueError("disposition order or coverage mismatch")
    settled = [r for r in rows if r["disposition"] != "not_run"]
    if end and (
        end["started"] != len(settled)
        or end["dispositions"] != Counter(r["disposition"] for r in rows)
        or settled != rows[: len(settled)]
    ):
        raise ValueError("inconsistent terminal")
    free_gib = free_inodes = None
    try:
        stat = os.statvfs(root)
        free_gib = round(stat.f_frsize * stat.f_bavail / 2**30, 2)
        free_inodes = stat.f_favail
    except OSError:
        pass
    result = {
        "status": end.get("status", "no_batch_terminal"),
        "stop_reason": (end or progress).get("stop_reason"),
        "stop_requested": (log / "stop-batch").exists(),
        "start_utc": start.get("utc"),
        "controller_pid": start.get("pid"),
        "route": _optional(log / "route.json").get("success"),
        "probe": _optional(log / "health.json").get("success"),
        "settled": len(settled),
        "dispositions": Counter(r["disposition"] for r in rows),
        "settled_research_upper": sum(
            r["admitted_dispatch_accounting_upper_bound"] for r in settled
        ),
        "free_GiB": free_gib,
        "free_inodes": free_inodes,
    }
    active = _optional(log / "active-slot.json")
    if active:
        name = active["run_ref"]
        if name not in names or end:
            raise ValueError("unexpected active slot")
        traces = sorted((root / "runs" / name / "llm_traces").glob("*.json"))
        last = {}
        if traces:
            try:
                last = _optional(traces[-1])
            except ValueError:
                pass  # Record may still be publishing.
        result["active"] = {
            "run_ref": name,
            "pid": active.get("pid"),
            "started_utc": active.get("started_utc"),
            "trace_files": len(traces),
            "last_trace_age_sec": round(time.time() - traces[-1].stat().st_mtime)
            if traces
            else None,
            "last_trace_ok": last.get("ok"),
            "requested_model": last.get("model"),
            "request_kind": last.get("request_kind"),
        }
    return result


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["--status"]:
        print(json.dumps(snapshot(ROOT), indent=2))
    else:
        try:
            sys.exit(execute(sys.argv[1:]))
        except Exception as exc:  # noqa: BLE001 - never disclose a credential or error text
            print("Launch failure", type(exc).__name__)
            raise SystemExit(2) from None
