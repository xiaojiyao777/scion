import json
from pathlib import Path

import loop_study as study
from tools.p6_shared_proxy import guarded_options


def test_single_intervention_and_balance():
    assert study.allocation() == [
        ("cv", "D"),
        ("wh", "A"),
        ("cv", "C"),
        ("wh", "B"),
        ("cv", "B"),
        ("wh", "C"),
        ("cv", "A"),
        ("wh", "D"),
    ]
    a, b, c, d = [study.config({}, arm) for arm in "ABCD"]
    assert dict(a, checker_readback=True) == b == c
    assert dict(c, read_research_set=True) == d
    assert all(f["bounded_subject_diagnostics"] and not f["script_readback"] for f in (a, b, c, d))


def test_plan_and_budget(monkeypatch):
    def fake_inputs():
        return {Path("grouped.json"): b"{}"}

    monkeypatch.setattr(study, "ORIGINAL_INPUTS", fake_inputs)
    with study.study() as h:

        def mock_read(_):
            return {
                "model_policy": {"requested": h.base.MODEL},
                "sequential_runs": [
                    {
                        "pair": k,
                        "role": "empty",
                        "run_ref": "fake",
                        "argv": [
                            "python",
                            "-B",
                            "-m",
                            "scion.cli.main",
                            "run",
                            "--provider-call-cap",
                            "96",
                            "--formal-stage-limit",
                            "0",
                            "--public-research",
                            str(h.PRIOR / "inputs/grouped.json"),
                            "--provider-transient-retries",
                            "0",
                            "--stop-on-proxy-unavailable",
                        ],
                    }
                    for k in ("cv", "wh")
                ],
            }

        monkeypatch.setattr(h, "read", mock_read)
        data = h.plan()
        assert set(h.labels().values()) == {r["run_ref"] for r in data["sequential_runs"]}
        assert data["ceiling"]["physical_calls"] == 1152
        assert data["ceiling"]["outer_wall_seconds"] == 28800
        assert data["ceiling"]["formal_evaluated_rounds"] == 8
        for row in data["sequential_runs"]:
            opts = guarded_options(row["argv"])
            assert ("--research-materials" in opts) == row["imported"] == (row["arm"] in ("C", "D"))
            assert json.loads(
                h.inputs()[Path(opts["--public-research"]).relative_to(h.ROOT / "inputs")]
            ) == study.config({}, row["arm"])
