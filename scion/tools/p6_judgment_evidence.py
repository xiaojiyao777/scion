"""Offline reader for note and H-to-C readback. Preserve the frozen reader."""

from dataclasses import dataclass
from pathlib import Path

from scion.observation.material_prompt import render_public_data
from scion.observation.research_set import navigation
from tools.p6_loop_evidence import (
    Timeline,
    Turn,
    _matched_parent,
    _pages,
    _physical,
    _receive,
    binary,
    handoff_copies,
    path,
    read,
    require,
    same,
)


@dataclass
class PublicTurn(Turn):
    remaining_actions: int


def _enabled(log, prev, turn, flag, cost):
    config = read(log.public, "configuration.json")
    require(
        config["public_observation_enabled"] is True
        and config.get(flag) is True
        and (flag != "handoff_readback" or config.get("matched_observations") is True),
        "disabled readback",
    )
    require(same(prev.limits, config["budget"]), "changed read limits")
    require(
        type(prev.remaining_actions) is int
        and type(turn.remaining_actions) is int
        and cost <= prev.remaining_actions <= prev.limits["max_actions_per_session"]
        and turn.remaining_actions == prev.remaining_actions - cost,
        "unconfirmed public action cost",
    )
    return config


def _page(log, ranges, turn, page, ref, length):
    data = dict(page)
    if data["complete"]:
        require(
            data.pop("text", None) == binary(log.public, ref).decode(),
            "altered page text",
        )
    require("text" not in data, "partial text")
    keys = {
        "ref",
        "offset",
        "next_offset",
        "complete",
        "total_bytes",
        "encoding",
        "data",
    }
    if page.get("via") == "read_note":
        keys.update(("action", "ok", "via"))
    require(set(data) == keys, "unexpected page fields")
    _receive(log, ranges, turn, data, ref, 0, length)


def _note(log, ranges, turn, prev):
    config = _enabled(log, prev, turn, "note_readback", 2)
    req = prev.response
    require(
        type(req.get("content")) is str
        and len(req["content"].encode()) <= prev.limits["max_input_bytes"],
        "invalid note content",
    )
    links = req.get("evidence_refs", [])
    if "evidence_refs" in req:
        require(
            prev.phase == "hypothesis"
            and "evidence_refs" in prev.options
            and config["research_materials_enabled"] is True
            and config.get("link_research_notes") is True
            and type(links) is list
            and len(links) <= prev.limits["max_collection_items"]
            and all(type(r) is str for r in links)
            and len(set(links)) == len(links)
            and sum(len(r.encode()) for r in links) + len(req["content"].encode())
            <= config["budget"]["max_input_bytes"],
            "note links not offered",
        )
    for target in links + ([req["supersedes_ref"]] if "supersedes_ref" in req else []):
        require(
            type(target) is str
            and target in prev.index
            and prev.index[target].get("availability", "available") == "available",
            "hidden note reference",
        )
    first, page = turn.public_delta
    ref = first["ref"]
    row = turn.index[ref]
    saved = read(log.public, f"session-{turn.session:06d}-index.json")
    require(
        saved["phase"] == prev.phase
        and same([r for r in saved["entries"] if r["ref"] == ref], [row]),
        "note index mismatch",
    )
    require(
        "read_note" in prev.options
        and req.get("read_note") is True
        and req["action"] == "write_research"
        and req["kind"] == "note"
        and set(req)
        <= {"action", "kind", "content", "read_note", "supersedes_ref", "evidence_refs"}
        and ref not in prev.index
        and row["kind"] == "note"
        and row["phase"] == prev.phase
        and "origin_ref" not in row
        and "origin_scope" not in row
        and same(first, dict(row, action="write_research", ok=True))
        and ("dependencies" in row) == ("evidence_refs" in req)
        and same(req.get("evidence_refs"), row.get("dependencies"))
        and same(req.get("supersedes_ref"), row.get("supersedes_ref"))
        and page["action"] == "read_research"
        and page["via"] == "read_note"
        and page["ok"] is True
        and binary(log.public, ref) == req["content"].encode(),
        "unconfirmed note",
    )
    _page(log, ranges, turn, page, ref, min(4096, prev.limits["max_read_bytes"]))


def _handoff(log, turn, prev):
    _enabled(log, prev, turn, "handoff_readback", 1)
    req = prev.response
    (result,) = turn.public_delta
    ref = req["handoff_observation"]
    require(
        prev.phase == "code"
        and "handoff_observation" in prev.options
        and set(req) == {"action", "handoff_observation"}
        and req["action"] == "read_research"
        and ref in prev.handoff
        and prev.handoff == turn.handoff
        and set(result) == {"ok", "action", "pages"}
        and result["ok"] is True
        and result["action"] == "read_research",
        "unrequested handoff",
    )
    origin = prev.index[ref]["origin_ref"]
    copies = handoff_copies(log, prev, origin)
    (source,) = [
        t
        for t in log.turns.values()
        if t.session == prev.session - 1
        and t.public_delta
        and t.public_delta[0].get("ref") == origin
        and t.public_delta[0].get("action") == "observe"
    ]
    measured = parent = _physical(log, source.number - 1, reference=True)
    while "match_ref" in parent.request:
        parent = _matched_parent(log, parent)
    inp = measured.request["input_ref"]
    visible = copies.get(inp, inp)
    original = measured.turn.index[inp]
    received = prev.index[visible]
    # The copy deliberately drops the H-only revision and citation graph.
    projected = {
        k: v for k, v in original.items() if k not in {"supersedes_ref", "dependencies"}
    }
    require(
        measured.role == "current"
        and copies[origin] == ref
        and original["kind"] == "input"
        and "origin_ref" not in original
        and "origin_scope" not in original
        and original.get("availability", "available") == "available"
        and same(received, turn.index[visible])
        and (
            (original["phase"] == "public" and same(received, original))
            or (
                original["phase"] == "hypothesis"
                and inp in copies
                and same(received, dict(projected, ref=visible, origin_ref=inp))
            )
        ),
        "invalid input",
    )
    refs = [
        ref,
        copies[source.public_delta[0]["request_ref"]],
        copies[measured.checker_ref],
    ]
    limits = prev.limits
    require(
        min(limits["max_collection_items"], limits["max_files_per_action"]) >= 3
        and sum(prev.index[r]["bytes"] for r in refs) <= limits["max_read_bytes"],
        "handoff read limit",
    )
    # Validate all three full pages before attributing any one of them to C.
    group = Timeline(log.root, log.public)
    for page, name in zip(result["pages"], refs, strict=True):
        require("via" not in page, "unexpected handoff page route")
        _page(group, {}, turn, page, name, prev.index[name]["bytes"])
    for key, number in group.delivered.items():
        log.delivered.setdefault(key, number)


