"""Only disposable directories, no runner or provider."""

import json
import os
import shutil

import capture
import pytest


def trial(root):
    out = root / "runs/slot-01"
    source = out / "candidate_workspaces/candidate-first"
    (source / "tests/empty").mkdir(parents=True)
    (source / "solver.py").write_bytes(b"original")
    (source / "tests/fixture").write_bytes(b"")
    (source / "__pycache__").mkdir()
    (source / "__pycache__/generated.pyc").write_bytes(b"cache")
    row = {"run_ref": out.name, "campaign_dir": str(out)}
    return capture.Capture(root, row), source


def request(watch, n, workspace):
    folder = watch.formal / f"execution-{n:06}"
    folder.mkdir(parents=True)
    path = folder / "request.json"
    path.write_text(json.dumps({"workspace": str(workspace), "seed": 77}))
    return path


def test_poll_once_per_workspace_then_native_delete(tmp_path, monkeypatch):
    watch, source = trial(tmp_path)
    watch.poll()
    first = request(watch, 1, source)
    body = first.read_bytes()
    first.write_bytes(body[:5])
    watch.poll()
    assert not watch.target.exists()
    first.write_bytes(body)
    watch.poll()
    dest = watch.target / source.name
    assert (dest / "solver.py").read_bytes() == b"original"
    assert (dest / "solver.py").stat().st_mode & 0o777 == 0o600
    assert (dest / "tests/empty").is_dir() and not (dest / "__pycache__").exists()
    assert (dest / "tests/fixture").read_bytes() == b""
    request(watch, 2, source)
    request(watch, 3, watch.out / "champions/champion_v1")
    with monkeypatch.context() as m:
        m.setattr(capture, "_tree", lambda _: pytest.fail("repeated tree read"))
        for _ in range(10):
            watch.poll()
    shutil.rmtree(source)
    report = watch.finish()
    assert report["requests"] == 3 and not report["issues"]
    assert report["purpose"] == "operator_evidence_only"
    assert not (watch.out / "public_research").exists()
    assert set(report["copies"]) == {source.name}
    item = report["copies"][source.name]
    assert item["requests"] == ["execution-000001", "execution-000002"]
    assert item["copy_matches"] and not item["original_present"]
    assert item["files"] == 2 and item["bytes"] == len(b"original")
    assert item["first_seen"] == "running"


def test_no_formal_and_exit_between_polls(tmp_path):
    watch, source = trial(tmp_path)
    assert not watch.finish()["issues"] and not watch.target.exists()
    request(watch, 1, source)
    watch.poll()
    other = source.with_name("candidate-second")
    shutil.copytree(source, other)
    request(watch, 2, other)
    report = watch.finish()
    assert not report["issues"] and report["requests"] == 2
    assert report["copies"][source.name]["first_seen"] == "running"
    assert report["copies"][other.name]["first_seen"] == "settlement"


@pytest.mark.parametrize(
    "fault,issue",
    [
        ("rewrite", "invalid_request_or_workspace"),
        ("lost_request", "request_missing"),
        ("truncated", "invalid_request_or_workspace"),
        ("skipped", "execution_sequence"),
        ("edited", "source_mismatch"),
        ("extra", "copy_inventory"),
        ("deleted", "copy_mismatch"),
        ("corrupt_after_cleanup", "copy_mismatch"),
        ("missing_before_poll", "invalid_request_or_workspace"),
    ],
)
def test_settlement_checks(tmp_path, fault, issue):
    watch, source = trial(tmp_path)
    first = request(watch, 1, source)
    if fault != "missing_before_poll":
        watch.poll()
    dest = watch.target / source.name
    if fault == "rewrite":
        first.write_text(first.read_text().replace("77", "99"))
    elif fault == "lost_request":
        shutil.rmtree(first.parent)
    elif fault == "truncated":
        first.write_text("{")
    elif fault == "skipped":
        request(watch, 3, source)
    elif fault == "edited":
        (source / "solver.py").write_bytes(b"changed!")
    elif fault == "extra":
        (watch.target / "other").mkdir()
    elif fault == "deleted":
        shutil.rmtree(dest)
    else:
        shutil.rmtree(source)
        if fault == "corrupt_after_cleanup":
            (dest / "solver.py").write_bytes(b"changed!")
    assert any(x.startswith(issue) for x in watch.finish()["issues"])


@pytest.mark.parametrize(
    "fault",
    ["wrong_root", "symlink", "hardlink", "preexisting", "incomplete", "request_link"],
)
def test_poll_stops_and_never_replaces_evidence(tmp_path, fault):
    watch, source = trial(tmp_path)
    first = request(
        watch, 1, source if fault != "wrong_root" else tmp_path / "elsewhere"
    )
    original = source / "solver.py"
    if fault == "symlink":
        (source / "alias").symlink_to(original)
    if fault == "hardlink":
        os.link(original, source / "alias")
    if fault == "preexisting":
        watch.target.mkdir(parents=True)
        (watch.target / "existing").write_text("retained")
    if fault == "incomplete":
        first.write_bytes(b"{")
        (first.parent / "result.json").write_text("{}")
    if fault == "request_link":
        first.unlink()
        first.symlink_to(original)
    with pytest.raises((OSError, ValueError)):
        watch.poll()
    assert watch.finish()["issues"]
    assert original.read_bytes() == b"original"
    if fault == "preexisting":
        assert (watch.target / "existing").read_text() == "retained"
