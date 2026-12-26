"""Operator-only observations of candidate trees before native cleanup.

These copies neither publish research materials nor establish an accepted head.
The ordinary post-run checks still require original P4 and I9 evidence.
"""

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from custody import INVALID, child, raw, require, unique


def _tree(root):
    """Read the actual files and empty directories. Skip only P4's generated cache."""
    child(root.parent, root)
    require(root.is_dir())
    pending = [root]
    entries = {}
    while pending:
        folder = pending.pop()
        for path in folder.iterdir():
            info = path.lstat()
            name = path.relative_to(root)
            if stat.S_ISDIR(info.st_mode):
                if path.name != "__pycache__":
                    entries[name] = None
                    pending.append(path)
            else:
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
                entries[name] = path.read_bytes()
    require(any(v is not None for v in entries.values()))
    return entries


def _comparison(entries):
    # Only for a byte comparison at settlement after a possible native delete.
    # Keep neither a second in-memory tree nor a persistent digest catalogue.
    return {
        k: None if v is None else hashlib.sha256(v).digest() for k, v in entries.items()
    }


class Capture:
    def __init__(self, root, row):
        ref = row["run_ref"]
        require(re.fullmatch(r"slot-[0-9]{2}", ref))
        self.out = root / "runs" / ref
        require(self.out == Path(row["campaign_dir"]))
        self.formal = self.out / "formal_execution"
        self.target = root / "operator/observed-workspaces" / ref
        self.requests = {}
        self.expected = {}
        self.copies = {}
        self.issues = []

    def _copy(self, source, at_finish):
        data = _tree(source)
        dest = child(self.target, source.name)
        if not self.copies:
            self.target.mkdir(mode=0o700, parents=True)
        # Never overwrite a previous or interrupted observation.
        dest.mkdir(mode=0o700)
        for name, body in data.items():
            path = dest / name
            if body is None:
                path.mkdir(mode=0o700)
            else:
                with os.fdopen(
                    os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as f:
                    f.write(body)
        self.expected[source] = _comparison(data)
        self.copies[source.name] = {
            "original": str(source),
            "copy": str(dest),
            "requests": [],
            "first_seen": "settlement" if at_finish else "running",
            "files": sum(v is not None for v in data.values()),
            "bytes": sum(len(v) for v in data.values() if v is not None),
        }

    def _observe(self, folder, *, final):
        # isolated_solver writes request.json directly. An incomplete JSON file
        # before staging is a normal interleaving, not a missing request yet.
        path = folder / "request.json"
        try:
            body = raw(path)
            request = json.loads(body, object_pairs_hook=unique)
        except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
            if final:
                raise
            if not (folder / "result.json").exists():
                return False
            return self._observe(folder, final=True)
        if folder.name in self.requests:
            require(body == self.requests[folder.name])
            return True
        workspace = Path(request["workspace"])
        if workspace != self.out / "champions/champion_v1":
            require(workspace.parent == self.out / "candidate_workspaces")
            require(re.fullmatch(r"candidate-[A-Za-z0-9_-]+", workspace.name))
            if workspace not in self.expected:
                self._copy(workspace, final)
            self.copies[workspace.name]["requests"].append(folder.name)
        self.requests[folder.name] = body
        return True

    def poll(self):
        """Check only the next ordinal while the command is alive."""
        while True:
            folder = self.formal / f"execution-{len(self.requests) + 1:06}"
            try:
                if not folder.exists() or not self._observe(folder, final=False):
                    return
            except INVALID:
                self.issues.append(f"capture_failed/{folder.name}")
                raise

    def finish(self):
        """Re-read the complete inventory, including any last request before exit."""
        try:
            child(self.out, self.formal)
            folders = sorted(self.formal.iterdir()) if self.formal.exists() else []
            names = {f.name for f in folders}
            if names != {f"execution-{i + 1:06}" for i in range(len(folders))}:
                self.issues.append("execution_sequence")
            for name in self.requests.keys() - names:
                self.issues.append(f"request_missing/{name}")
            for folder in folders:
                if re.fullmatch(r"execution-[0-9]{6}", folder.name):
                    try:
                        self._observe(folder, final=True)
                    except INVALID:
                        self.issues.append(
                            f"invalid_request_or_workspace/{folder.name}"
                        )
            child(self.target.parent, self.target)
            saved = (
                {p.name for p in self.target.iterdir()}
                if self.target.exists()
                else set()
            )
            if saved != self.copies.keys():
                self.issues.append("copy_inventory")
        except INVALID:
            self.issues.append("inventory_unavailable")
        for source, expected in self.expected.items():
            info = self.copies[source.name]
            try:
                info["copy_matches"] = (
                    _comparison(_tree(self.target / source.name)) == expected
                )
                require(info["copy_matches"])
            except INVALID:
                self.issues.append(f"copy_mismatch/{source.name}")
            try:
                child(self.out, source)
                info["original_present"] = source.exists()
                if info["original_present"]:
                    require(_comparison(_tree(source)) == expected)
            except INVALID:
                self.issues.append(f"source_mismatch/{source.name}")
        return {
            "purpose": "operator_evidence_only",
            "issues": self.issues,
            "requests": len(self.requests),
            "copies": self.copies,
        }
