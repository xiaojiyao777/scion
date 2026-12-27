"""Offline views of one-order investigations. Never execute or import trial material."""

import json
import re
from dataclasses import replace
from pathlib import Path

from p6_loop_live.packet_loop import (
    HIDDEN,
    attempts,
    clean,
    event,
    gap,
    unverified_dispatches,
)
from tools.p6_loop_evidence import (
    approved_projection,
    binary,
    handoff_copies,
    measure,
    path,
    read,
    require,
    same,
    timeline,
    tree,
)
from tools.p6_research_loop import MISSING, _edits, _original_file, acted, compare
from tools.p6_warehouse_registry import synchronized_registry

OPTIONS = re.compile(
    "matched_observations|public_abandon_note|counterevidence_guidance"
)


def pair_check(base, draft):
    """Apply the same strict Warehouse export allowance even for two long requests."""
    expected = base.subject.copy()
    patch = draft.turn.state["latest_draft_patch"]
    for key, body in _edits(draft.turn, patch).items():
        if body is None:
            del expected[key]
        else:
            expected[key] = body
    synced = draft.subject != expected and synchronized_registry(base, expected, draft)
    compare(
        [base, replace(draft, subject=expected) if synced else draft], [base.condition]
    )
    return synced


def executions(log, case):
    """Keep all attempts, including the first rejection, with receipts separate from results."""
    checks, pairs, previous = [], [], []
    for n, t in log.turns.items():
        raw = t.response
        if (
            not t.ok
            or not isinstance(raw, dict)
            or raw.get("action") != "observe"
            or raw.get("mode") != "subject_run"
        ):
            continue
        item = {"turn": n, "session": t.session, "role": raw.get("source_role")}
        checks.append(item)
        try:
            m = measure(log, n)
        except MISSING as exc:
            item["unverified"] = gap(exc)
            nxt = log.turns.get(n + 1)
            if not nxt or not nxt.ok or nxt.session != t.session:
                item["no_delivery"] = True
            elif nxt.public_delta:
                feedback = nxt.public_delta[0]
                if feedback.get("ok") is False or feedback.get("reason_code") not in (
                    None,
                    "COMPLETED",
                ):
                    item["explicit_failure"] = True
            m = None
        request = m.request if m else raw
        try:
            ref = request["input_ref"]
            require(t.index[ref]["kind"] == "input", "unknown input")
            instance = read(log.public, ref)
            item.update(
                request=request,
                instance=instance,
                current=same(instance, case["instance"]),
                main_settings=type(request["seed"]) is int
                and request["seed"] == case["seed"]
                and all(
                    type(v) in (int, float) for v in request["public_args"].values()
                )
                and request["public_args"] == case["public_args"],
            )
        except MISSING as exc:
            item["unknown_condition"] = gap(exc)
        if m is None:
            continue
        runner = read(log.public, m.checker_ref.split("/")[0] + "/input/request.json")
        m = replace(
            m, budgets=dict(m.budgets, diagnostics=runner.get("subject_output_bytes"))
        )
        item.update(
            source=m.source,
            config=m.condition["source_config"],
            effective=m.budgets,
            checker=m.checker_ref,
            audit_only_check=read(log.public, m.checker_ref),
            receipt=m.receipt,
            revision=t.state.get("draft_revision"),
        )
        item["controlled_against"] = []
        item["own_input"] = [
            u.number
            for u in log.turns.values()
            if u.session == t.session
            and u.number < n
            and u.ok
            and isinstance(u.response, dict)
            and u.response.get("action") == "write_research"
            and u.response.get("kind") == "input"
            and log.turns[u.number + 1].public_delta
            and log.turns[u.number + 1].public_delta[0].get("ref") == ref
            and log.turns[u.number + 1].public_delta[0].get("ok") is True
            and u.response.get("content", "").encode() == binary(log.public, ref)
        ]
        for other in reversed(previous):
            if other.turn.session != t.session:
                continue
            if other.role == m.role:
                if (
                    other.subject == m.subject
                    and other.runner == m.runner
                    and other.checker == m.checker
                    and same(other.budgets, m.budgets)
                    and other.turn.state.get("draft_revision")
                    == t.state.get("draft_revision")
                    and not same(other.condition["instance"], m.condition["instance"])
                    and same(
                        dict(other.condition, instance=None),
                        dict(m.condition, instance=None),
                    )
                ):
                    item["controlled_against"].append(other.turn.number)
                    other_record = next(
                        row for row in checks if row["turn"] == other.turn.number
                    )
                    other_record["controlled_against"].append(n)
                continue
            base, draft = sorted((other, m), key=lambda x: x.role)
            record = {
                "base": base.turn.number,
                "draft": draft.turn.number,
                "receipts": [base.receipt, draft.receipt],
            }
            try:
                record["registry_sync"] = pair_check(base, draft)
                record["strict"] = True
            except MISSING as exc:
                record["unverified"] = gap(exc)
            pairs.append(record)
        previous.append(m)
    return checks, pairs


