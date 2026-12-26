"""I8e. Synthetic child-process markers. No credentials or live studies."""

import json
import os
from types import SimpleNamespace

import pytest
from run_fixed_candidate_funnel import FreshCopyRunner, ResourceEnvelope
from scion.runtime.subprocess_runner import (
    LocalSubprocessRunner,
    _build_clean_env,
    _effective_scion_env,
)
from scion.verification.tests import check_regression_tests, check_unit_tests

FORBIDDEN = (
    "SCION_API_KEY",
    "SCION_BASE_URL",
    "SCION_MODEL",
    "SCION_REASONING_EFFORT",
    "SCION_CUSTOM_TOKEN",
    "SCION_CVRP_DATA_ROOT_BACKUP",
    "SCION_REHEARSAL_ONLY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "HOST_PRIVATE",
)
ROOTS = {
    "SCION_PROBLEM_DATA_ROOT": "/simulation/example",
    "SCION_OTHER_DATA_ROOT": "/simulation/other",
}
MARKER = "test-marker-not-a-credential"


@pytest.fixture
def markers(monkeypatch):
    # Always test a controlled parent. Keep only the executable search path.
    monkeypatch.setattr(
        os,
        "environ",
        {
            "PATH": os.defpath,
            **ROOTS,
            "SCION_SELECTED_SURFACE": "stale",
            **dict.fromkeys(FORBIDDEN, MARKER),
        },
    )


def test_effective_runtime_values_do_not_depend_on_provider(markers):
    effective = _effective_scion_env(" active ")
    assert effective == {**ROOTS, "SCION_SELECTED_SURFACE": "active"}
    assert _effective_scion_env(None) == ROOTS
    assert _effective_scion_env("  ") == ROOTS
    before = _build_clean_env()
    os.environ["SCION_API_KEY"] = "another-synthetic-marker"
    assert _build_clean_env() == before
    assert _effective_scion_env("active") == effective
    os.environ["SCION_OTHER_DATA_ROOT"] = "/simulation/changed"
    assert _effective_scion_env("active") != effective


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("surface", [None, "solver_design"])
def test_solver_environment(markers, tmp_path, fixed, surface):
    subject = tmp_path / "subject"
    subject.mkdir()
    (subject / "solver.py").write_text(
        f"""import json, os, sys
from pathlib import Path
payload = {{
    "feasible": True, "objective": {{}},
    "blocked": not any(k in os.environ for k in {FORBIDDEN!r}),
    "roots": all(os.getenv(k) == v for k, v in {ROOTS!r}.items()),
    "surface": os.getenv("SCION_SELECTED_SURFACE") == {surface!r},
    "fixed_seed": os.getenv("PYTHONHASHSEED") == "0",
}}
Path(sys.argv[sys.argv.index("--output") + 1]).write_text(json.dumps(payload))
"""
    )
    if fixed:
        runner = FreshCopyRunner(
            tmp_path,
            ResourceEnvelope(
                max_solver_subprocesses=1,
                nominal_subject_seconds=1,
                guarded_subject_seconds=6,
                max_time_limit_sec=1,
                timeout_guard_sec=5,
                outer_hardwall_sec=10,
                fallback_time_limit_sec=1,
                memory_mb=512,
            ),
        )
    else:
        runner = LocalSubprocessRunner()
    result = runner.run_solver(
        workdir=str(subject),
        instance_path=str(tmp_path / "example"),
        seed=1,
        time_limit_sec=1,
        registry_path=str(subject / "registry.yaml"),
        selected_surface=surface,
    )
    assert result.success
    assert result.output.solution_payload == {
        "blocked": True,
        "roots": True,
        "surface": True,
        "fixed_seed": True,
    }
    assert os.environ["SCION_API_KEY"] == MARKER
    assert MARKER not in json.dumps(result.output.to_raw_mapping())


@pytest.mark.parametrize("verify", [check_unit_tests, check_regression_tests])
def test_verification_environment(markers, tmp_path, verify):
    subject = tmp_path / "subject"
    subject.mkdir()
    (subject / "sample_component.py").write_text("VALUE = 91")
    test = tmp_path / "test_component.py"
    test.write_text(
        f"""import os
from sample_component import VALUE

def test_component():
    assert VALUE == 91
    assert not any(k in os.environ for k in {FORBIDDEN!r})
    assert all(os.getenv(k) == v for k, v in {ROOTS!r}.items())
    assert "SCION_SELECTED_SURFACE" not in os.environ
    assert os.getenv("PYTHONHASHSEED") == "0"
"""
    )
    spec = SimpleNamespace(
        root_dir=str(tmp_path), unit_test_path=test.name, regression_test_path=test.name
    )
    result = verify(spec, None, str(subject))
    assert result.passed and result.detail == "all tests passed"
    assert os.environ["SCION_API_KEY"] == MARKER
