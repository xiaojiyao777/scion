"""One formal pilot, fixed sequence. No retries, replacements or live scientific feedback."""

import json
import os
import signal
import subprocess
import sys
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml
from p6_decision_pilot import preflight, review_prepare, storage
from p6_decision_pilot.evidence import PilotCapture, account, inactive, require, retain
from p6_decision_pilot.inputs import BASE, PYTHON, REPO, encode
from p6_decision_pilot.preflight import BATCH_SECONDS, HERE, ROOT
from p6_transfer_live.supervisor import enable_batch_reaper, supervise
from tools.p6_mechanism_study import _dispositions

TRANSFER = HERE.parent / "p6_transfer_live"
KEY_FILE = BASE.parent / "codex-proxy/data/local.yaml"
RENDER = BASE / "v05-p6-decision-preflight-20261228/render-frozen02.json"
PROGRAM = [
    HERE / name
    for name in (
        "driver.sh",
        "carrier.py",
        "preflight.py",
        "projection.py",
        "evidence.py",
        "inputs.py",
        "storage.py",
        "review_prepare.py",
        "review_packet.py",
        "review_settle.py",
        "review.md",
        "inputs.md",
        "storage.md",
        "README.md",
    )
]
PROGRAM += [TRANSFER / name for name in ("health.py", "supervisor.py", "capture.py")]
PROGRAM += [
    HERE.parent / "p7_research_custody/custody.py",
    HERE.parent / "p6_decision_offline/matrix.py",
]
PROGRAM += list((HERE.parent / "p6_transfer_pilot/limits").glob("*.py"))
PROGRAM += [
    REPO / "scion/tools" / f
    for f in (
        "p6_mechanism_study.py",
        "p6_shared_proxy.py",
        "p5_assessment.py",
        "p5_e2_review.py",
    )
]


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    temp = path.with_suffix(".pending")
    with temp.open("xb") as f:
        f.write(encode(value))
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def key():
    value = yaml.safe_load(KEY_FILE.read_bytes())["server"]["proxy_api_key"]
    require(
        isinstance(value, str)
        and value
        and value.strip() == value
        and value.isascii()
        and value.isprintable(),
        "invalid local proxy credential",
    )
    return value


def originals(root):
    for name in (
        "source",
        "inputs",
        "questions",
        "private",
        "control",
        "declaration.json",
        "assignment.json",
        "run-plan.json",
    ):
        folder = root / name
        require(folder.exists() and not folder.is_symlink(), "missing input")
        for p in folder.rglob("*") if folder.is_dir() else [folder]:
            require(not p.is_symlink(), "linked input")
            if not p.is_dir():
                require(p.is_file() and p.stat().st_nlink == 1, "input alias")
                yield p, p.read_bytes()


def check_program(root):
    for path in PROGRAM:
        require(
            path.read_bytes()
            == (root / "control" / path.relative_to(REPO)).read_bytes(),
            "operator source drift",
        )


def freeze(root):
    plan = preflight.validate(root)
    review_prepare.verify(root)
    data = json.loads(RENDER.read_bytes())
    require(
        len(data["rows"]) == 24
        and data["provider_dispatches"] == 0
        and all(
            entry["slot"] == row["slot"]
            and entry["arm"] == row["arm"]
            and entry["checker_delivered"] == (row["arm"] != "A")
            and entry["materials"] == (row["arm"] == "C")
            and entry["stopped_as_scripted"]
            and entry["envelope"]["stop_on_proxy_unavailable"] is True
            and entry["question_checked"]
            for entry, row in zip(data["rows"], plan["sequential_runs"], strict=True)
        ),
        "incomplete preflight",
    )
    require(
        not (root / "runs").exists() and not (root / "operator").exists(),
        "already attempted",
    )
    control = root / "control"
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
    ).strip()
    for p in PROGRAM:
        raw = subprocess.check_output(
            ["git", "show", f"{revision}:{p.relative_to(REPO)}"], cwd=REPO
        )
        require(raw == p.read_bytes(), "uncommitted operator file")
    disk = storage.check(root, "preflight")
    require(disk["ok"], "freeze insufficient")
    control.mkdir()
    for p in PROGRAM:
        target = control / p.relative_to(REPO)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(p.read_bytes())
    check_program(root)
    save(control / "preflight.json", data)
    save(
        control / "freeze.json",
        {
            "frozen_utc": now(),
            "operator_revision": revision,
            "runtime_revision": plan["framework_git_revision"],
            "ceiling": plan["ceiling"],
            "credential_file": str(KEY_FILE),
            "independent_probe_cap": 1,
            "generation_ceiling_including_probe": 2881,
            "disk": disk,
            "blind_review": True,
            "supersedes_prior_samples": False,
        },
    )
    print((control / "freeze.json").read_text())