def abandonment(log, entry):
    """Trace a delivered C note to its writing action and the author's native disposition."""
    scope = entry["origin_scope"].split("/")[-1]
    ref = entry["origin_ref"]
    turns = [t for t in log.turns.values() if f"session-{t.session:06d}" == scope]
    last = turns[-1]
    if (
        last.ok
        and last.response.get("action", last.response.get("outcome")) != "abandon"
    ):
        return {"no_abandonment": True}
    require(
        last.phase == "code" and acted(log, last) == "abandon",
        "not confirmed abandoned",
    )
    data = binary(log.public, ref)
    for turn in turns[:-1]:
        raw = turn.response
        if turn.ok and raw.get("action") == "write_research" and raw["kind"] == "note":
            result = log.after(turn).public_delta[0]
            if (
                result.get("ok")
                and result["ref"] == ref
                and data == raw["content"].encode()
            ):
                return {
                    "abandoned_by": {
                        "note": turn.number,
                        "abandon": last.number,
                        "simultaneous": False,
                    }
                }
    judgment = last.response["public_judgment"]
    expected = {
        "schema_version": 1,
        "operation": "code_abandon_judgment",
        "latest_draft_revision": last.state["draft_revision"],
        "evidence_refs": [],
    }
    expected.update(judgment)
    require(
        "public_judgment" in last.options and same(read(log.public, ref), expected),
        "not a published judgment",
    )
    require(ref not in last.index, "earlier C note")
    return {
        "abandoned_by": {
            "note": last.number,
            "abandon": last.number,
            "simultaneous": True,
        }
    }


def producer(turn, ref, root):
    """A consumer can cite an output. Only its own execution can have produced it."""
    entry = turn.index[ref]
    original = entry["origin_ref"]
    if original.startswith("development-tests/"):
        return []
    require(original.startswith("observation-"), "unknown output")
    status = str(Path(original).parent / "public.json")
    candidates = [
        key
        for key, value in turn.index.items()
        if value["kind"] == "observation"
        and value.get("origin_ref") == status
        and value.get("origin_scope") == entry["origin_scope"]
        and ref in value["dependencies"]
    ]
    require(
        len(candidates) == 1 and original in read(root, status)["output_refs"],
        "unconfirmed producer",
    )
    return candidates


def origin(log, turn, ref, imports):
    """Follow every P4 edge to the correct public tree, including outputs consumed by analyses."""
    entries = read(log.public, "continuity/index.json")["entries"]
    index = {"continuity/" + e["ref"]: e for e in entries}
    require(
        len(entries) == len(index) and turn.phase == "hypothesis", "invalid history"
    )
    pending, checked = [ref], {}
    while pending:
        key = pending.pop()
        if key in checked:
            continue
        e = turn.index[key]
        scope = e["origin_scope"]
        root = (
            imports[scope.split("/")[0]].parent
            if scope.startswith("import-")
            else log.public
        )
        original = e["origin_ref"]
        if scope.startswith("retained-"):
            require(
                e["session"] == 0
                and not e["dependencies"]
                and e["source_condition"] == {"source_ref": scope, "role": "current"},
                "invalid initial source",
            )
            checked[key] = "local_source"
        else:
            checked[key] = _original_file(log, turn, key, imports, index)
        if e["kind"] == "output":
            pending.extend(producer(turn, key, root))
        retained = scope.split("/")[-1]
        if retained.startswith("retained-"):
            require(
                e["kind"] == "source" and original == e["source_path"], "source path"
            )
            original = f"retained_sources/{retained}/projection/{original}"
        require(
            binary(root, original) == binary(log.public, key), "wrong original bytes"
        )
        pending.extend(e["dependencies"])
    return checked[ref]


