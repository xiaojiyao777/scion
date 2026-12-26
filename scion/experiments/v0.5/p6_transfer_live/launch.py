"""One serial launch of the prepared P6 transfer diagnostic. No resume path."""

import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from capture import Capture
from limits import BUDGET, CEILING, check_plan, check_slot, no_run, storage_stop, tally
from limits.replay import _predecessor
from limits.settle import _probe_cost
from pilot_plan import PYTHON, ROOT, encode, plan, require, save
from supervisor import enable_batch_reaper, supervise

HERE = Path(__file__).resolve().parent
SECRET = Path("/home/clawd/research/codex-proxy/data/local.yaml")


def now():
    return datetime.now(timezone.utc).isoformat()


def publish(path, value):
    """Publish a complete snapshot. Never overwrite a prior job's directory."""
    pending = path.with_suffix(".pending")
    with pending.open("xb") as f:
        f.write(encode(value))
        f.flush()
        os.fsync(f.fileno())
    pending.replace(path)


def static_files(root):
    """Only immutable inputs and code. Workspaces and running terminals are separate."""
    for name in (
        "run-plan.json",
        "questions",
        "inputs",
        "source",
        "fixtures",
        "private",
    ):
        folder = root / name
        require(not folder.is_symlink(), "linked input")
        for p in folder.rglob("*") if folder.is_dir() else [folder]:
            require(not p.is_symlink(), "linked entry")
            if not p.is_dir():
                require(p.is_file() and p.stat().st_nlink == 1, "non-regular entry")
                yield p


class Originals:
    def __init__(self, root):
        self.root = root
        self.files = {p: p.read_bytes() for p in static_files(root)}
        self.program = {
            p: p.read_bytes() for p in HERE.iterdir() if p.suffix in (".py", ".sh")
        }

    def check(self):
        return (
            not self.root.stat().st_mode & 0o077
            and set(static_files(self.root)) == self.files.keys()
            and all(p.read_bytes() == value for p, value in self.files.items())
            and all(p.read_bytes() == value for p, value in self.program.items())
        )


def credential():
    key = yaml.safe_load(SECRET.read_bytes())["server"]["proxy_api_key"]
    require(
        isinstance(key, str)
        and key
        and key.strip() == key
        and key.isascii()
        and key.isprintable(),
        "invalid local proxy credential",
    )
    return key


class Batch:
    def __init__(self, root, schedule, key, originals, retain):
        check_plan(schedule)
        require(encode(schedule) == encode(plan(root)), "changed allocation")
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

    def interrupt(self, signum, _frame):
        self.signal = self.signal or signal.Signals(signum).name

    def halt(self, reason):
        self.stop = self.stop or reason
        return self.stop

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

    def status(self):
        free_bytes = free_inodes = None
        try:
            stat = os.statvfs(self.root)
            free_bytes = stat.f_frsize * stat.f_bavail
            free_inodes = stat.f_favail
        except OSError:
            self.halt("storage_unavailable")
        return {
            "utc": now(),
            "elapsed_seconds": time.monotonic() - self.before,
            "free_bytes": free_bytes,
            "free_inodes": free_inodes,
        }

    def progress(self):
        publish(
            self.logs / "dispositions-progress.json",
            {
                **self.status(),
                "settled": len(self.records),
                "dispositions": self.records,
                "pending": [r["run_ref"] for r in self.rows[len(self.records) :]],
                "stop_reason": self.stop,
            },
        )

    def supply(self, mode):
        is_probe = mode == "probe"
        row = self.rows[0]
        env = {
            k: v
            for k, v in row["environment"].items()
            if k
            in (
                "SCION_MODEL",
                "SCION_BASE_URL",
                "SCION_REASONING_EFFORT",
                "PYTHONPATH",
                "PYTHONDONTWRITEBYTECODE",
            )
        }
        env["SCION_API_KEY"] = self.key
        raw = self.logs / (mode + ".log")
        started = time.monotonic()
        until = started + (75 if is_probe else 35)

        def on_start(pid):
            if is_probe:
                self.probe = {}  # spend the upper bound even if all evidence is lost
            save(self.logs / (mode + "-started.json"), {**self.status(), "pid": pid})

        code, forced = supervise(
            [PYTHON, "-B", str(HERE / "health.py"), "--" + mode],
            cwd=self.root / "source",
            env=env,
            log=raw,
            poll=lambda: self.poll("prelaunch", until, mode + "_timeout"),
            on_start=on_start,
        )
        self.halt(forced)
        self.poll("prelaunch", until, mode + "_timeout")
        try:
            payload = json.loads(raw.read_bytes())
            require(type(payload) is dict, "invalid health output")
        except (OSError, ValueError):
            payload = {}
        if is_probe and self.probe is not None:
            self.probe = payload
        if (
            code != 0
            or payload.get("success") is not True
            or (is_probe and not _probe_cost(self.probe)["success"])
        ):
            self.halt(
                "generation_route_preflight_failed" if is_probe else "route_unavailable"
            )
        publish(
            self.logs / ("health.json" if is_probe else "route.json"),
            {
                **payload,
                "exit_code": code,
                "stop_reason": self.stop,
                "elapsed_seconds": time.monotonic() - started,
                "finished_utc": now(),
            },
        )

    def admit(self, row):
        if self.poll("slot"):
            return False
        folder = Path(row["campaign_dir"])
        if folder.exists() or folder.is_symlink() or not self.originals.check():
            self.halt("allocation_or_source_drift")
            return False
        if row["imported"]:
            directory, expected = self.libraries[row["pair"]]
            if (
                directory != Path(row["previous_library"])
                or _predecessor(directory) != expected
            ):
                self.halt("predecessor_unavailable")
                return False
        return not self.poll("slot")

    def started(self, pid):
        self.active.update(pid=pid, started_utc=now())
        publish(self.logs / "active-slot.json", self.active)

    def command(self, row):
        return row["argv"], {**row["environment"], "SCION_API_KEY": self.key}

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
                entries = _predecessor(path)
                if entries is None:
                    self.halt("predecessor_unavailable")
                else:
                    self.libraries[row["pair"]] = (path, entries)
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
            not (self.root / "runs").exists() and not (self.root / "runs").is_symlink(),
            "already attempted",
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
                save(self.op / "program" / path.name, body)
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


def launch():
    from freeze import check_preparation
    from retention import retain

    require(sys.executable == PYTHON and __debug__, "wrong interpreter")
    check_preparation(ROOT)
    enable_batch_reaper()
    snapshot = Originals(ROOT)
    rows = json.loads((ROOT / "run-plan.json").read_bytes())
    batch = Batch(ROOT, rows, credential(), snapshot, retain)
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


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] != ["--run"]:
        raise SystemExit("explicit --run required")
    try:
        sys.exit(launch())
    except Exception as exc:  # noqa: BLE001 - suppress exception text with credentials
        print("Launch failure:", type(exc).__name__)
        raise SystemExit(2) from None
