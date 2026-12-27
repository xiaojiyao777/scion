"""Operator-only selection and read-only validation of a two-arm P4 intervention."""

import json
from pathlib import Path

from p6_loop_live.packet_loop import attempts
from p6_transfer_pilot.limits.replay import _predecessor
from tools.p6_loop_evidence import (
    approved_projection,
    binary,
    handoff_copies,
    path,
    read,
    require,
    same,
    timeline,
    tree,
)


def _closed(log, turn):
    record = read(log.public, f"session-{turn.session:06d}-index.json")
    rows = record["entries"]
    require(
        record["phase"] == turn.phase
        and same(rows[: len(turn.index)], list(turn.index.values())),
        "wrong session or closure",
    )
    return rows


def _judgment(log, last, entries):
    raw = last.response
    note = raw["public_judgment"]
    refs = note.get("evidence_refs", [])
    require(
        "public_judgment" in last.options
        and set(note) <= {"why", "claim", "scope", "evidence_refs"}
        and "why" in note
        and all(
            type(v) is str and 0 < len(v) <= 2000 and v.strip() == v
            for k, v in note.items()
            if k != "evidence_refs"
        )
        and type(refs) is list
        and len(refs) == len(set(refs))
        and all(r in last.index for r in refs)
        and len(entries) == len(last.index) + 1
        and entries[-1]["kind"] == "note"
        and entries[-1]["ref"] not in last.index
        and entries[-1]["dependencies"] == refs,
        "invalid public judgment",
    )
    origin = entries[-1]["ref"]
    expected = {
        "schema_version": 1,
        "operation": "code_abandon_judgment",
        "latest_draft_revision": last.state["draft_revision"],
    }
    expected.update({k: note[k] for k in ("why", "claim", "scope") if k in note})
    expected["evidence_refs"] = refs
    require(
        binary(log.public, origin)
        == json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode(),
        "unpublished or altered judgment",
    )
    return origin


def _authors(log, rows):
    summary = read(log.root, "campaign_summary.json")
    traces = attempts(log.root, len(log.turns))
    sessions = {}
    authors = []
    for attempt, step in zip(traces, summary["steps"], strict=True):
        code = []
        if attempt["first_turn"] is not None:
            for n in range(attempt["first_turn"], attempt["last_turn"] + 1):
                turn = log.turns[n]
                require(
                    sessions.setdefault(turn.session, step["branch_id"])
                    == step["branch_id"],
                    "mixed attempts",
                )
                if turn.phase == "code":
                    code.append(turn)
        abandoned = attempt.get("reason_code") == "CODE_RESEARCH_ABANDONED"
        if not code:
            require(not abandoned, "missing C for abandonment")
            continue
        first, last = code[0], code[-1]
        export = log.at(first.number - 1)
        require(
            export.phase == "hypothesis"
            and export.number >= attempt["first_turn"]
            and first.session == last.session
            and last.number == attempt["last_turn"]
            and same(approved_projection(export), first.approved)
            and (step.get("hypothesis") or {}).get("text")
            == first.approved["hypothesis_text"],
            "wrong attempt or author",
        )
        offered = [t.number for t in code if t.ok and "public_judgment" in t.options]
        local = _closed(log, last)
        raw = last.response
        if abandoned:
            require(
                attempt["outcome"] == "research_rejected"
                and last.ok
                and raw.get("action", raw.get("outcome")) == "abandon"
                and raw.get("reason"),
                "wrong disposition",
            )
        published = abandoned and "public_judgment" in raw
        origin = _judgment(log, last, local) if published else None
        if not published and raw.get("action") != "write_research":
            require(
                not any(e["kind"] == "note" for e in local[len(last.index) :]),
                "orphan terminal judgment",
            )
        owned = [r for r in local if r["phase"] == "code" and r["kind"] == "note"]
        closed = [
            r for r in rows if r["session"] == last.session and r["kind"] == "note"
        ]
        require(
            [r["origin_ref"] for r in closed] == [r["ref"] for r in owned],
            "missing C note",
        )
        item = {
            "attempt": attempt["round"],
            "branch": step["branch_id"],
            "session": last.session,
            "first_turn": first.number,
            "last_turn": last.number,
            "offered_turns": offered,
            "abandoned": abandoned,
            "published": published,
            "ordinary_notes": len(owned) - int(published),
            "ref": None,
        }
        if published:
            require(
                closed and closed[-1]["origin_ref"] == origin, "judgment not closed"
            )
            item.update(
                ref=closed[-1]["ref"],
                origin_ref=origin,
                revision=last.state["draft_revision"],
                cited=len(local[-1]["dependencies"]),
                audit_repeated=any(
                    raw["reason"] in raw["public_judgment"].get(k, "")
                    for k in ("why", "scope", "claim")
                ),
            )
        authors.append(item)
    return authors, sessions