def sources(log, events, imports):
    prior = None
    for item in events:
        raw = item.get("response", {})
        if raw.get("action") in ("finalize_hypothesis", "select_hypothesis_candidate"):
            try:
                t = log.at(item["turn"])
                nxt = log.at(t.number + 1)
                require(
                    nxt.phase == "code" and same(approved_projection(t), nxt.approved),
                    "not delivered to C",
                )
                item["confirmed_action"] = raw["action"]
                item.pop("unconfirmed_action", None)
            except MISSING as exc:
                item["unconfirmed_action"] = gap(exc)
        if "prior_visible" in item:
            turn = log.at(item["turn"])
            item["visible_code_notes"] = [
                {"ref": ref, "scope": entry["origin_scope"]}
                for ref, entry in turn.index.items()
                if ref.startswith("continuity/")
                and entry["phase"] == "code"
                and entry["kind"] == "note"
                and entry.get("availability") == "available"
            ]
        for doc in item.get("complete_before_response", []):
            t = log.at(item["turn"])
            entry = t.index[doc["ref"]]
            doc["author"] = entry["phase"]
            if doc["ref"].startswith("continuity/") and entry["kind"] in (
                "note",
                "output",
            ):
                doc.pop("origin", None)
                try:
                    doc["origin"] = origin(log, t, doc["ref"], imports)
                    doc.pop("missing_origin", None)
                except MISSING as exc:
                    doc["missing_origin"] = gap(exc)
            try:
                if doc["ref"].startswith("handoff-"):
                    copies = handoff_copies(log, t, entry["origin_ref"])
                    require(copies[entry["origin_ref"]] == doc["ref"], "wrong copy")
                    doc["selected"] = True
                if (
                    entry["phase"] == "code"
                    and entry["kind"] == "note"
                    and doc.get("origin")
                ):
                    if doc["origin"] == "fresh_import" and prior is None:
                        prior = timeline(imports["import-000001"].parents[1])
                    author = prior if doc["origin"] == "fresh_import" else log
                    require(
                        binary(log.public, doc["ref"])
                        == binary(author.public, entry["origin_ref"]),
                        "wrong C original",
                    )
                    doc.update(abandonment(author, entry))
            except MISSING as exc:
                doc["unverified_source"] = gap(exc)


def publications(log):
    rows = []
    for entry in read(log.public, "continuity/index.json")["entries"]:
        if (
            entry["kind"] != "note"
            or entry["phase"] != "code"
            or not entry["origin_scope"].startswith("session-")
        ):
            continue
        ref = "continuity/" + entry["ref"]
        note = {
            "ref": ref,
            "original": entry["origin_ref"],
            "session": entry["session"],
            "available": entry["availability"] == "available",
            "missing_dependencies": entry["missing_dependencies"],
        }
        try:
            require(
                binary(log.public, ref) == binary(log.public, entry["origin_ref"]),
                "changed note",
            )
            note.update(abandonment(log, entry))
        except MISSING as exc:
            note["unverified_abandonment"] = gap(exc)
        rows.append(note)
    return rows