def _deliver(log, ranges, turn, prev):
    reads = [
        r
        for r in turn.public_delta
        if r.get("action") == "read_research" and r.get("ok") is True
    ]
    if not reads:
        return
    require(
        prev and prev.ok and prev.session == turn.session and prev.phase == turn.phase,
        "missing read request",
    )
    if any(r.get("via") == "read_note" for r in reads):
        _note(log, ranges, turn, prev)
    elif "handoff_observation" in prev.response:
        _handoff(log, turn, prev)
    else:
        for page in _pages(turn, prev, turn.limits, prev.options):
            _receive(log, ranges, turn, *page)


def timeline(campaign):
    root = Path(campaign)
    log = Timeline(root, path(root, "public_research"))
    traces = path(root, "llm_traces")
    session = 0
    prev = None
    for n, f in enumerate(sorted(traces.glob("*.json")), 1):
        trace = read(traces, f.name)
        ctx = trace["structured_context"]
        public = ctx["public_observation"]
        phase = public["phase"]
        require(
            phase in ("hypothesis", "code")
            and trace["request_kind"]
            in (phase + "_research_turn", phase + "_research_finalize"),
            "wrong role",
        )
        state = ctx[phase + "_research"]
        question = public["research_run"]["current_question"]
        require(type(state["turn_index"]) is int, "invalid turn index")
        if state["turn_index"] == 0:
            session += 1
            old_public, old_state, ranges = [], [], {}
        else:
            require(
                prev
                and phase == prev.phase
                and question == prev.question
                and state["turn_index"] == prev.state["turn_index"] + 1
                and same(ctx.get("approved_hypothesis"), prev.approved)
                and same(public["limits"], prev.limits),
                "discontinuous session",
            )
        results = public["tool_results"]
        history = state["tool_results"]
        require(
            same(results[: len(old_public)], old_public)
            and same(history[: len(old_state)], old_state),
            "rewritten history",
        )
        extra = {
            k: ctx[k]
            for k in (
                "public_observation",
                "research_material_index",
                "research_handoff",
            )
            if k in ctx
        }
        index = {row["ref"]: row for row in extra["research_material_index"]}
        require(
            len(index) == len(extra["research_material_index"]), "duplicate visible ref"
        )
        if state["turn_index"]:
            require(
                all(
                    ref in index and same(entry, index[ref])
                    for ref, entry in prev.index.items()
                ),
                "visible ref disappeared or changed origin",
            )
        rules = trace["tool_schema"].get("oneOf", [])
        schema = {k for rule in rules for k in rule["properties"]}
        for rule in rules:
            props = rule["properties"]
            if "read_note" in props or "handoff_observation" in props:
                require(
                    public["observation_enabled"] is True
                    and trace["request_kind"] == phase + "_research_turn"
                    and rule["additionalProperties"] is False,
                    "readback outside public turn",
                )
            if "read_note" in props:
                require(
                    props["action"]["enum"] == ["write_research"]
                    and props.get("kind", {}).get("enum") == ["note"]
                    and props["read_note"] == {"type": "boolean"}
                    and set(rule["required"]) == {"action", "kind", "content"}
                    and ("evidence_refs" not in schema or "evidence_refs" in props),
                    "read_note outside note schema",
                )
            if "handoff_observation" in props:
                require(
                    phase == "code"
                    and props["action"]["enum"] == ["read_research"]
                    and set(rule["required"])
                    == set(props)
                    == {"action", "handoff_observation"}
                    and props["handoff_observation"]
                    == {"type": "string", "minLength": 1},
                    "handoff outside read schema",
                )
        if "pages" in schema:
            require(
                phase == "hypothesis" and public["materials_enabled"] is True,
                "navigation outside H",
            )
            extra["research_material_navigation"] = navigation(
                extra["research_material_index"]
            )
        require(
            any(
                trace["user_prompt"].endswith(
                    render_public_data(extra, group_source_rows=group)
                )
                for group in (False, True)
            ),
            "public prompt mismatch",
        )
        turn = PublicTurn(
            n,
            session,
            phase,
            question,
            trace.get("response") or {},
            state,
            public["limits"],
            ctx.get("editable_source_context"),
            index,
            ctx.get("approved_hypothesis"),
            results[len(old_public) :],
            history[len(old_state) :],
            trace["ok"] is True,
            tuple(ctx.get("research_handoff", ())),
            schema,
            public["remaining_actions"],
        )
        require(
            state["turn_index"] or not (results or history), "history before session"
        )
        _deliver(log, ranges, turn, prev)
        log.turns[n] = prev = turn
        old_public, old_state = results, history
    require(log.turns, "no public traces")
    return log