def _links(local, mapped):
    expected = dict(local)

    expected["dependencies"] = [mapped[r] for r in local.get("dependencies", [])]
    if "supersedes_ref" in local:
        expected["supersedes_ref"] = mapped[local["supersedes_ref"]]
    return expected


def _prefix(log, rows, selected, sessions):
    """Reconstruct every native publication through the selected C, in its actual order."""
    stop = next(i for i, r in enumerate(rows) if r["ref"] == selected["ref"])
    entries = rows[: stop + 1]
    source = "retained-000001"
    base = path(log.public, "retained_sources/" + source)
    meta = read(base, "source.json")
    require(
        meta["kind"] == "initial_baseline" and meta["branch"] == "campaign",
        "wrong starting source",
    )
    originals = []
    for name in meta["public_paths"]:
        data = binary(base / "projection", name)
        require(binary(base / "tree", name) == data, "wrong projection")
        originals.append(
            {
                "ref": name,
                "kind": "source",
                "bytes": len(data),
                "phase": "hypothesis",
                "source_condition": {"role": "current", "source_ref": source},
                "source_path": name,
            }
        )
    groups = [(0, source, "campaign", originals)]
    last_by_session = {
        t.session: t for t in log.turns.values() if t.session <= selected["session"]
    }
    mapped = {}
    for i, last in last_by_session.items():
        if last.handoff:
            copies = handoff_copies(
                log, last, last.index[last.handoff[0]]["origin_ref"]
            )
            for original, ref in copies.items():
                mapped[ref] = original
        owned = [
            e
            for e in _closed(log, last)
            if not e["ref"].startswith(("handoff-", "continuity/"))
            and (i == 1 or e["phase"] != "public")
        ]
        if owned:
            groups.append((i, f"session-{i:06d}", sessions[i], owned))
    expected = []
    local_refs = {}
    for ordinal, (session, scope, branch, group) in enumerate(groups, 1):
        for n, e in enumerate(group):
            origin = e["ref"]
            ref = f"files/set-{ordinal:06d}/{n:06d}.bin"
            require(origin not in local_refs, "duplicate local origin")
            local_refs[origin] = ref
            local_refs["continuity/" + ref] = ref
            for copy, original in mapped.items():
                if original == origin:
                    local_refs[copy] = ref
        for e in group:
            origin = e["ref"]
            row = _links(e, local_refs)
            row.update(
                ref=local_refs[origin],
                branch=branch,
                session=session,
                origin_ref=origin,
                origin_scope=scope,
                reference_origins=[{"scope": scope, "ref": origin}],
                availability="available",
                missing_dependencies=[],
            )
            expected.append(row)
    require(same(entries, expected), "wrong publication prefix or dependencies")
    return entries


def _select(campaign):
    log = timeline(campaign.absolute())
    library = path(log.public, "continuity")
    original = _predecessor(library)
    require(original is not None, "invalid original corpus")
    rows = original["entries"]
    require(
        not any(r["origin_scope"].startswith("import-") for r in rows),
        "author imported prior research",
    )
    authors, sessions = _authors(log, rows)
    selected = next((a for a in authors if a["published"]), None)
    entries = []
    if selected:
        entries = _prefix(log, rows, selected, sessions)
        why = log.at(selected["last_turn"]).response["public_judgment"]["why"]
        duplicate = any(why.encode() in binary(library, e["ref"]) for e in entries[:-1])
        reason = "already_public" if duplicate else "eligible"
    elif not authors:
        reason = "no_code_session"
    elif not any(a["abandoned"] for a in authors):
        reason = "no_abandonment"
    else:
        reason = "no_public_judgment"
    return (
        {
            "eligible": reason == "eligible",
            "reason": reason,
            "code_sessions": len(authors),
            "offered": sum(bool(a["offered_turns"]) for a in authors),
            "abandoned": sum(a["abandoned"] for a in authors),
            "published": sum(a["published"] for a in authors),
            "closed": sum(a["ref"] is not None for a in authors),
            "selected": selected,
            "authors": authors,
        },
        entries,
        library,
    )


