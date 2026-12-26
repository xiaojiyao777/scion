"""Fixed child entry, copied into each formal sandbox and never run by the host."""

import json
import os
import runpy
import sys
from pathlib import Path


def main():
    invocation = json.loads(Path("/runtime/arguments.json").read_bytes())
    fd = int(os.environ.pop("SCION_OBSERVATION_RESULT_FD"))
    if invocation["surface"]:
        os.environ["SCION_SELECTED_SURFACE"] = invocation["surface"]
    os.chdir("/subject")
    result = "/scratch/result.json"
    sys.argv = ["/subject/solver.py", *invocation["args"], "--output", result]
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise
    # No path from this process is ever opened on the host.
    with os.fdopen(fd, "wb") as out, open(result, "rb") as stream:
        while chunk := stream.read(65536):
            out.write(chunk)


if __name__ == "__main__":
    main()
