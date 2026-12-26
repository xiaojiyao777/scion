"""Read-only checks with synthetic files. No study, solver or private panel."""

import hashlib
import io
import os
import tarfile

import history
import nominate
import population
import postrun
import pytest


def test_segment_moves_outputs_only():
    root, segment = postrun.ROOT, postrun.SEGMENT
    campaign = str(root / "campaigns/166-block-0056-B")
    program = {
        "sequence": 166,
        "campaign_dir": campaign,
        "operator_log_root": str(root / "logs/166"),
        "operator_source_retention_root": str(root / "retention/166"),
        "environment": {"TMPDIR": str(root / "tmp"), "DATA": str(root / "inputs")},
        "argv": ["--campaign", campaign, "--source-tree", str(root / "source")],
    }
    amended = postrun.shifted(program, 1)
    assert amended["original_sequence"] == program["sequence"] == 166
    assert amended["sequence"] == 1
    assert amended["argv"][1] == str(segment / "campaigns/166-block-0056-B")
    assert amended["environment"]["DATA"] == program["environment"]["DATA"]
    assert amended["argv"][-1] == program["argv"][-1]


def memory_view(root, *, digest=None, unsafe=False):
    data = b"ordinary test source"
    content = io.BytesIO()
    with tarfile.open(mode="w", fileobj=content) as f:
        for name, payload in [("solver", None), ("solver/main.py", data)]:
            item = tarfile.TarInfo(name)
            item.uid, item.gid = os.getuid(), os.getgid()
            item.mode = 0o500
            item.type = tarfile.DIRTYPE if payload is None else tarfile.REGTYPE
            if unsafe and payload:
                item.type = tarfile.SYMTYPE
            item.size = len(payload or b"")
            f.addfile(item, io.BytesIO(payload or b""))
    manifest = {
        "roots": ["solver"],
        "review_roots": [],
        "entries": [
            ("solver", 0o500, 0, None, None),
            ("solver/main.py", 0o500, 0, len(data), digest or hashlib.sha256(data).hexdigest()),
        ],
    }
    content.seek(0)
    with tarfile.open(mode="r|", fileobj=content) as stream:
        return nominate.source_view(root, manifest, stream)


def test_original_paths_and_byte_semantics(tmp_path):
    online = tmp_path / "original"
    online.mkdir()
    (online / "main.py").write_bytes(b"ordinary test source")
    source = memory_view(tmp_path)
    archived = source(tmp_path / "solver")
    assert postrun.driver.sources_equal(online, archived)
    reader = postrun.module(postrun.p7.__file__)
    reader.Path = source
    assert reader.source_byte_check(online, archived, (tmp_path,)) == "matches"
    (online / "main.py").write_bytes(b"different")
    assert reader.source_byte_check(online, archived, (tmp_path,)) == "differs"
    assert reader.source_byte_check(online, tmp_path / "other", (tmp_path,)) == "unavailable"
    assert not (tmp_path / "solver").exists()


def test_reject_mismatched_untrusted_or_ambiguous_volume(tmp_path):
    with pytest.raises(ValueError, match="bytes differ"):
        memory_view(tmp_path, digest="invalid")
    with pytest.raises(ValueError, match="volume entry"):
        memory_view(tmp_path, unsafe=True)
    (tmp_path / "solver").mkdir()
    with pytest.raises(ValueError, match="ambiguous"):
        memory_view(tmp_path)


def test_prior_index_must_name_actual_file(tmp_path):
    index = tmp_path / "archived-index.json"
    case = tmp_path / "input"
    case.touch()
    history.check_index(index, case, {"entries": [{"ref": "input"}]})
    with pytest.raises(ValueError, match="does not name"):
        history.check_index(index, case, {"entries": [{"ref": "other"}]})


def test_cannot_reallocate_or_duplicate_a_comparison():
    nomination = {"sequence": 1, "campaign_ref": "one", "nomination_status": "nominated", "reserved": False}
    assert population.dispositions([], [nomination])[0]["confirmation_status"] == "not_allocated"
    with pytest.raises(ValueError, match="substitute"):
        population.dispositions([{"sequence": 1}], [nomination])
    with pytest.raises(ValueError, match="substitute"):
        population.dispositions([{"sequence": 1}] * 2, [{**nomination, "reserved": True}])


def test_recheck_never_replaces_existing_result(tmp_path, monkeypatch):
    monkeypatch.setattr(postrun, "OUT", tmp_path.resolve())
    postrun.write("report.json", {"a": 1})
    postrun.write("report.json", {"a": 1})
    with pytest.raises(ValueError, match="replay differs"):
        postrun.write("report.json", {"a": 2})
    with pytest.raises(ValueError, match="unsafe"):
        postrun.write("../other.json", {"a": 2})
