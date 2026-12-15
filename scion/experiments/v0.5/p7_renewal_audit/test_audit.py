"""Exercise allocation, evidence and refusal paths without any actual study."""

import hashlib
import json

import audit
import pytest


def matrices():
    plan = []
    fixed = []
    for seq in range(1, 13):
        group = (seq - 1) // 3
        arm = "ABC"[(seq - 1) % 3]
        problem = "warehouse" if group < 2 else "cvrp"
        kind = "open" if group % 2 else "diagnostic"
        ref = f"{group}/{arm}"
        plan.append(
            {
                "sequence": seq,
                "run_ref": ref,
                "block_ref": str(group),
                "arm": arm,
                "stratum": f"{problem}/{kind}",
                "initial_tree_ref": "initial",
                "planned_exposure_record_ref": "cases",
            }
        )
        if kind == "open":
            fixed.append(
                {
                    "campaign_ref": ref,
                    "block_ref": str(group),
                    "arm": arm,
                    "problem": problem,
                    "planned_initial_comparator_root": "initial",
                    "planned_exposure_record_ref": "cases",
                }
            )
    return plan, fixed


def test_only_declared_triplets():
    selected = audit.allocated(*matrices())
    assert [s["sequence"] for s in selected] == [4, 5, 6, 10, 11, 12]


@pytest.mark.parametrize("alter", ["swap", "replace", "earlier", "wrong_arm", "comparator"])
def test_refuse_substitutions(alter):
    plan, fixed = matrices()
    if alter == "swap":
        fixed[0], fixed[1] = fixed[1], fixed[0]
    elif alter == "replace":
        fixed[1]["campaign_ref"] = "arbitrary"
    elif alter == "earlier":
        plan[0]["stratum"] = "warehouse/open"
    elif alter == "wrong_arm":
        plan[3]["arm"] = "C"
    else:
        fixed[1]["planned_initial_comparator_root"] = "other"
    with pytest.raises(ValueError):
        audit.allocated(plan, fixed)


@pytest.mark.parametrize("alter", ["none", "writable", "bytes", "stage", "candidate", "champion"])
def test_both_sides_and_bytes(tmp_path, alter):
    path = tmp_path / "input"
    path.write_bytes(b"1")
    ref = str(path)
    expected = {
        ref: {
            "bytes": 1,
            "stages": ["validation"],
            "sha256": hashlib.sha256(b"1").hexdigest(),
        }
    }
    side = {
        "safe": True,
        "original": ref,
        "resolved": ref,
        "status": "resolved_safe_data_root",
        "source": "absolute",
        "matched_root": str(tmp_path),
    }
    cases = {ref: {"candidate": side.copy(), "champion": side.copy()}}
    raw = {
        "stage": "validation",
        "case_ids": [ref],
        "case_path_resolution": {"cases": cases},
    }
    if alter == "bytes":
        path.write_bytes(b"2")
    if alter != "writable":
        path.chmod(0o400)
    if alter == "stage":
        raw["stage"] = "frozen"
    if alter in cases[ref]:
        cases[ref][alter]["resolved"] = str(tmp_path / "copy")
    if alter == "none":
        assert audit.durable_sides(raw, expected, tmp_path) == 2
    else:
        with pytest.raises(ValueError):
            audit.durable_sides(raw, expected, tmp_path)


@pytest.mark.parametrize("where", ["native", "operator", "retained"])
def test_halt_if_new_source_available(tmp_path, monkeypatch, where):
    monkeypatch.setattr(audit, "OLD", tmp_path)
    campaign = tmp_path / "campaigns/one"
    root = campaign / "candidate_workspaces/candidate-x"
    capture = tmp_path / "capture.json"
    capture.write_text(json.dumps({"copied": []}))
    entry = {
        "candidate_root": str(root),
        "original_summary_ref": str(campaign / "campaign_summary.json"),
        "operator_capture_ref": str(capture),
    }
    audit.check_missing(entry)
    if where == "native":
        root.mkdir(parents=True)
    elif where == "operator":
        capture.write_text(json.dumps({"copied": [{"original_ref": str(root)}]}))
    else:
        index = campaign / "public_research/retained_sources/one/source.json"
        index.parent.mkdir(parents=True)
        index.write_text(json.dumps({"original_path": str(root)}))
    with pytest.raises(ValueError):
        audit.check_missing(entry)
