"""Exercise the serial pilot ledger offline. No workers, credentials or model client."""

import json
from types import SimpleNamespace

import pytest
from p6_decision_offline import matrix
from p6_decision_pilot import carrier, evidence
from tools.p6_mechanism_study import _dispositions


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture
def simulate(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    rows = matrix.prepare()[1]["runs"]
    for i, row in enumerate(rows, 1):
        slot = f"slot-{i:02}"
        row.update(
            sequence=i,
            slot=slot,
            cwd=str(tmp_path),
            argv=["offline-only", slot],
            environment={"SCION_MODEL": "gpt-6.2-sol"},
            campaign_dir=str(tmp_path / "runs" / slot),
        )
    logs = tmp_path / "operator/execution"
    clock = 0
    dispatched, captured, retained = [], [], []
    monkeypatch.setattr(carrier, "time", SimpleNamespace(monotonic=lambda: clock))
    monkeypatch.setattr(carrier, "key", lambda: "offline-key")
    monkeypatch.setattr(carrier, "originals", lambda _: ())
    monkeypatch.setattr(carrier, "check_program", lambda _: None)

    class Capture:
        def __init__(self, root, row):
            assert root == tmp_path
            self.slot = row["slot"]

        def poll(self):
            captured.append(self.slot)

    monkeypatch.setattr(carrier, "PilotCapture", Capture)

    def run(fault=None):
        def check(root, phase, row=None):
            assert root == tmp_path
            low = fault == "storage" and phase == "after" and row == rows[1]
            return {
                "ok": not low,
                "warning": low,
                "free_bytes": (4 if low else 12) << 30,
                "free_inodes": 250_000,
                "reason": "storage_floor" if low else None,
            }

        def supervise(argv, *, cwd, env, log, poll, on_start):
            nonlocal clock
            assert env["SCION_API_KEY"] == "offline-key"
            assert poll() is None
            name = log.stem
            dispatched.append(name)
            on_start(1000 + len(dispatched))
            if name in ("route", "probe"):
                assert argv[-1] == "--" + name
                ok = name != fault
                log.write_bytes(
                    carrier.encode(
                        {
                            "success": ok,
                            "dispatches_upper_bound": int(name == "probe"),
                            "model": env["SCION_MODEL"],
                        }
                    )
                )
                return (0 if ok else 1), poll()
            assert argv == ["offline-only", name]
            active = read(logs / "active-slot.json")
            assert active["pid"] == 1000 + len(dispatched)
            assert active["slot"] == name and poll() is None
            if name == "slot-02":
                if fault == "slot_wall":
                    clock = active["deadline_monotonic"]
                elif fault == "batch_wall":
                    clock = carrier.BATCH_SECONDS
                elif fault == "operator":
                    (logs / "stop-batch").touch()
            forced = poll()
            return (124 if forced else 0), forced

        def account(row, code, elapsed, forced):
            second = row == rows[1]
            if second and fault == "account":
                raise ValueError("failed to read native costs")
            reason = (
                "PROVIDER_PROXY_UNAVAILABLE"
                if second and fault == "shared"
                else "completed"
            )
            kind, stop = evidence.result_type(code, reason, [], False, forced)
            calls = row["budget"]["physical_calls"] if fault is None else 1
            if second and fault == "unknown":
                calls, stop = None, "trace_budget_discrepancy"
            return (
                {
                    "run_ref": row["run_ref"],
                    "disposition": kind,
                    "terminal_ref": row["campaign_dir"] + "/status.json",
                    "terminal_reason": forced or reason,
                    "evidence_status": "missing" if stop else "usable",
                    "costs": {
                        "physical_calls": calls,
                        "formal_evaluated_rounds": 0 if forced or stop else 4,
                        "outer_wall_seconds": elapsed,
                    },
                },
                {"issues": [stop] if stop else []},
                stop,
            )

        def retain(row, watcher, slot_wall=False):
            assert slot_wall == (
                row == rows[1] and fault in {"slot_wall", "batch_wall", "operator"}
            )
            assert row["slot"] == watcher.slot
            retained.append(watcher.slot)
            if fault == "retention" and row == rows[1]:
                raise ValueError("copy mismatch")
            return {"retained": True}

        monkeypatch.setattr(carrier.storage, "check", check)
        monkeypatch.setattr(carrier, "supervise", supervise)
        monkeypatch.setattr(carrier, "account", account)
        monkeypatch.setattr(carrier, "retain", retain)
        terminal = carrier.Batch(tmp_path, {"sequential_runs": rows}).run()
        assert terminal == read(logs / "batch-terminal.json")
        results = read(logs / "results.json")
        dispositions = results["dispositions"]
        refs = [row["run_ref"] for row in rows]
        assert (
            len(dispositions) == 24
            and list(_dispositions(set(refs), dispositions)) == refs
        )
        count = terminal["settled"]
        progress = read(logs / "dispositions-progress.json")
        assert progress["pending"] == refs[count:]
        assert progress["dispositions"] == dispositions[:count]
        assert all(
            rec == evidence.inactive(row, terminal["stop_reason"])
            for row, rec in zip(rows[count:], dispositions[count:], strict=True)
        )
        assert retained == [r["slot"] for r in rows[:count]]
        assert set(captured) == set(retained)
        assert (
            dispatched == ["route"] + (["probe"] if fault != "route" else []) + retained
        )
        assert not (logs / "active-slot.json").exists()
        assert not list(logs.glob("*.pending"))
        assert not any(b"offline-key" in p.read_bytes() for p in logs.glob("*.json"))
        return terminal, dispositions, logs

    return run


def test_complete_uses_all_24_frozen_budgets_plus_one_probe(simulate):
    terminal, _, logs = simulate()
    assert terminal["complete_execution"] and terminal["stop_reason"] is None
    assert terminal["dispositions"] == {"no_candidate": 24}
    assert terminal["observed_evaluated_rounds"] == 96
    assert terminal["research_calls_upper"] == terminal["research_cap"] == 2880
    assert terminal["probe_upper"] == 1
    assert read(logs / "route.json")["dispatches_upper_bound"] == 0
    assert read(logs / "probe.json")["dispatches_upper_bound"] == 1


def test_single_slot_hardwall_keeps_unaffected_slots(simulate):
    terminal, records, logs = simulate("slot_wall")
    assert terminal["complete_execution"]
    assert terminal["dispositions"] == {"no_candidate": 23, "resource_stop": 1}
    assert records[1]["costs"]["outer_wall_seconds"] == 1800
    assert read(logs / "02.json")["forced"] == "slot_wall_cap"


@pytest.mark.parametrize("mode", ["route", "probe"])
def test_supply_failure_preserves_all_unstarted_slots(simulate, mode):
    terminal, _, _ = simulate(mode)
    assert (
        not terminal["complete_execution"]
        and terminal["stop_reason"] == mode + "_failed"
    )
    assert terminal["dispositions"] == {"not_run": 24}
    assert terminal["probe_upper"] == int(mode == "probe")
    assert terminal["research_calls_upper"] == 0


@pytest.mark.parametrize(
    ("fault", "stop", "kind"),
    [
        ("shared", "provider_proxy_unavailable", "infra_failure"),
        ("batch_wall", "batch_wall_cap", "interrupted"),
        ("operator", "operator_interrupt", "interrupted"),
        ("unknown", "trace_budget_discrepancy", "no_candidate"),
        ("account", "accounting_unavailable", "infra_failure"),
        ("retention", "retention_failure", "no_candidate"),
        ("storage", "storage_floor", "no_candidate"),
    ],
)
def test_fault_preserves_attempted_slot_and_stops_all_remaining(
    simulate, fault, stop, kind
):
    terminal, records, logs = simulate(fault)
    assert terminal["stop_reason"] == stop and not terminal["complete_execution"]
    assert terminal["settled"] == 2 and terminal["dispositions"]["not_run"] == 22
    assert terminal["research_calls_upper"] == (
        49 if fault in ("account", "unknown") else 2
    )
    assert read(logs / "results.json")["study_issues"] == [stop]
    second = read(logs / "02.json")
    assert records[1] == second["disposition"]
    assert records[1]["disposition"] == kind
    if fault == "account":
        assert second["evidence"]["issues"] == ["accounting_unavailable"]
        assert records[1]["costs"] == {} and second["retention"]["retained"]
    if fault == "retention":
        assert second["retention"]["error"]["type"] == "ValueError"
        assert records[1]["terminal_reason"] == "completed"
    if fault == "storage":
        assert terminal["storage_fault"]["reason"] == stop
        assert terminal["minimum"]["free_bytes"] == 4 << 30


def test_material_cap_requires_matching_native_reason(tmp_path):
    path = tmp_path / "material_failure.json"
    assert not evidence._material_fault(tmp_path, None)
    path.write_text('{"reason_code":"GLOBAL_RESEARCH_LIMIT"}')
    assert not evidence._material_fault(tmp_path, "GLOBAL_RESEARCH_LIMIT")
    assert evidence._material_fault(tmp_path, "PERSISTENCE_ERROR")
    path.write_text('{"reason_code":"PERSISTENCE_ERROR"}')
    assert evidence._material_fault(tmp_path, "GLOBAL_RESEARCH_LIMIT")


def test_formal_cancellation_requires_exhausted_slot():
    for record in [
        {"status": "interrupted"},
        {"status": "blocked_infra", "reason": "FORMAL_EXECUTION_CANCELLED"},
    ]:
        assert evidence._formal_status(record, True) == "interrupted"
        with pytest.raises(ValueError):
            evidence._formal_status(record, False)
    for status in [
        {},
        {"status": "blocked_infra", "reason": "FORMAL_STORAGE_UNAVAILABLE"},
    ]:
        with pytest.raises(ValueError):
            evidence._formal_status(status, True)
    assert evidence.result_type(124, "FORMAL_EXECUTION_CANCELLED", [], False, None) == (
        "resource_stop",
        None,
    )
    assert evidence.result_type(124, "FORMAL_STORAGE_UNAVAILABLE", [], False, None)[1]
