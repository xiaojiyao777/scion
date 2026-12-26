"""Exercise the full planned order with a synthetic probe, clock and serial writer."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pilot_plan import plan

from .fixtures import PROBE, campaign
from .replay import IMPORT_BYTES, predecessor_available, rehearse


def _publish(root):
    public = root / "public_research"
    origin = public / "materials/000001.note"
    copy = public / "continuity/files/set-000001/000000.bin"
    for path in (origin, copy):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"abc")
    row = {
        "kind": "note",
        "phase": "hypothesis",
        "session": 1,
        "bytes": 3,
        "source_condition": None,
        "origin_ref": "materials/000001.note",
        "ref": "files/set-000001/000000.bin",
    }
    (public / "continuity/index.json").write_text(
        json.dumps({"schema_version": 1, "entries": [row]})
    )


@pytest.mark.parametrize(
    "fault,n,expected",
    [
        ("ok", 12, None),
        ("cap", 12, None),
        ("balance", 5, "provider_quota_or_balance_exhausted"),
        ("disk", 5, "storage_floor"),
        ("inodes", 5, "inode_floor"),
        ("cutoff", 5, "batch_wall_cap"),
        ("probe_failed", 0, "generation_route_preflight_failed"),
        ("lost_probe", 0, "generation_route_preflight_failed"),
        ("probe_cutoff", 0, "batch_wall_cap"),
        ("prelaunch", 0, "storage_floor"),
        ("missing", 5, "predecessor_unavailable"),
        ("bad_index", 5, "predecessor_unavailable"),
        ("truncated_index", 5, "predecessor_unavailable"),
        ("bad_bytes", 5, "predecessor_unavailable"),
        ("wrong_source", 5, "predecessor_unavailable"),
        ("missing_dependency", 4, "predecessor_unavailable"),
        ("broken_ledger", 5, "formal_terminal_unavailable"),
        ("exception", 5, "executor_failure"),
        ("interrupt", 5, "operator_interrupt"),
        ("last_slot", 12, "terminal_or_trace_gap"),
    ],
)
def test_whole_allocation(tmp_path, monkeypatch, fault, n, expected):
    allocation = plan(tmp_path)
    slots = allocation["sequential_runs"]
    if fault == "wrong_source":
        slots[5]["previous_library"] = slots[1]["previous_library"]
    calls, probes, now = [], [], [50]
    disk = SimpleNamespace(f_favail=200_000, f_bavail=16, f_frsize=2**30)
    monkeypatch.setattr("os.statvfs", lambda _: disk)
    if fault == "prelaunch":
        disk.f_bavail = 13

    def probe():
        probes.append(1)
        now[0] += {"cutoff": 43195, "probe_cutoff": 43200}.get(fault, 1)
        if fault == "lost_probe":
            raise OSError("lost synthetic response")
        return PROBE | {"success": fault != "probe_failed"}

    def execute(row, deadline, poll):
        assert deadline == min(now[0] + 3600, 50 + 43200)
        number = row["sequence"]
        calls.append(number)
        now[0] += 1
        root = Path(row["campaign_dir"])
        if number == 5 and fault == "exception":
            raise OSError("failed after admission")
        case = fault if number == 5 and fault in ("cap", "balance") else "evaluated"
        code, _, forced = campaign(row, case)
        if number == 4:
            _publish(root)
            if fault == "missing_dependency":
                index = root / "public_research/continuity/index.json"
                data = json.loads(index.read_bytes())
                omitted = "missing/session-000002/handoff-000001/000000.bin"
                data["entries"][0].update(
                    dependencies=[omitted], missing_dependencies=[omitted]
                )
                index.write_text(json.dumps(data))
        if number == 5:
            # In block wh1 the empty successor runs before its imported peer.
            library = Path(slots[5]["previous_library"])
            if fault == "missing":
                (library / "index.json").unlink()
            if fault == "bad_index":
                (library / "index.json").write_text("{")
            if fault == "truncated_index":
                (library / "index.json").write_text('{"schema_version":1,"entries":[]}')
            if fault == "bad_bytes":
                (library / "files/set-000001/000000.bin").write_bytes(b"xyz")
            if fault == "broken_ledger":
                (root / "status.json").unlink()
            if fault == "disk":
                disk.f_bavail = 7
                assert poll() == "storage_floor"
                disk.f_bavail = 16
            if fault == "inodes":
                disk.f_favail = 99999
            if fault == "interrupt":
                raise KeyboardInterrupt
        if number == 12 and fault == "last_slot":
            (root / "llm_traces/000.json").unlink()
        return code, forced

    def run():
        return rehearse(allocation, probe=probe, execute=execute, clock=lambda: now[0])

    result = run()
    assert result == json.loads((tmp_path / "operator/rehearsal.json").read_bytes())
    with pytest.raises(ValueError):
        run()
    terminal = result["terminal"]
    assert (
        len(probes)
        == int(fault != "prelaunch")
        == terminal["probe"]["dispatches_upper_bound"]
    )
    assert terminal["stop_reason"] == expected
    assert terminal["status"] == ("incomplete" if expected else "complete")
    assert terminal["started"] == n and calls == list(range(1, n + 1))
    assert terminal["elapsed_seconds"] == now[0] - 50
    assert terminal["dispositions"].get("not_run", 0) == 12 - n
    assert terminal["generation_upper_bound"] == n + len(probes) + (
        143 if fault in ("cap", "broken_ledger", "exception", "last_slot") else 0
    )
    assert list(result["evidence"]) == [r["run_ref"] for r in slots[:n]]
    for i, (slot, record) in enumerate(zip(slots, result["dispositions"], strict=True)):
        assert slot["run_ref"] == record["run_ref"]
        if i >= n:
            assert (
                record["disposition"] == "not_run"
                and record["terminal_reason"] == expected
            )
            assert not Path(slot["campaign_dir"]).exists()
        elif i < min(4, n):
            assert record["disposition"] == "evaluated"


@pytest.mark.parametrize(
    "fault", ["ambiguous", "too_many", "large", "alias", "unindexed"]
)
def test_predecessor_matches_native_import_limits(tmp_path, fault):
    _publish(tmp_path)
    directory = tmp_path / "public_research/continuity"
    index = directory / "index.json"
    assert predecessor_available(directory)
    if fault == "ambiguous":
        index.write_bytes(b'{"schema_version":1,' + index.read_bytes()[1:])
    elif fault == "too_many":
        data = json.loads(index.read_bytes())
        entry = data["entries"][0]
        entry["dependencies"] = [entry["ref"]] * 20_000
        index.write_text(json.dumps(data))
    elif fault == "large":
        with index.open("ab") as stream:
            stream.truncate(IMPORT_BYTES + 1)
    elif fault == "alias":
        (tmp_path / "other").hardlink_to(index)
    else:
        index.write_text('{"schema_version":1,"entries":[]}')
    assert not predecessor_available(directory)


@pytest.mark.parametrize("warehouse", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_native_c_analysis_requires_an_intact_handoff(tmp_path, warehouse, missing):
    from scion.tests.test_public_research_sessions import (
        hypothesis,
        note,
        observe,
        opened,
    )
    from scion.tests.test_research_continuity import make_controller, read

    ctrl = make_controller(tmp_path, warehouse=warehouse, link_research_notes=True)
    h = opened(ctrl)
    original = note(h, "A public measurement.")
    handoff = h.freeze_handoff(hypothesis(), [original["ref"]])
    h.close()
    root = ctrl.continuity.root
    assert predecessor_available(root)
    c = opened(ctrl, "code", handoff=handoff)
    ref = c.handoff_entries[0]["ref"]
    assert read(c, ref) == b"A public measurement."
    script = c.execute(
        {
            "action": "write_research",
            "kind": "script",
            "content": "from scion.observation.wire import emit, read_request\n"
            "emit({'inputs': len(read_request()['instance'])})\n",
        }
    )
    result = c.execute(
        {
            "action": "observe",
            "mode": "analysis",
            "script_ref": script["ref"],
            "input_refs": [ref],
            "limits": observe(c)["limits"],
        }
    )
    assert result["execution"] == "completed" and result["reason_code"] == "COMPLETED"
    if missing:
        (root.parent / ref).unlink()
    c.close()
    index = root / "index.json"
    before = index.read_bytes()
    (item,) = [
        e for e in json.loads(before)["entries"] if e["origin_ref"] == result["ref"]
    ]
    if missing:
        assert item["missing_dependencies"] == [f"missing/session-000002/{ref}"]
        assert not predecessor_available(root)
    else:
        assert item["missing_dependencies"] == []
        assert (root.parent / ref).read_bytes() == (
            root.parent / original["ref"]
        ).read_bytes()
        assert predecessor_available(root)
    assert index.read_bytes() == before