class Batch:
    def __init__(self, root, plan):
        self.root = root
        self.rows = plan["sequential_runs"]
        self.op = root / "operator"
        self.logs = self.op / "execution"
        self.files = dict(originals(root))
        self.stop = self.error = self.signal = self.active = self.probe = None
        self.records = []
        self.upper = 0
        self.minimum = {}
        self.warning = None
        self.started = None
        self.deadline = None

    def halt(self, reason):
        self.stop = self.stop or reason
        return self.stop

    def interrupt(self, sig, _frame):
        self.signal = signal.Signals(sig).name

    def poll(self, phase="running", row=None):
        if self.stop:
            return self.stop
        if self.signal or (self.logs / "stop-batch").exists():
            return self.halt("operator_interrupt")
        if time.monotonic() >= self.deadline:
            return self.halt("batch_wall_cap")
        point = storage.check(self.root, phase, row)
        for k in ("free_bytes", "free_inodes"):
            if point.get(k) is not None:
                self.minimum[k] = min(point[k], self.minimum.get(k, point[k]))
        if point.get("warning") and self.warning is None:
            self.warning = point
            save(self.logs / "first-storage-warning.json", point)
        if not point["ok"]:
            self.storage_fault = point
            return self.halt(point["reason"])
        return None

    def unchanged(self):
        check_program(self.root)
        require(
            not self.root.stat().st_mode & 0o077
            and dict(originals(self.root)) == self.files,
            "input drift",
        )

    def status(self):
        return {
            "utc": now(),
            "elapsed_seconds": time.monotonic() - self.started,
            "minimum": self.minimum,
            "storage_warning": self.warning,
            "disk": storage.check(self.root, "running"),
            "settled": len(self.records),
            "stop_reason": self.stop,
            "research_calls_upper": self.upper,
        }

    def progress(self):
        save(
            self.logs / "dispositions-progress.json",
            {
                **self.status(),
                "dispositions": self.records,
                "pending": [r["run_ref"] for r in self.rows[len(self.records) :]],
            },
        )

    def supply(self, mode, secret):
        env = {
            k: v
            for k, v in self.rows[0]["environment"].items()
            if k
            in {
                "SCION_MODEL",
                "SCION_BASE_URL",
                "SCION_REASONING_EFFORT",
                "PYTHONPATH",
                "PYTHONDONTWRITEBYTECODE",
            }
        }
        env["SCION_API_KEY"] = secret
        probe = mode == "probe"
        end = time.monotonic() + (75 if probe else 35)

        def check():
            return self.poll("preflight") or (
                mode + "_timeout" if time.monotonic() >= end else None
            )

        def started(pid):
            if probe:
                self.probe = {}
            save(self.logs / (mode + "-started.json"), {**self.status(), "pid": pid})

        log = self.logs / (mode + ".log")
        rc, reason = supervise(
            [PYTHON, "-B", str(TRANSFER / "health.py"), "--" + mode],
            cwd=self.root / "source",
            env=env,
            log=log,
            poll=check,
            on_start=started,
        )
        self.halt(reason or check())
        try:
            payload = json.loads(log.read_bytes())
        except (ValueError, OSError):
            payload = {}
        if probe and self.probe is not None:
            self.probe = payload
        if (
            rc != 0
            or payload.get("success") is not True
            or payload.get("model") != "gpt-6.2-sol"
            or payload.get("dispatches_upper_bound") != int(probe)
        ):
            self.halt(mode + "_failed")
        save(
            self.logs / (mode + ".json"),
            {**payload, "exit_code": rc, "stop_reason": self.stop},
        )

    def fault(self, exc):
        self.error = {
            "type": type(exc).__name__,
            "frames": [
                [Path(f.filename).name, f.lineno, f.name]
                for f in traceback.extract_tb(exc.__traceback__)
            ],
        }

    def settle(self, row, code, elapsed, forced, watcher):
        try:
            record, evidence, stop = account(row, code, elapsed, forced)
            self.halt(stop)
        except Exception as exc:  # noqa: BLE001 - retain an attempted slot and reserve all its calls
            self.fault(exc)
            self.halt("accounting_unavailable")
            record = inactive(row, self.stop)
            record["disposition"] = "infra_failure"
            evidence = {"issues": ["accounting_unavailable"], "error": self.error}
        self.records.append(record)
        observed = record["costs"].get("physical_calls")
        self.upper += (
            observed if type(observed) is int else row["budget"]["physical_calls"]
        )
        try:
            retention = retain(
                row, watcher, slot_wall=forced == "slot_wall_cap" or code == 124
            )
        except Exception as exc:  # noqa: BLE001 - never discard the original native outcome
            self.fault(exc)
            self.halt("retention_failure")
            retention = {"error": self.error}
        if self.upper > 2880:
            self.halt("provider_ceiling_exceeded")
        self.poll("after", row)
        save(
            self.logs / f"{row['sequence']:02}.json",
            {
                "disposition": record,
                "evidence": evidence,
                "retention": retention,
                "start": self.active,
                "exit_code": code,
                "forced": forced,
                "settled": self.status(),
            },
        )
        self.active = None
        (self.logs / "active-slot.json").unlink(missing_ok=True)
        self.progress()

    def slot(self, row, secret):
        watcher = PilotCapture(self.root, row)
        started = time.monotonic()
        end = started + row["budget"]["outer_wall_seconds"]
        self.active = {
            **self.status(),
            "sequence": row["sequence"],
            "run_ref": row["run_ref"],
            "slot": row["slot"],
            "deadline_monotonic": min(end, self.deadline),
        }

        def check():
            if self.poll("running" if "pid" in self.active else "before", row):
                return self.stop
            if time.monotonic() >= end:
                return "slot_wall_cap"
            if "pid" in self.active:
                watcher.poll()
            return None

        def mark(pid):
            self.active["pid"] = pid
            save(self.logs / "active-slot.json", self.active)

        try:
            code, forced = supervise(
                row["argv"],
                cwd=row["cwd"],
                env=dict(row["environment"], SCION_API_KEY=secret),
                log=self.logs / (row["slot"] + ".log"),
                poll=check,
                on_start=mark,
            )
        except Exception as exc:  # noqa: BLE001 - uncertain launch must not be called unstarted
            self.fault(exc)
            self.active.setdefault("pid", None)
            code, forced = None, "executor_failure"
        elapsed = time.monotonic() - started
        if forced != "slot_wall_cap":
            self.halt(forced)
        if "pid" not in self.active:
            self.halt("executor_start_failed")
            if code is None:
                self.active = None
                return
        self.settle(row, code, elapsed, forced, watcher)

    def run(self):
        require(
            not (self.root / "runs").exists() and not (self.root / "runs").is_symlink(),
            "pre-existing campaign",
        )
        self.op.mkdir(mode=0o700)
        self.logs.mkdir()
        self.started = time.monotonic()
        self.deadline = self.started + BATCH_SECONDS
        try:
            save(
                self.logs / "start.json",
                {
                    **self.status(),
                    "pid": os.getpid(),
                    "start_monotonic": self.started,
                    "deadline_monotonic": self.deadline,
                    "slots": [r["run_ref"] for r in self.rows],
                },
            )
            self.progress()
            secret = key()
            for mode in ("route", "probe"):
                if self.poll("preflight"):
                    break
                self.unchanged()
                self.supply(mode, secret)
            for row in self.rows:
                if self.poll("before", row):
                    break
                self.unchanged()
                require(
                    not Path(row["campaign_dir"]).exists()
                    and self.upper + row["budget"]["physical_calls"] <= 2880,
                    "duplicate output or budget unavailable",
                )
                self.slot(row, secret)
            self.unchanged()
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - preserve all pending positions
            self.fault(exc)
            self.halt(
                "operator_interrupt"
                if isinstance(exc, KeyboardInterrupt)
                else "executor_failure"
            )
        self.poll()
        final = [
            *self.records,
            *(
                inactive(r, self.stop or "not_admitted")
                for r in self.rows[len(self.records) :]
            ),
        ]
        try:
            _dispositions({r["run_ref"] for r in self.rows}, final)
        except (ValueError, TypeError, KeyError) as exc:
            self.fault(exc)
            self.halt("invalid_account")
        save(
            self.logs / "results.json",
            {
                "dispositions": final,
                "reviews": [],
                "semantic_reconciliations": [],
                "study_issues": [self.stop] if self.stop else [],
            },
        )
        self.progress()
        terminal = {
            **self.status(),
            "finished_utc": now(),
            "signal": self.signal,
            "error": self.error,
            "dispositions": dict(Counter(r["disposition"] for r in final)),
            "observed_evaluated_rounds": sum(
                r["costs"].get("formal_evaluated_rounds") or 0 for r in self.records
            ),
            "storage_fault": getattr(self, "storage_fault", None),
            "probe_upper": int(self.probe is not None),
            "research_cap": 2880,
            "complete_execution": len(self.records) == 24 and self.stop is None,
        }
        save(self.logs / "batch-terminal.json", terminal)
        return terminal


def main(args):
    require(
        len(args) == 1 and args[0] in {"--freeze", "--run", "--status"},
        "invalid action",
    )
    if args == ["--freeze"]:
        freeze(ROOT)
        return 0
    if args == ["--status"]:
        for name in ("dispositions-progress", "active-slot", "batch-terminal"):
            path = ROOT / "operator/execution" / (name + ".json")
            if path.exists():
                data = json.loads(path.read_bytes())
                if name == "dispositions-progress":
                    data.pop("dispositions")
                    data.pop("pending")
                print(json.dumps(data))
        return 0
    require(sys.executable == PYTHON and __debug__, "unexpected Python")
    enable_batch_reaper()
    plan = preflight.validate(ROOT)
    review_prepare.verify(ROOT)
    check_program(ROOT)
    require(
        json.loads((ROOT / "control/freeze.json").read_bytes())["disk"]["ok"],
        "freeze insufficient",
    )
    batch = Batch(ROOT, plan)
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, batch.interrupt)
    terminal = batch.run()
    print(json.dumps(terminal))
    return 0 if terminal["complete_execution"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
