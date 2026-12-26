"""I7. Probe only temporary markers through the real public analysis sandbox."""

import errno
import json
import shutil
from pathlib import Path

from scion.observation.sandbox import ObservationSandbox, RunLimits

OBSERVATION = Path(__file__).resolve().parents[1] / "observation"
PROBE = """
from pathlib import Path
from scion.observation.wire import emit, read_request


def attempt(operation):
    try:
        operation()
    except OSError as error:
        return error.errno
    return 0


# A real successful read in this process also checks that aliases themselves work.
public = Path("/scratch/public-alias")
public.symlink_to("/public/control")
response = {"control": public.read_text(), "probes": {}}
for label, filename in read_request()["targets"].items():
    marker = Path(filename)
    alias = Path("/scratch") / label
    alias.symlink_to(marker)
    response["probes"][label] = {
        "list": attempt(lambda: list(marker.parent.iterdir())),
        "read": attempt(marker.read_bytes),
        "alias": attempt(alias.read_bytes),
        "write": attempt(lambda: marker.write_bytes(b"unexpected change")),
    }
emit(response)
"""


def test_i7_public_analysis_cannot_reach_temporary_evaluator_files(tmp_path):
    # Keep even the problem fixtures out of this minimal analysis-only mount.
    analysis = tmp_path / "analysis"
    runtime, inputs = analysis / "runner", analysis / "input"
    public, subject = analysis / "public", analysis / "subject"
    support = runtime / "scion/observation"
    for directory in (support, inputs, public, subject):
        directory.mkdir(parents=True)
    shutil.copyfile(OBSERVATION / "bootstrap.py", runtime / "bootstrap.py")
    shutil.copyfile(OBSERVATION / "wire.py", support / "wire.py")
    (inputs / "analysis.py").write_text(PROBE)
    targets = {label: tmp_path / "evaluator" / label / "marker" for label in ("inputs", "results")}
    for marker in targets.values():
        marker.parent.mkdir(parents=True)
    (inputs / "request.json").write_text(json.dumps({"targets": targets}, default=str))

    sandbox = ObservationSandbox()
    for phase in ("before", "sealed"):
        control = f"public-{phase}"
        (public / "control").write_text(control)
        expected = {k: f"temporary-{k}-{phase}".encode() for k in targets}
        for label, marker in targets.items():
            marker.write_bytes(expected[label])
            if phase == "sealed":
                marker.chmod(0o400)
        assert {key: file.read_bytes() for key, file in targets.items()} == expected

        result = sandbox.run(
            subject=subject,
            runtime=runtime,
            inputs=inputs,
            module="",
            mode="analysis",
            limits=RunLimits(
                wall_seconds=5,
                cpu_seconds=2,
                memory_bytes=256 * 1024**2,
                output_bytes=4096,
                scratch_bytes=1024**2,
            ),
        )
        assert {key: file.read_bytes() for key, file in targets.items()} == expected
        assert result.started and result.returncode == 0 and result.reason_code == "COMPLETED", (
            result.reason_code
        )
        assert not result.stdout and not result.stderr
        report = json.loads(result.result)
        assert report["control"] == control and report["probes"].keys() == targets.keys()
        for outcomes in report["probes"].values():
            assert set(outcomes) == {"list", "read", "alias", "write"}
            assert set(outcomes.values()) <= {errno.ENOENT, errno.EACCES, errno.EPERM, errno.EROFS}
        print(phase, report["probes"])