def submission(log):
    """Show only verified edits and file names, never formal inputs, metrics or scores."""
    end = log.at(len(log.turns))
    require(
        end.phase == "code"
        and end.response.get("action", end.response.get("outcome"))
        in ("ready", "finalize_patch"),
        "missing final code decision",
    )
    (metrics,) = [
        p
        for p in path(log.root, "metrics").glob("*.json")
        if not p.name.startswith("v8_failure_")
    ]
    work = read(metrics.parent, metrics.name)["solver_workdirs"]
    original = path(log.root, "champions/champion_v1")
    candidate = Path(work["candidate"])
    require(
        work["champion"] == str(original)
        and candidate.parent == path(log.root, "candidate_workspaces"),
        "different formal workspaces",
    )
    before = tree(log.root, original.relative_to(log.root))
    after = tree(log.root, candidate.relative_to(log.root))
    (head,) = [
        p
        for p in path(log.public, "retained_sources").glob("retained-*")
        if read(p, "source.json")["original_path"] == str(candidate)
    ]
    require(
        tree(head, "tree") == after
        and read(head, "source.json")["kind"] == "accepted_head",
        "different accepted tree",
    )
    edits = _edits(end, end.state["latest_draft_patch"])
    changed = {
        key for key in before.keys() | after.keys() if before.get(key) != after.get(key)
    }
    require(
        edits
        and all(k in changed and after.get(k) == value for k, value in edits.items()),
        "submitted edits differ from active draft",
    )
    return {
        "turn": end.number,
        "revision": end.state["draft_revision"],
        "edits": sorted(edits),
        "other_changes_to_review": sorted(changed - edits.keys()),
    }


def view(row, disposition, details):
    root = Path(row["campaign_dir"])
    out = {"not_run": disposition["disposition"] == "not_run", "events": []}
    refs = sorted(path(root, "llm_traces").glob("*.json"))
    if out["not_run"]:
        require(not refs and not disposition.get("trace_refs"), "unrun slot has traces")
        return out
    if details:
        out.update(
            disposition=disposition["disposition"],
            evidence_status=disposition.get("evidence_status"),
        )
    try:
        (case,) = path(Path(row["initial_tree_ref"]), "data/research").glob("*.json")
        out.update(
            question=row["question"],
            instance=read(case.parent, case.name),
            seed=29,
            public_args={"time_limit_sec": 0.25}
            if row["problem"] == "cvrp"
            else {"time_limit_sec": 2, "max_iterations": 150},
        )
        require([str(p) for p in refs] == disposition["trace_refs"], "trace inventory")
        log = timeline(root)
        require(
            len(log.turns) == disposition["costs"]["physical_calls"]
            and all(t.question == out["question"] for t in log.turns.values()),
            "dispatch mismatch",
        )
    except MISSING as exc:
        out["events"] = list(unverified_dispatches(root, disposition))
        out["missing"] = gap(exc) if details else "incomplete evidence"
        return out
    imports = (
        {"import-000001": Path(row["previous_library"])} if row["imported"] else {}
    )
    for t in log.turns.values():
        try:
            out["events"].append(event(log, t, imports, details))
        except MISSING as exc:
            out["events"].append({"turn": t.number, "ok": t.ok, "missing": gap(exc)})
    if details:
        sources(log, out["events"], imports)
        out["executions"], out["pairs"] = executions(log, out)
        try:
            out["code_notes"] = publications(log)
        except MISSING as exc:
            out["missing_notes"] = gap(exc)
        try:
            out["attempts"] = attempts(root, len(refs))
        except MISSING as exc:
            out["missing_attempts"] = gap(exc)
        if any(a["entered_protocol"] for a in out.get("attempts", [])):
            try:
                out["submission"] = submission(log)
            except MISSING as exc:
                out["missing_submission"] = gap(exc)
    return out


def packet(row, disposition, details=False):
    aliases = {}
    data = clean(view(row, disposition, False), aliases)
    if details:
        data = clean(view(row, disposition, True))
        data["first_view_documents"] = {v: k for k, v in aliases.items()}
    body = OPTIONS.sub(
        "[redacted]", json.dumps(data, ensure_ascii=False, allow_nan=False)
    )
    require(not HIDDEN.search(body), "unredacted study identifiers")
    return json.loads(body)
