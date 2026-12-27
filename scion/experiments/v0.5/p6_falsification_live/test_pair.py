"""Closed scripted author records and isolated perturbations. Never run a provider."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from p6_falsification_live import pair
from p6_note_reception.evidence import PRIVATE, PROBLEMS, SOURCE
from tools.p6_loop_evidence import binary, read, tree

RECEIVERS = Path(
    "/home/clawd/research/scion-experiments/v05-p6-calibration-20261227/reception/run-02"
)


def original(problem="cvrp"):
    campaign = SOURCE / PROBLEMS[problem] / "campaign"
    if not campaign.exists() or not (RECEIVERS / problem).exists():
        pytest.skip("requires the retained scripted P4 controls")
    return campaign


def write(path, data):
    path.write_text(json.dumps(data))


@pytest.fixture()
def copy():
    with TemporaryDirectory() as d:
        yield shutil.copytree(original(), Path(d) / "author")


def _trace(campaign, n=8):
    return sorted((campaign / "llm_traces").glob("*.json"))[n - 1]


@pytest.mark.parametrize("problem,count", [("cvrp", 78), ("warehouse", 90)])
def test_paired_material_and_receipts(problem, count):
    source = original(problem)
    detail = pair.select(source)
    assert detail["eligible"] and detail["reason"] == "eligible"
    assert all(
        detail[k] == 1
        for k in ("code_sessions", "offered", "abandoned", "published", "closed")
    )
    selected = detail["selected"]
    assert (
        selected["first_turn"] == 4
        and selected["last_turn"] == 8
        and selected["cited"] == 3
    )
    assert selected["revision"] == 1 and selected["ordinary_notes"] == 0
    assert PRIVATE not in json.dumps(detail)
    with TemporaryDirectory() as d:
        dirs = []
        for visible in (True, False):
            arm = "visible" if visible else "hidden"
            dest = Path(d) / arm
            dirs.append(dest)
            made = pair.prepare(source, dest, visible=visible)
            assert made == pair.verify(source, dest, visible=visible)
            assert made["entries"] == count - int(not visible)
            rec = pair.verify_import(
                source, dest, RECEIVERS / problem / arm, visible=visible
            )
            assert rec["receipts"] == ([{"session": 1, "turn": 12}] if visible else [])
            assert bool(rec["import_ref"]) == visible
            assert all(
                PRIVATE.encode() not in raw for raw in tree(Path(d), arm).values()
            )
        on, off = (read(folder, "index.json")["entries"] for folder in dirs)
        assert on[:-1] == off and on[-1]["ref"] == selected["ref"]
        assert all(row["session"] <= selected["session"] for row in on)
        assert all(binary(dirs[0], r["ref"]) == binary(dirs[1], r["ref"]) for r in off)


def truncate(campaign, stop):
    """Synthetic window with no terminal public note. Keep all source requests up to stop."""
    for file in sorted((campaign / "llm_traces").glob("*.json"))[stop:]:
        file.unlink()
    summary = read(campaign, "campaign_summary.json")
    runtime = summary["proposal_runtime"]
    del summary["steps"][1:]
    del runtime["attempts"][1:]
    runtime["provider_calls"]["budget_admitted"] = stop
    runtime["attempts"][0]["provider_calls"]["budget_admitted"] = stop
    public = campaign / "public_research"
    lib = public / "continuity"
    data = read(lib, "index.json")
    cutoff = 2 if stop == 8 else 1
    if stop == 8:
        c = read(public, "session-000002-index.json")
        target = c["entries"].pop()
        write(public / "session-000002-index.json", c)
        (public / target["ref"]).unlink()
        file = _trace(campaign)
        trace = read(file.parent, file.name)
        trace["response"].pop("public_judgment")
        write(file, trace)
    for row in data["entries"][:]:
        if row["session"] > cutoff or row["kind"] == "note":
            (lib / row["ref"]).unlink()
            data["entries"].remove(row)
    write(lib / "index.json", data)
    write(campaign / "campaign_summary.json", summary)


@pytest.mark.parametrize(
    "reason", ["no_code_session", "no_abandonment", "no_public_judgment"]
)
def test_undefined_opportunity(copy, reason):
    stop = 3 if reason == "no_code_session" else 8
    truncate(copy, stop)
    if reason != "no_public_judgment":
        summary = read(copy, "campaign_summary.json")
        summary["steps"][0]["execution_outcome"]["reason_code"] = (
            "CODE_RESEARCH_REJECTED"
        )
        write(copy / "campaign_summary.json", summary)
        if stop == 8:
            file = _trace(copy)
            trace = read(file.parent, file.name)
            trace["response"] = {"action": "ready"}
            write(file, trace)
    outcome = pair.select(copy)
    assert not outcome["eligible"] and outcome["reason"] == reason
    assert outcome["code_sessions"] == outcome["offered"] == int(stop == 8)
    assert outcome["abandoned"] == int(reason == "no_public_judgment")
    assert outcome["published"] == outcome["closed"] == 0
    with pytest.raises(ValueError):
        pair.prepare(copy, copy.parent / "unused", visible=True)


def test_earlier_reason_is_not_a_new_intervention(copy):
    public = copy / "public_research"
    lib = public / "continuity"
    rows = read(lib, "index.json")["entries"]
    note = next(r for r in rows if r["session"] == 2 and r["kind"] == "note")
    why = read(lib, note["ref"])["why"].encode()
    # Same size, only in a common output which the author never paged.
    old = next(
        r
        for r in rows
        if r["origin_ref"].endswith("/subject.result") and r["bytes"] > len(why)
    )
    for f in (public / old["origin_ref"], lib / old["ref"]):
        f.write_bytes(why + f.read_bytes()[len(why) :])
    result = pair.select(copy)
    assert result["published"] == 1 and result["reason"] == "already_public"
    assert not result["eligible"]


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "same_size",
        "audit",
        "authority",
        "revision",
        "dependency",
        "backref",
        "changed_source",
        "wrong_handoff",
        "wrong_branch",
        "missing_trace",
        "wrong_count",
        "wrong_outcome",
    ],
)
def test_corruption_not_a_null_opportunity(copy, bad):
    public = copy / "public_research"
    lib = public / "continuity"
    data = read(lib, "index.json")
    note = next(r for r in data["entries"] if r["session"] == 2 and r["kind"] == "note")
    f = lib / note["ref"]
    if bad == "missing":
        f.unlink()
    elif bad == "same_size":
        f.write_bytes(b"x" + f.read_bytes()[1:])
    elif bad == "audit":
        j = read(lib, note["ref"])
        j["reason"] = PRIVATE
        write(f, j)
        write(public / note["origin_ref"], j)
        note["bytes"] = f.stat().st_size
    elif bad in {"authority", "revision"}:
        file = _trace(copy)
        trace = read(file.parent, file.name)
        if bad == "authority":
            for rule in trace["tool_schema"]["oneOf"]:
                rule["properties"].pop("public_judgment", None)
        else:
            trace["structured_context"]["code_research"]["draft_revision"] += 1
        write(file, trace)
    elif bad == "dependency":
        note["dependencies"].reverse()
    elif bad == "backref":
        data["entries"][0]["dependencies"].append(note["ref"])
    elif bad == "changed_source":
        row = data["entries"][0]
        (
            public / "retained_sources/retained-000001/tree" / row["origin_ref"]
        ).write_bytes(b"bad")
    elif bad == "wrong_handoff":
        (public / "handoff-000001/000000.bin").write_bytes(b"bad")
    elif bad == "wrong_branch":
        note["branch"] = "other"
    elif bad == "missing_trace":
        _trace(copy).unlink()
    elif bad in {"wrong_count", "wrong_outcome"}:
        summary = read(copy, "campaign_summary.json")
        if bad == "wrong_count":
            summary["proposal_runtime"]["provider_calls"]["budget_admitted"] -= 1
        else:
            summary["steps"][0]["execution_outcome"]["reason_code"] = "OTHER"
        write(copy / "campaign_summary.json", summary)
    write(lib / "index.json", data)
    with pytest.raises(ValueError):
        pair.select(copy)


@pytest.mark.parametrize(
    "bad",
    [
        "leak",
        "wrong_arm",
        "more",
        "wrong_index",
        "rewritten",
        "aliased",
        "wrong_receiver",
        "in_receiver",
    ],
)
def test_no_hidden_copy_or_wrong_import(bad):
    source = original()
    with TemporaryDirectory() as d:
        dest = Path(d) / "arm"
        detail = pair.prepare(source, dest, visible=False)
        with pytest.raises(FileExistsError):
            pair.prepare(source, dest, visible=False)
        target = dest / detail["selected"]["ref"]
        index = read(dest, "index.json")
        first = dest / index["entries"][0]["ref"]
        if bad == "leak":
            target.write_bytes(
                binary(source / "public_research/continuity", detail["selected"]["ref"])
            )
        elif bad == "more":
            (dest / "secret").write_text(PRIVATE)
        elif bad == "wrong_index":
            index["entries"][0]["origin_scope"] = "session-000003"
            write(dest / "index.json", index)
        elif bad == "rewritten":
            first.write_bytes(b"x" + first.read_bytes()[1:])
        elif bad == "aliased":
            first.unlink()
            first.symlink_to(dest / "index.json")
        if bad in {"wrong_receiver", "in_receiver"}:
            receiver = RECEIVERS / "cvrp" / "visible"
            if bad == "in_receiver":
                receiver = shutil.copytree(
                    RECEIVERS / "cvrp" / "hidden", Path(d) / "receiver"
                )
                (
                    receiver / "public_research/continuity/files/set-000001/000077.bin"
                ).write_bytes(b"leak")
            with pytest.raises(ValueError):
                pair.verify_import(source, dest, receiver, visible=False)
        else:
            with pytest.raises(ValueError):
                pair.verify(source, dest, visible=(bad == "wrong_arm"))