def select(campaign: Path) -> dict:
    """Only for a settled author. Missing evidence raises, never becomes a null opportunity."""
    return _select(campaign)[0]


def _bundle(campaign, target, visible, create):
    require(type(visible) is bool, "unknown arm")
    detail, entries, library = _select(campaign)
    require(detail["eligible"], "ineligible author")
    if not visible:
        entries = entries[:-1]
    require(
        target.resolve() == target.absolute()
        and not target.resolve().is_relative_to(campaign.resolve()),
        "invalid target",
    )
    data = {"schema_version": 1, "entries": entries}
    original = {r["ref"]: binary(library, r["ref"]) for r in entries}
    if create:
        target.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, raw in original.items():
            f = target / name
            f.parent.mkdir(parents=True, exist_ok=True)
            with f.open("xb") as stream:
                stream.write(raw)
        with (target / "index.json").open("x") as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
    items = tree(target.parent, target.name)
    items.pop("index.json")
    require(
        same(data, read(target, "index.json")) and items == original,
        "altered intervention",
    )
    return dict(
        detail,
        visible=visible,
        entries=len(entries),
        bytes=sum(map(len, original.values())),
    )


def prepare(campaign: Path, target: Path, *, visible: bool) -> dict:
    return _bundle(campaign, target, visible, True)


def verify(campaign: Path, target: Path, *, visible: bool) -> dict:
    return _bundle(campaign, target, visible, False)


def verify_import(
    campaign: Path, target: Path, receiver: Path, *, visible: bool
) -> dict:
    """Check the full old-to-new binding. A receipt does not imply adoption."""
    result = verify(campaign, target, visible=visible)
    entries = read(target, "index.json")["entries"]
    log = timeline(receiver)
    names = {e["ref"]: f"files/set-000001/{i:06d}.bin" for i, e in enumerate(entries)}
    scope = "import-000001"
    visible_refs = {v: "continuity/" + v for v in names.values()}
    require(
        set(tree(log.public, "continuity/files/set-000001"))
        == {Path(name).name for name in names.values()},
        "unexpected import files",
    )
    expected = []
    projected = []
    for old in entries:
        ref = names[old["ref"]]
        require(
            binary(target, old["ref"]) == binary(log.public / "continuity", ref),
            "wrong imported bytes",
        )
        row = _links(old, names)
        row.update(
            ref=ref,
            origin_scope=scope + "/" + old["origin_scope"],
            source_availability="projection_only",
            reference_origins=[
                {"scope": scope + "/" + x["scope"], "ref": x["ref"]}
                for x in old["reference_origins"]
            ]
            + [{"scope": scope, "ref": old["ref"]}],
        )
        if old["source_condition"]:
            row["source_condition"] = dict(
                old["source_condition"],
                source_ref=scope + "/" + old["source_condition"]["source_ref"],
            )
        expected.append(row)
        projected.append(
            dict(
                _links(row, visible_refs),
                ref="continuity/" + ref,
            )
        )

    def imported(rows):
        return [e for e in rows if e.get("origin_scope", "").startswith("import-")]

    require(
        same(imported(read(log.public, "continuity/index.json")["entries"]), expected),
        "wrong import index",
    )
    require(log.at(1).phase == "hypothesis", "no H request")
    for t in log.turns.values():
        require(
            same(
                imported(t.index.values()), projected if t.phase == "hypothesis" else []
            ),
            "incorrect role visibility",
        )
    ref = projected[-1]["ref"] if visible else None
    return dict(
        result,
        import_ref=ref,
        receipts=[
            {"session": i, "turn": n} for (i, r), n in log.delivered.items() if r == ref
        ],
    )
