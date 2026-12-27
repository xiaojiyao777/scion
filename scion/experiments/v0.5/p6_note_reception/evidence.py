"""Verify the two retained scripted controls and each fresh H from native records."""

import json
from pathlib import Path

from scion.tests.test_controlled_inquiry_outer import PRIVATE
from tools.p6_loop_evidence import binary, measure, read, require, same, timeline
from tools.p6_research_loop import _origin, acted, compare, statement

SOURCE = Path(
    "/home/clawd/research/scion-experiments/v05-p6-controlled-inquiry-20261227/integrated-06"
)
PROBLEMS = {"cvrp": "inquiry0", "warehouse": "inquiry1"}


def safe(raw):
    require(
        PRIVATE.encode() not in raw and b"CODE_RESEARCH_ABANDONED" not in raw,
        "audit leak",
    )


def original(problem):
    """Select exactly what was published when C closed, before H wrote about it."""
    old = timeline(SOURCE / PROBLEMS[problem] / "campaign")
    h, base, draft = (measure(old, n) for n in (1, 5, 7))
    compare([base, draft], [h.condition])
    c, successor = old.at(8), old.at(9)
    require(
        acted(old, c) == "abandon" and c.response["reason"] == PRIVATE, "wrong author"
    )
    ref = successor.response["ref"]
    require(_origin(old, successor, ref, {}) == "previous_session", "not the closed C")
    note = successor.index[ref]
    require(note["phase"] == "code" and note["session"] == c.session, "wrong note")
    body = read(old.public, ref)
    require(
        same(
            body,
            dict(
                c.response["public_judgment"],
                operation="code_abandon_judgment",
                schema_version=1,
                latest_draft_revision=c.state["draft_revision"],
            ),
        )
        and same(json.loads(body["claim"]), [base.objective, draft.objective]),
        "judgment or scores changed",
    )
    index = read(old.public, "continuity/index.json")["entries"]
    entries = [e for e in index if e["session"] <= c.session]
    require(
        ["continuity/" + e["ref"] for e in entries]
        == [r for r in successor.index if r.startswith("continuity/")],
        "wrong publication boundary",
    )
    target = ref.removeprefix("continuity/")
    require(
        entries[-1]["ref"] == target
        and entries[-1]["origin_scope"] == "session-000002"
        and entries[-1]["branch"] == note["branch"],
        "wrong note position or source",
    )
    safe(json.dumps(entries).encode())
    files = {}
    for e in entries:
        name = e["ref"]
        raw = binary(old.public / "continuity", name)
        safe(raw)
        origin = (
            old.public / "retained_sources/retained-000001/projection"
            if e["session"] == 0
            else old.public
        )
        require(
            e["availability"] == "available"
            and not e["missing_dependencies"]
            and e["bytes"] == len(raw)
            and raw == binary(origin, e["origin_ref"]),
            "missing or changed original",
        )
        if name != target:
            require(
                target not in e["dependencies"]
                and target != e.get("supersedes_ref")
                and body["why"].encode() not in raw,
                "judgment leak",
            )
        files[name] = raw
    return entries, files, target


def evidence_rows(rows):
    """H reads the input and the requests, status and independent checks on both arms."""
    return [
        e
        for e in rows
        if e.get("origin_scope", "").startswith("import-000001/")
        and (
            e["kind"] in {"input", "request", "observation", "note"}
            or e["origin_ref"].endswith("/checker.result")
        )
    ]


