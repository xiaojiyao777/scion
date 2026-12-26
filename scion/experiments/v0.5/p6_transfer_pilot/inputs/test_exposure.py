"""Faults in a minimal rehearsal projection. No historical data needed."""

import json
from copy import deepcopy
from random import Random

import exposure_check
import pytest

from . import orders


@pytest.fixture
def staged(tmp_path):
    batch = orders.generate("rehearsal")
    for block, group in orders.public_inputs(batch, "rehearsal").items():
        for phase in ("prior", "current"):
            fixture = tmp_path / "fixtures" / block / phase
            data = fixture / "tree/data"
            (data / "research").mkdir(parents=True)
            support = exposure_check.SUPPORT[group["problem"]]
            (fixture / "problem-v1.yaml").write_text(
                json.dumps(
                    {
                        "canary_case_path": "data/" + support[1] + ".json",
                        "development_regression_test_support_paths": ["data/" + support[0] + ".json"],
                    }
                )
            )
            for name in support:
                (data / f"{name}.json").write_text("{}")
            cases = group[phase]
            if phase == "current":
                Random(f"presentation/2026122619/{block}").shuffle(cases)
            for i, case in enumerate(cases, 1):
                (data / f"research/{i:02d}.json").write_bytes(orders._raw(case))
    return batch


@pytest.mark.parametrize("fault", ["swap", "extra", "alias", "format", "missing", "test_file"])
def test_staged_files_and_order_are_exact(tmp_path, staged, fault):
    public = orders.public_inputs(staged, "rehearsal")
    assert len(list(exposure_check._fixtures(tmp_path, public))) == 32
    directory = tmp_path / "fixtures/wh2/current/tree/data/research"
    first = directory / "01.json"
    second = directory / "02.json"
    if fault == "swap":
        raw = first.read_bytes()
        first.write_bytes(second.read_bytes())
        second.write_bytes(raw)
    elif fault == "extra":
        (directory / "05.json").write_text("{}")
    elif fault == "alias":
        file = tmp_path / "alias.json"
        first.rename(file)
        first.symlink_to(file)
    elif fault == "format":
        first.write_bytes(first.read_bytes() + b" ")
    elif fault == "missing":
        first.unlink()
    else:
        (directory.parent / "instance_small_3.json").unlink()
    with pytest.raises((OSError, ValueError)):
        list(exposure_check._fixtures(tmp_path, public))


@pytest.mark.parametrize("fault", ["equivalent", "unknown", "ok"])
def test_exposures_are_checked_and_old_gaps_stay_unknown(tmp_path, staged, fault, monkeypatch):
    monkeypatch.setattr(exposure_check, "_fixtures", lambda *args: [])
    monkeypatch.setattr(exposure_check, "_formal", lambda *args: [])
    monkeypatch.setattr(exposure_check, "_public", lambda *args: [])
    value = deepcopy(staged["rows"][1]["instance"])
    for node in value["nodes"]:
        node["x"] += 1
    if fault == "unknown":
        value.pop("capacity")
    if fault == "ok":
        value["capacity"] += 1
    monkeypatch.setattr(exposure_check, "_balanced", lambda *args: [value])
    if fault == "ok":
        result = exposure_check.audit(tmp_path, staged)
        assert result["global_history"] == "unverified"
        assert result["historical_gaps"] == 268
        assert result["positions"] == 20 and result["distinct_keys"] == 16
        assert json.loads(json.dumps(result)) == result
    else:
        with pytest.raises((ValueError, KeyError)):
            exposure_check.audit(tmp_path, staged)
