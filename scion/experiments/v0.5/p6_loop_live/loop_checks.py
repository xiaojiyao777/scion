"""Offline qualification and evaluator-only exposure accounting. No network access."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from loop_study import HERE, study


def check_frozen_tree(folder, case, role):
    """Verify both native process trees and the public solver against this frozen source."""
    import handoff_plan as h

    key = case["key"]
    old = h.original(key).parent / "observation-000001"
    for part in ("runner", "checker"):
        expected = h.files(old / part)
        transport = Path("scion/observation/wire.py")
        runner = (
            Path("scion/problems")
            / ("cvrp" if key == "cv" else "warehouse_delivery")
            / "public_runner.py"
        )
        for name in [transport, runner] if part == "runner" else [transport]:
            assert name in expected
            expected[name] = (h.SOURCE / "scion" / name).read_bytes()
        assert h.files(folder / part) == expected, part
    names = h.read(folder / "source_files.json")
    assert sorted(names) == sorted(h.read(old / "source_files.json"))
    source = h.files(h.fixture(key) / "tree")
    assert role in ("current", "base")
    assert h.files(folder / "subject") == {Path(n): source[Path(n)] for n in names}
    assert (
        h.read(folder / "input/request.json")["subject_output_bytes"]
        == h.read(folder / "record.json")["usage"]["subject"]["limits"]["output_bytes"]
    )
    return True, {}


def hc(h, *, execute=False):
    # Use the older scripted H/C workflow only for scripted local responses.
    # Its fixed four-row aggregate is inapplicable here.
    sys.path.insert(0, str(HERE.parent / "p6_choice_live"))
    import measurements
    from qualify import exercise

    home = h.OFFLINE / "hc"
    if execute:
        home.mkdir(exist_ok=True)
        assert not (home / "passed.json").exists()
    results = {}
    for row in h.plan()["sequential_runs"]:
        ref = row["run_ref"]
        if execute and not (home / ref).exists():
            exercise(h, row, False)
        with patch.object(measurements, "check_tree", check_frozen_tree):
            results[ref] = exercise(h, row, True)
        if execute:
            print(ref, results[ref]["current"], results[ref]["base"], flush=True)
    totals = {
        part: sum(row["usage"]["started_" + part] for row in results.values())
        for part in ("subjects", "checkers", "analyses")
    }
    assert len(results) == 8 and totals == {"subjects": 16, "checkers": 16, "analyses": 0}
    report = dict(totals, status="passed", provider_calls=0, formal_stages=0, rows=results)
    if execute:
        h.save(home / "passed.json", report)
    return report


def exposure(h, after):
    import preview

    report = preview.exposure(after)
    if not after:
        from p6_focus_live import exposure_check as check

        panel = check.history.sealed_reader().evaluator()
        parser = panel.normalize_module()
        report["additional_public_inputs"] = {}
        for name, count in [
            ("handoff-sol62-20261214", 4),
            ("choice-sol62-20261214", 4),
            ("segment-review-20261226", 300),
        ]:
            logs = h.base.STUDIES / ("v05-p6-" + name) / "operator/execution"
            assert (logs / "batch-terminal.json").is_file()
            rows = h.read(logs / "results.json")["dispositions"]
            assert len(rows) == count and all(r["disposition"] != "not_run" for r in rows)
            # Only named, restored public input files in the terminal ledger.
            materials = set()
            for row in rows:
                folder = Path(row["terminal_ref"]).parent
                assert folder.is_relative_to(h.base.STUDIES) and folder.is_dir()
                materials.update((folder / "public_research/materials").glob("*.input"))
            assert materials
            old = panel.keys_for_paths(materials, parser)
            for key, case in h.cases().items():
                path = h.fixture(key) / "tree" / h.base.FIXTURES[case["problem"]]
                keys = panel.keys_for_paths([path], parser)
                assert old and keys and keys.isdisjoint(old)
            report["additional_public_inputs"][name] = len(materials)
    h.save(h.PRIVATE / ("postrun-exposure.json" if after else "preflight-exposure.json"), report)
    print(report["groups"], len(report["unrecognized"]), report["historical_gaps"])
    assert not any(report["matches"].values()) and not report["unrecognized"]


def main(h, command):
    import scion.cli.main

    assert Path(scion.cli.main.__file__).is_relative_to(h.SOURCE)
    os.chdir(h.SOURCE)
    if command == "hc":
        hc(h, execute=True)
    elif command == "first":
        import preview_loop

        preview_loop.preview(h, h.plan())
    else:
        exposure(h, command == "after")


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in (["first"], ["hc"], ["before"], ["after"]):
        raise SystemExit("first | hc | before | after")
    os.umask(0o077)
    with study() as selected:
        main(selected, sys.argv[1])
