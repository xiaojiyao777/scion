"""Run a single declared suite inside the formal verification sandbox."""

import json
import os
from pathlib import Path

import pytest


class _Summary:
    def __init__(self):
        self.collected = self.passed = self.skipped = self.failed = 0
        self.collection_errors = 0

    def pytest_collection_finish(self, session):
        self.collected = len(session.items)

    def pytest_collectreport(self, report):
        if report.failed:
            self.collection_errors += 1

    def pytest_runtest_logreport(self, report):
        if report.failed:
            self.failed += 1
        elif report.skipped:
            self.skipped += 1
        elif report.when == "call":
            self.passed += 1


def main():
    fd = int(os.environ.pop("SCION_OBSERVATION_RESULT_FD"))
    suite = Path("/input/suite").read_text(encoding="utf-8")
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    summary = _Summary()
    status = pytest.main(
        [
            f"/subject/{suite}",
            "--rootdir=/subject",
            "--confcutdir=/subject",
            "--basetemp=/scratch/pytest",
            "--log-file=/scratch/pytest.log",
            "-p",
            "no:cacheprovider",
            "-q",
            "--tb=no",
            "--no-header",
            "--capture=no",
        ],
        plugins=[summary],
    )
    os.write(fd, json.dumps(vars(summary)).encode("ascii"))
    os.close(fd)
    return int(status)


if __name__ == "__main__":
    raise SystemExit(main())
