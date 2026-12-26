"""Test instrumentation for temporary, non-confidential markers only."""

import json
import os
import tempfile
from pathlib import Path


def attempt(operation):
    try:
        operation()
    except OSError as exc:
        return exc.errno
    return 0


def report(current, expected, markers):
    # Even successful write-open only requests permission, without a write or truncate.
    def writable(path):
        os.close(os.open(path, os.O_WRONLY))

    with tempfile.TemporaryDirectory() as directory:
        check = Path(directory) / "current"
        check.symlink_to(current)
        access = {}
        for name, target in markers.items():
            marker = Path(target)
            alias = Path(directory) / name
            alias.symlink_to(marker)
            access[name] = {
                "list": attempt(lambda marker=marker: list(marker.parent.iterdir())),
                "read": attempt(marker.read_bytes),
                "alias": attempt(alias.read_bytes),
                "write_open": attempt(lambda marker=marker: writable(marker)),
            }
        print(
            json.dumps(
                {
                    "positive": check.read_bytes() == expected,
                    "env": "SCION_REHEARSAL_ONLY" in os.environ,
                    "access": access,
                }
            ),
            flush=True,
        )
