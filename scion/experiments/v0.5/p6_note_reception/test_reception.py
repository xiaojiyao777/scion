"""Reject misleading evidence on disposable copies of the scripted controls."""

import json
import os
import shutil
from pathlib import Path

import pytest
from tools.p6_loop_evidence import timeline

from . import evidence, natural, replay


@pytest.mark.parametrize("study,slot,first,stop,end", natural.CASES)
def test_natural_scope(study, slot, first, stop, end):
    root = natural.ROOT / f"v05-p6-{study}/runs/slot-{slot:02d}"
    if not root.exists():
        pytest.skip("requires retained local records")
    row = natural.audit(root, first, stop, end)
    assert row["offered_same_turn"] == row["public_c_notes"] == 0
    assert row["handoff_notes"] == int(slot != 6)
    assert row["successor_requests"] == end - stop and row["conditional_use"] is None


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    if not evidence.SOURCE.exists():
        pytest.skip("requires retained local scripted materials")
    folder = os.environ.get("SCION_RECEPTION_RECORDS")
    if folder:
        return Path(folder)
    root = tmp_path_factory.mktemp("paired")
    for problem in evidence.PROBLEMS:
        replay.check_pair(root, problem, create=True)
    return root


@pytest.mark.parametrize("problem,extra", [("cvrp", 439), ("warehouse", 405)])
def test_only_judgment_differs(records, problem, extra):
    arms = replay.check_pair(records, problem)
    off, on = sorted(arms, key=lambda arm: arm["visible"])
    assert on["entries"] == off["entries"] + 1
    assert on["bytes_read"] - off["bytes_read"] == extra
    assert on["common_reads"] == off["common_reads"] == 10
    assert off["note_received"] is None
    assert on["note_received"] == on["explanation"] == 12
    assert on["conclusion"] == off["conclusion"] + 1 == 13


@pytest.mark.parametrize(
    "bad",
    ["missing", "replacement", "source", "dependency", "backref", "leak", "private"],
)
def test_no_wrong_material(records, tmp_path, bad):
    visible = bad not in {"backref", "leak"}
    arm = "visible" if visible else "hidden"
    root = shutil.copytree(records / "cvrp" / arm, tmp_path / arm)
    material = evidence.original("cvrp")
    _, files, target = material
    document = root / "bundle" / "index.json"
    data = json.loads(document.read_bytes())
    note = root / "bundle" / target
    if bad == "missing":
        note.unlink()
    elif bad == "replacement":
        note.write_bytes(b"x" + files[target][1:])
    elif bad == "leak":
        note.write_bytes(files[target])
    elif bad == "private":
        first = min((root / "llm_traces").glob("*.json"))
        trace = json.loads(first.read_bytes())
        trace["user_prompt"] = evidence.PRIVATE + trace["user_prompt"]
        first.write_text(json.dumps(trace))
    else:
        row = data["entries"][-1]
        if bad == "source":
            row["session"] = 1
        elif bad == "dependency":
            row["dependencies"].reverse()
        else:
            row["dependencies"].append(target)
        document.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        evidence.inspect(root, material, visible)


@pytest.mark.parametrize(
    "bad", ["omitted", "extra", "reordered", "wrong_ref", "unavailable", "wrong_origin"]
)
def test_published_note_requires_exact_support(records, tmp_path, bad):
    visible = bad in {"omitted", "reordered"}
    arm = "visible" if visible else "hidden"
    root = shutil.copytree(records / "warehouse" / arm, tmp_path / arm)
    document = root / "public_research/continuity/index.json"
    data = json.loads(document.read_bytes())
    entries = data["entries"]
    # Modify the closed library only. Leave the actual read and write requests intact.
    note, conclusion = [
        e
        for e in entries
        if e["origin_scope"] == "session-000001" and e["kind"] == "note"
    ]
    assert conclusion["dependencies"] == [note["ref"]]
    deps = note["dependencies"]
    if bad == "omitted":
        deps.pop()  # The visible C judgment.
    elif bad == "extra":
        deps.append(deps[0])
    elif bad == "reordered":
        deps.reverse()
    elif bad == "wrong_ref":
        deps[0] = next(
            e["ref"] for e in entries if e["kind"] == "input" and e["ref"] != deps[0]
        )
    elif bad == "unavailable":
        note["missing_dependencies"] = [deps[0]]
    else:
        target = next(e for e in entries if e["ref"] == deps[-1])
        target["origin_scope"] = "import-000001/session-000001"
    document.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="published support"):
        evidence.inspect(root, evidence.original("warehouse"), visible)


@pytest.mark.parametrize(
    "bad",
    ["index_only", "no_check", "late", "another_h", "no_application", "no_action"],
)
def test_no_unsupported_witness(records, monkeypatch, bad):
    root = records / "warehouse" / "visible"
    material = evidence.original("warehouse")
    log = timeline(root)
    monkeypatch.setattr(evidence, "timeline", lambda _: log)
    note = log.at(11).response["ref"]
    if bad == "index_only":
        del log.delivered[1, note]
    elif bad == "no_check":
        (checker,) = [
            e["ref"]
            for e in log.at(1).index.values()
            if e.get("origin_ref") == "observation-000003/checker.result"
        ]
        del log.delivered[1, checker]
    elif bad == "late":
        log.delivered[1, note] = 13
    elif bad == "another_h":
        log.at(12).session += 1
    elif bad == "no_application":
        log.at(12).response["content"] = "仅有一个输入和一个种子。"
    else:
        log.at(13).response["action"] = "abstain"
    with pytest.raises(ValueError):
        evidence.inspect(root, material, True)


def test_script_refuses_partial_judgment(records):
    traces = sorted((records / "cvrp/visible/llm_traces").glob("*.json"))
    t = json.loads(traces[11].read_bytes())
    prefix, block = t["user_prompt"].rsplit(replay.HEADER, 1)
    data = json.loads(block)
    page = data["public_observation"]["tool_results"][-1]
    page["complete"] = False
    page["data"] = page["data"][:-4]
    with pytest.raises(ValueError, match="incomplete page"):
        replay.Script().call_with_tool(
            prefix + replay.HEADER + json.dumps(data),
            t["tool_schema"],
            t["model"],
            request_kind=t["request_kind"],
            system_blocks=t["system_blocks"],
        )
