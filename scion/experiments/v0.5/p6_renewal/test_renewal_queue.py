"""Terminal, storage and routing guards. All studies and provider conditions are synthetic."""

import os
import subprocess
import time
from types import SimpleNamespace

import pytest
import renewal_queue as q
from pacing import save


@pytest.fixture
def queued(tmp_path, monkeypatch):
    prior = tmp_path / "previous"
    target = tmp_path / "formal"
    op = target / "operator"
    for directory in (prior, op, target / "campaigns"):
        directory.mkdir(parents=True)
    monkeypatch.setattr(q, "PRIOR", prior)
    monkeypatch.setattr(q, "ROOT", target)
    monkeypatch.setattr(q, "OP", op)
    fs = SimpleNamespace(f_bavail=q.REQUIRED, f_frsize=1, f_favail=200000, f_flag=0)
    monkeypatch.setattr(q.os, "statvfs", lambda path: fs)
    pool = {
        "measured": time.time() - 1,
        "remaining": 40,
        "reset": int(time.time()) + 86400,
        "secondary": 100,
        "secondary_reset": None,
    }
    monkeypatch.setattr(q, "quota", lambda: pool)
    save(target / "freeze.json", {"launch_authorized": True})
    save(
        op / "capacity.json",
        {
            "target": str(target),
            "raw_slots_sampled": 195,
            "projections": {
                "maximum_per_cell": {
                    "scenarios": {"source_trees_10pct": {"peak_with_native_packet": q.REQUIRED}}
                }
            },
        },
    )
    save(op / "ratios.json", {"rows": [{"cell": str(i), "ratio": 0.08} for i in range(12)]})
    save(
        prior / "batch-terminal.json",
        {
            "started": 4,
            "stop_reason": None,
            "admitted_dispatch_accounting_upper_bound": 200,
            "finished_utc": "earlier",
        },
    )
    save(
        prior / "results.json",
        {
            "dispositions": [
                {"run_ref": f"slot-{n:02}", "disposition": "resource_stop"} for n in range(1, 5)
            ],
            "study_issues": [],
        },
    )
    return fs, pool


def replace(path, data):
    path.unlink()
    save(path, data)


@pytest.mark.parametrize(
    "fault",
    [
        "floor",
        "inodes",
        "volume",
        "stop",
        "prior",
        "live",
        "queue",
        "usage",
        "existing",
        "wrong_order",
        "stale",
        "archive",
        "cache",
    ],
)
def test_cannot_dispatch_on_gap(queued, monkeypatch, fault):
    fs, pool = queued
    if fault == "floor":
        fs.f_bavail -= 1
    elif fault == "inodes":
        fs.f_favail -= 1
    elif fault == "volume":
        fs.f_flag = os.ST_RDONLY
    elif fault == "stop":
        (q.OP / "stop-before-start").touch()
    elif fault == "prior":
        p = q.PRIOR / "batch-terminal.json"
        replace(p, q.read(p) | {"stop_reason": "provider_proxy_unavailable"})
    elif fault == "live":
        (q.PRIOR / "active-slot.json").touch()
    elif fault == "queue":
        (q.OP / "execution").mkdir()
    elif fault == "usage":
        pool["remaining"] = 5
    elif fault == "existing":
        (q.ROOT / "campaigns/old").mkdir()
    elif fault == "wrong_order":
        p = q.PRIOR / "results.json"
        report = q.read(p)
        report["dispositions"].reverse()
        replace(p, report)
    elif fault == "stale":
        pool["measured"] -= 86400
    elif fault == "cache":

        def missing():
            raise q.sqlite3.Error("private")

        monkeypatch.setattr(q, "quota", missing)
    else:
        p = q.OP / "ratios.json"
        report = q.read(p)
        report["rows"][4]["ratio"] = 0.30
        replace(p, report)
    monkeypatch.setattr(q.os, "execv", lambda *a: pytest.fail("unexpected start"))
    assert q.start(111) == 1 and q.read(q.OP / "not-started.json")["formal_slots_started"] == 0
    assert "private" not in (q.OP / "not-started.json").read_text()
    assert not (q.OP / "admission.json").exists()


def test_queue_once(queued, monkeypatch):
    calls = []
    monkeypatch.setattr(q.os, "execv", lambda _, argv: calls.append(argv))
    q.start(1)
    assert calls == [[q.INTERPRETER, "-B", str(q.HERE / "carrier.py"), "run"]]
    assert q.read(q.OP / "admission.json")["choice_ended_utc"] == "earlier"
    with pytest.raises(FileExistsError):
        q.start(1)


def test_event_wait_rejects_unrelated_process(queued):
    (q.PRIOR / "batch-terminal.json").unlink()
    with pytest.raises(ValueError, match="unexpected_choice_process"):
        q.wait_for_carrier(os.getpid())


def test_system_python_waits_for_an_exit(tmp_path):
    folder = tmp_path / "p6_choice_live"
    folder.mkdir()
    process = folder / "launch_choice.py"
    process.write_text("import time\ntime.sleep(0.8)\n")
    with subprocess.Popen(["/usr/bin/python3", "-B", str(process), "run"]) as child:
        subprocess.run(
            [
                "/usr/bin/python3",
                "-B",
                "-c",
                (
                    "from pathlib import Path\nimport sys, renewal_queue as q\n"
                    "q.PRIOR=Path(sys.argv[1])\nq.wait_for_carrier(int(sys.argv[2]))"
                ),
                str(folder),
                str(child.pid),
            ],
            cwd=q.HERE,
            timeout=6,
            check=True,
        )
        assert child.poll() == 0