def inspect(folder, material, visible):
    entries, files, target = material
    bundle = folder / "bundle"
    expected = [e for e in entries if visible or e["ref"] != target]
    require(
        same(read(bundle, "index.json"), {"schema_version": 1, "entries": expected}),
        "altered arm",
    )
    require(visible or not (bundle / target).exists(), "hidden copy")
    log = timeline(folder)
    first = log.at(1)
    rows = list(first.index.values())
    require(
        {
            e["source_path"]: binary(log.public, e["ref"])
            for e in rows
            if e.get("origin_scope") == "retained-000001"
        }
        == {e["source_path"]: files[e["ref"]] for e in expected if e["session"] == 0},
        "changed starting code",
    )
    imported = [e for e in rows if e.get("origin_scope", "").startswith("import-")]
    require(len(imported) == len(expected), "incomplete import")
    refs = {e["ref"]: new["ref"] for e, new in zip(expected, imported, strict=True)}
    for old, new in zip(expected, imported, strict=True):
        name = old["ref"]
        source = old["source_condition"]
        if source:
            source = dict(source, source_ref="import-000001/" + source["source_ref"])
        require(
            new["reference_origins"][-1] == {"scope": "import-000001", "ref": name}
            and new["origin_scope"] == "import-000001/" + old["origin_scope"]
            and same(source, new["source_condition"])
            and all(
                new[k] == old[k]
                for k in ("kind", "phase", "session", "branch", "origin_ref")
            )
            and new["availability"] == "available"
            and not new["missing_dependencies"]
            and new["dependencies"] == [refs[d] for d in old["dependencies"]]
            and files[name] == binary(bundle, name) == binary(log.public, new["ref"]),
            "import provenance or byte mismatch",
        )
    shared = evidence_rows(rows)
    require(len(shared) == 10 + visible, "wrong read set")
    stop = log.at(len(log.turns))
    app = log.at(stop.number - 1)
    require(
        stop.phase == app.phase == "hypothesis"
        and app.session == stop.session == 1
        and stop.response["action"] == "conclude_research"
        and app.response["action"] == "write_research",
        "no later conclusion",
    )
    support = [e["ref"] for e in shared]
    receipts = [log.receipt(app, ref) for ref in support]
    require(
        all(n and n <= app.number < stop.number for n in receipts),
        "missing or late receipt",
    )
    require(app.response["evidence_refs"] == support, "wrong basis")
    statement(
        log, {"turn": app.number, "field": "content", "quote": "仅有一个输入和一个种子"}
    )
    judged = None
    if visible:
        old = refs[target]
        require(
            _origin(log, app, old, {"import-000001": bundle}) == "fresh_import",
            "wrong note",
        )
        judged = log.receipt(app, old)
        require(
            json.loads(files[target])["why"] in app.response["content"]
            and "本次沿用该限制" in app.response["content"],
            "no application",
        )
    own = stop.public_delta[0]["ref"]
    index = read(log.public, "continuity/index.json")["entries"]
    closed = {
        e["origin_ref"]: e
        for e in index
        if e["origin_scope"] == "session-000001" and e["kind"] == "note"
    }
    (end,) = [e for name, e in closed.items() if name != own]
    note = closed[own]
    published = {e["ref"]: e for e in index}
    require(
        len(published) == len(index)
        and note["availability"] == "available"
        and note["missing_dependencies"] == []
        and note["dependencies"] == [r.removeprefix("continuity/") for r in support],
        "wrong published support",
    )
    # P4 stores addresses relative to the library. Check what each address resolves to.
    for ref, row in zip(note["dependencies"], shared, strict=True):
        expected_row = dict(
            row,
            ref=ref,
            dependencies=[d.removeprefix("continuity/") for d in row["dependencies"]],
        )
        require(same(published.get(ref), expected_row), "changed published support")
    body = read(log.public / "continuity", end["ref"])
    require(
        body["operation"] == "research_conclusion"
        and body["reason"] == stop.response["reason"]
        and body["note_refs"] == stop.response["note_refs"] == [own]
        and end["dependencies"] == [note["ref"]]
        and binary(log.public / "continuity", note["ref"])
        == app.response["content"].encode(),
        "unpublished explanation or conclusion",
    )
    for root in (folder / "llm_traces", log.public / "continuity"):
        for f in root.rglob("*"):
            if f.is_file():
                raw = f.read_bytes()
                safe(raw)
                if not visible:
                    require(
                        json.loads(files[target])["why"].encode() not in raw,
                        "hidden text leaked",
                    )
    return {
        "visible": visible,
        "entries": len(imported),
        "common_reads": len(shared) - visible,
        "note_received": judged,
        "last_receipt": max(receipts),
        "explanation": app.number,
        "conclusion": stop.number,
        "bytes_read": sum(e["bytes"] for e in shared),
    }
