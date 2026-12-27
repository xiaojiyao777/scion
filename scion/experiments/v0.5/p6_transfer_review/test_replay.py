"""Pure scheduling and mapping tests. No solver execution."""

from copy import deepcopy

import pytest
from inputs.orders import ROLES, generate
from pilot_plan import presentation
from replay import SIDES, remap, schedule


def test_all_assigned_slots_and_counterbalance():
    slots = {}
    for i in range(1, 13):
        block = ("cv1", "wh1", "cv2", "wh2")[(i - 1) // 3]
        cases = ["prior"] if i % 3 == 1 else [ROLES[j + 1] for j in presentation(block)]
        sources = {"base": {}} if i in (1, 7) else dict.fromkeys(SIDES)
        slots[f"slot-{i:02}"] = {"sequence": i, "cases": cases, "sources": sources}
    pairs = list(schedule(slots))
    assert len(pairs) == 68
    assert sum(len(p["transfers"]) for p in pairs) == 48
    assert pairs[0]["sides"] == ["candidate", "base"]
    assert pairs[1]["sides"] == ["base", "candidate"]
    for first, last in zip(pairs[:34], pairs[34:], strict=True):
        assert first["repeat"] == 1 and last["repeat"] == 2
        assert first["sides"] == last["sides"][::-1]
        assert first["slot"] not in ("slot-01", "slot-07")
        assert all(first[k] == last[k] for k in ("slot", "position", "case"))


@pytest.mark.parametrize("block", ("cv1", "wh1", "cv2", "wh2"))
def test_forward_and_reverse_actual_renaming(block):
    rows = {r["role"]: r for r in generate("rehearsal")["rows"] if r["block"] == block}
    slot = {
        "problem": block[:2],
        "instances": {name: r["instance"] for name, r in rows.items()},
    }

    def solution(groups):
        if block.startswith("cv"):
            return {"routes": groups}
        return {
            "vehicles": {str(i): {"order_ids": g} for i, g in enumerate(groups)},
            "assignment": {item: str(i) for i, g in enumerate(groups) for item in g},
        }

    original = solution(rows["main"]["groups"])
    before = deepcopy(original)
    iso = remap(slot, "main", "equivalent", original)
    assert iso == solution(rows["equivalent"]["groups"])
    assert remap(slot, "equivalent", "main", iso) == original
    assert remap(slot, "main", "changed", original) == before == original


def test_missing_mapping_source_never_creates_an_observation(tmp_path):
    from replay import mapped_check

    assert (
        mapped_check(tmp_path, {}, "main", "changed", None, None, False)
        == "missing_valid_source"
    )
    assert not list(tmp_path.iterdir())
    (tmp_path / "map-changed").mkdir()
    with pytest.raises(ValueError, match="unexpected cross-check"):
        mapped_check(tmp_path, {}, "main", "changed", None, None, False)


@pytest.mark.parametrize("problem", ("input", "limits", "isolation"))
def test_faulty_mapping_evidence_is_not_an_infeasible_solution(tmp_path, problem):
    from dataclasses import asdict

    from pilot_plan import save
    from replay import mapped_check
    from scion.observation.sandbox import RunLimits

    limits = RunLimits(3, 2, 256 << 20, 65536, 1 << 20)
    slot = {"instances": {"changed": {"capacity": 29}}}
    solution = {"routes": [[1]]}
    job = tmp_path / "map-changed"
    save(
        job / "input/request.json",
        {
            "instance": {"capacity": 28 if problem == "input" else 29},
            "solution": solution,
        },
    )
    cap = asdict(limits)
    if problem == "limits":
        cap["cpu_seconds"] += 1
    save(
        job / "process.json",
        {
            "limits": cap,
            "started": True,
            "returncode": 0,
            "reason_code": "ISOLATION_UNAVAILABLE"
            if problem == "isolation"
            else "COMPLETED",
        },
    )
    with pytest.raises(ValueError, match="mapping failure"):
        mapped_check(tmp_path, slot, "main", "changed", solution, limits, False)


@pytest.mark.parametrize("part", ("runner", "checker", "public", "subject"))
def test_changed_program_snapshot_is_rejected(tmp_path, part):
    from pilot_plan import save
    from replay import check_projection

    source, original, raw = [tmp_path / s for s in ("source", "first", "observed")]
    slot = {
        "sources": {"candidate": {"retained": str(source)}},
        "control": str(original),
    }
    for key in ("runner", "checker", "public", "subject"):
        if key == "subject":
            save(source / "projection/file", b"fixed")
        else:
            save(original / key / "file", b"fixed")
        save(raw / key / "file", b"changed" if part == key else b"fixed")
    with pytest.raises(ValueError, match="drift"):
        check_projection(raw, slot, "candidate")
