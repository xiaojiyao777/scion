"""No generation or solver calls. Test both authority and chronology failures."""

import json

import pytest
from p6_decision_offline.matrix import prepare as matrix
from p6_decision_pilot.review_prepare import prepare, verify


@pytest.fixture
def pilot(tmp_path):
    declaration, assignment, _ = matrix()
    (tmp_path / "private").mkdir()
    runs = [
        {**row, "campaign_dir": str(tmp_path / f"runs/slot-{n:02d}")}
        for n, row in enumerate(assignment["runs"], 1)
    ]
    for name, data in (
        ("assignment", assignment),
        ("declaration", declaration),
        ("run-plan", {"sequential_runs": runs}),
    ):
        (tmp_path / f"{name}.json").write_text(json.dumps(data))
    return tmp_path


def test_review_preparation(pilot):
    prepare(pilot)
    slots = verify(pilot)
    assert len(slots) == len({row["original_run_path"] for row in slots}) == 24
    for name in ("initial-form", "decision-form"):
        entries = json.loads((pilot / f"private/{name}.json").read_bytes())["slots"]
        assert [r["blind_ref"] for r in entries] == [s["blind_ref"] for s in slots]
        assert all("run_ref" not in r and not r["reviewer_ref"] for r in entries)
    assert "<!-- chair -->" not in (pilot / "private/claim-anchor-guide.md").read_text()
    with pytest.raises(ValueError, match="already exist"):
        prepare(pilot)


@pytest.mark.parametrize(
    "item", ["blind-slot-allocation", "initial-form", "decision-form", "review-policy"]
)
def test_reject_changed_material(pilot, item):
    prepare(pilot)
    source = pilot / f"private/{item}.json"
    raw = json.loads(source.read_bytes())
    if item == "review-policy":
        raw["labels"]["seed"] += 1
    elif item == "blind-slot-allocation":
        raw[0]["run_ref"] = raw[1]["run_ref"]
    else:
        raw["slots"][0]["reviewer_ref"] = "leak"
    source.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="changed"):
        verify(pilot)


def test_chronology(pilot):
    source = pilot / "run-plan.json"
    raw = json.loads(source.read_bytes())
    raw["sequential_runs"].reverse()
    source.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="run order"):
        prepare(pilot)
    assert not list((pilot / "private").iterdir())
