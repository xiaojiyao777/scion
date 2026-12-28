"""Off-line freeze tests. No external model, campaign or solver is started."""

import json
import sys
from pathlib import Path

import pytest
from p6_decision_pilot import inputs


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    dependencies = (inputs.FORMAL, inputs.PILOT, inputs.E2)
    if sys.executable != inputs.PYTHON or not all(p.is_dir() for p in dependencies):
        pytest.skip("station-specific archived P6 inputs and Python required")
    root = tmp_path_factory.mktemp("pilot")
    plan = inputs.prepare(root)
    assert plan == read(root / "run-plan.json")
    assert all(not (root / p).exists() for p in ("operator", "runs"))
    return root


def test_render_is_private_and_exclusive(frozen, tmp_path):
    public = tmp_path / "public"
    public.mkdir()
    public.chmod(0o755)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(private, target_is_directory=True)
    for root in (frozen, public, alias):
        with pytest.raises(ValueError, match="new private root"):
            inputs.prepare(root)
    assert not list(private.iterdir()) and not list(public.iterdir())


def test_realized_ledger(frozen):
    from p6_decision_offline import matrix
    from tools import p6_mechanism_study as study

    plan = read(frozen / "run-plan.json")
    assert plan["framework_git_revision"] == inputs.REV
    declaration = read(frozen / "declaration.json")
    ledger = study.verify(declaration, read(frozen / "assignment.json"))
    assert ledger["require_semantic_reconciliation"] is True
    _, offline, settings = matrix.prepare()
    assert plan["ceiling"] == offline["ceiling"]
    rows = plan["sequential_runs"]
    assert len(rows) == len({r["campaign_dir"] for r in rows}) == 24
    assert len(declaration["tasks"]) == 6
    for task in declaration["tasks"]:
        assert read(Path(task["question_ref"]))["observations"] == []
        exposure = read(Path(task["exposure_record_ref"]))
        assert (
            exposure["material_imports"] == exposure["research_history_imports"] == []
        )
        assert Path(task["reference_ref"]).is_relative_to(frozen / "private")
    assert len(read(frozen / "private/e2.json")["case_records"]) == 8
    for row, current, old in zip(rows, ledger["runs"], offline["runs"], strict=True):
        assert all(row[k] == v for k, v in current.items())
        assert all(row[k] == old[k] for k in ("stratum", "task_ref", "arm", "budget"))
        assert row["run_ref"].startswith(frozen.name + "/")
        assert row["imported"] is False
        argv = row["argv"]
        assert argv[-2:] == ["--isolate-formal", "--stop-on-proxy-unavailable"]
        args = dict(zip(argv[5:-2:2], argv[6:-2:2], strict=True))
        assert args["--run-intent"] == "formal_target"
        assert args["--rounds"] == "4" and args["--provider-transient-retries"] == "0"
        assert args["--source-tree"] == row["initial_tree_ref"]
        assert (
            read(Path(args["--research-input"]))["current_question"] == row["question"]
        )
        assert read(Path(args["--public-research"])) == settings[old["run_ref"]]
        assert not any(str(frozen / "private") in s for s in argv)
        assert row["environment"]["SCION_MODEL"] == "gpt-6.2-sol"
        assert "SCION_API_KEY" not in row["environment"]
        assert (
            row["environment"]["PYTHONPATH"] == f"{frozen}/source/scion:{frozen}/source"
        )


def test_case_coverage_and_stage_reachability(frozen):
    grid = read(frozen / "private/grid.json")
    for problem, count, n_grids, minimum in (
        ("cvrp", 25, 8, 4),
        ("warehouse", 47, 10, 3),
    ):
        entry = grid[problem]
        assert entry["formal_inputs"] == entry["exclusions_per_tree"] == count
        assert entry["diagnostics_checked"] == 2
        assert entry["public_fixture_paths"]
        folder = frozen / "inputs" / problem / "formal-data"
        for tier, seconds in (("diagnostic", 1), ("open", 5)):
            config = entry["configurations"][tier]
            assert config["minimum_evaluated_rounds"] == minimum
            assert len(config["grids"]) == n_grids
            for g in config["grids"].values():
                assert g["seeds"] and g["cases"] and g["seconds"] == seconds
                assert all(Path(p).is_relative_to(folder) for p in g["cases"])
        assert all(
            p.stat().st_mode & 0o777 == 0o400 for p in folder.rglob("*") if p.is_file()
        )


@pytest.mark.parametrize(
    "name",
    [
        "source/scion/tools/p6_shared_proxy.py",
        "inputs/cvrp/split.yaml",
        "inputs/open-C.json",
        "questions/warehouse-01.json",
        "private/references/open-warehouse.json",
        "private/grid.json",
        "run-plan.json",
    ],
)
def test_frozen_bytes(frozen, name):
    path = frozen / name
    raw = path.read_bytes()
    try:
        path.write_bytes(raw + b" ")
        with pytest.raises(ValueError, match="changed study input|formal layout drift"):
            inputs.verify(frozen)
    finally:
        path.write_bytes(raw)


def test_reject_extra_input_and_alias(frozen, tmp_path):
    path = frozen / "questions/extra.json"
    target = frozen / "inputs/diagnostic-B.json"
    try:
        path.symlink_to(target)
        with pytest.raises(ValueError, match="unexpected runtime input"):
            inputs.verify(frozen)
        path.unlink()
        path.write_bytes(b"{}")
        with pytest.raises(ValueError, match="unexpected runtime input"):
            inputs.verify(frozen)
    finally:
        path.unlink(missing_ok=True)
    alias = tmp_path / "linked"
    try:
        alias.hardlink_to(target)
        with pytest.raises(ValueError, match="invalid input path"):
            inputs.verify(frozen)
    finally:
        alias.unlink(missing_ok=True)


def test_operator_files_are_out_of_band(frozen):
    (frozen / "operator").mkdir()
    (frozen / "private/blind-slot-allocation.json").write_bytes(b"[]")
    assert inputs.verify(frozen) == read(frozen / "run-plan.json")


def test_reject_writable_formal_data(frozen):
    case = next((frozen / "inputs/cvrp/formal-data").rglob("*.vrp"))
    try:
        case.chmod(0o600)
        with pytest.raises(ValueError, match="writable formal input"):
            inputs.verify(frozen)
    finally:
        case.chmod(0o400)
