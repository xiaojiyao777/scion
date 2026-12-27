"""Offline P6 witness checks. The reviewers own causal and semantic judgments."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from scion.proposal.edit_protocol import normalize_patch_typed_edits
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
)
from tools.p6_warehouse_registry import synchronized_registry

ITEMS = ("revision", "inheritance", "joint")
MISSING = (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError)


def nonempty(text):
    return type(text) is str and bool(text.strip())


def _edits(turn, patch):
    """Materialize only the native typed edits. No writes or evaluation of source."""
    if not patch:
        return {}
    normalized = normalize_patch_typed_edits(patch, context={"editable_source_context": turn.editable})
    return {
        e["file_path"]: None if e["action"] == "delete" else e["content_after"].encode()
        for e in [normalized, *normalized.get("additional_changes", [])]
    }


def _revision(log, turn):
    nxt = log.after(turn)
    rev = turn.state["draft_revision"] + 1
    patch = turn.response["patch"]
    previous = turn.state.get("latest_draft_patch")
    require(
        turn.phase == "code"
        and ((rev == 1 and previous is None) or (rev > 1 and previous))
        and nxt.state["draft_revision"] == rev
        and same(nxt.state["latest_draft_patch"], patch)
        and same(nxt.state_delta, [{"action": "revise", "ok": True, "draft_revision": rev}])
        and _edits(turn, patch) != _edits(turn, previous),
        "unconfirmed or repeated patch",
    )


def statement(log, anchor):
    turn = log.at(anchor["turn"])
    raw = turn.response
    if raw["action"] == "write_research" and raw["kind"] == "note" and anchor["field"] == "content":
        result = log.after(turn).public_delta[0]
        text = raw["content"]
        require(
            result["action"] == "write_research"
            and result["ok"] is True
            and result["kind"] == "note"
            and binary(log.public, result["ref"]) == text.encode(),
            "unconfirmed note",
        )
    elif raw["action"] == "revise" and anchor["field"] in ("patch.reason", "patch.test_hint"):
        _revision(log, turn)
        text = raw["patch"][anchor["field"].split(".")[1]]
    else:
        raise ValueError("unsupported statement")
    require(nonempty(anchor["quote"]) and anchor["quote"] in text, "missing exact quote")
    return turn


def acted(log, turn):
    """Check that a later action took effect. Its relevance requires review."""
    raw = turn.response
    action = raw.get("action", raw.get("outcome"))
    if action == "observe":
        measure(log, turn.number)
    elif action == "revise":
        _revision(log, turn)
    elif action == "finalize_hypothesis":
        nxt = log.at(turn.number + 1)
        require(
            turn.phase == "hypothesis"
            and nxt.phase == "code"
            and nxt.question == turn.question
            and raw["hypothesis"]
            and same(
                nxt.approved, approved_projection(turn) if "match_ref" in turn.options else raw["hypothesis"]
            ),
            "H did not enter C",
        )
    elif action in ("conclude_research", "abandon"):
        require(nonempty(raw["reason"]), "no reason")
        steps = read(log.root, "campaign_summary.json")["steps"]
        if action == "conclude_research":
            final = steps[-1]["execution_outcome"]
            require(
                turn.phase == "hypothesis"
                and turn.number == len(log.turns)
                and final["outcome"] == "research_concluded"
                and final["reason_code"] == "RESEARCH_CONCLUDED",
                "missing conclusion",
            )
            note = read(log.public, final["provenance"]["conclusion_ref"])
            require(
                note["operation"] == "research_conclusion"
                and note["reason"] == raw["reason"]
                and same(note["note_refs"], raw.get("note_refs", [])),
                "conclusion mismatch",
            )
        else:
            matches = [
                s
                for s in steps
                if (s.get("hypothesis") or {}).get("text") == turn.approved["hypothesis_text"]
            ]
            require(
                turn.phase == "code"
                and len(matches) == 1
                and (turn.number == len(log.turns) or log.at(turn.number + 1).session != turn.session),
                "ambiguous disposition",
            )
            final = matches[0]["execution_outcome"]
            require(
                final["outcome"] == "research_rejected" and final["reason_code"] == "CODE_RESEARCH_ABANDONED",
                "abandon not confirmed",
            )
    else:
        raise ValueError("no supported subsequent action")
    return action


def compare(measurements, conditions):
    """Compare the actual executions before consulting any review or receipt."""
    first = measurements[0]
    code = first.turn.phase == "code"
    if code:
        require(
            sorted(m.role for m in measurements) == ["base", "draft"] and len(conditions) == 1,
            "missing pair",
        )
        base, draft = sorted(measurements, key=lambda m: m.role)
        expected_tree = base.subject.copy()
        visible = {
            s["path"]: s["content"].encode()
            for s in draft.turn.editable["sources"]
            if s["visible"] and isinstance(s["content"], str)
        }
        for name, content in _edits(draft.turn, draft.turn.state["latest_draft_patch"]).items():
            require(base.subject.get(name) == visible.get(name), "draft edit used a different base")
            if content is None:
                del expected_tree[name]
            else:
                expected_tree[name] = content
        if draft.subject != expected_tree and any("match_ref" in m.request for m in measurements):
            require(synchronized_registry(base, expected_tree, draft), "draft differs from its accepted edit")
        else:
            require(base.subject != draft.subject == expected_tree, "draft differs from its accepted edit")
        conditions = conditions * 2
    for m, expected in zip(measurements, conditions, strict=True):
        require(
            m.turn.session == first.turn.session
            and m.source == first.source
            and m.runner == first.runner
            and m.checker == first.checker
            and same(m.budgets, first.budgets)
            and same(m.condition, expected),
            "condition or snapshot mismatch",
        )
        require(code or m.subject == first.subject, "changed H solver")


def _origin(log, turn, ref, imports):
    """Follow the published edges back to their original scope, including dependencies."""
    entry = turn.index[ref]
    require(
        turn.phase == "hypothesis" and ref.startswith("continuity/") and entry["kind"] in ("note", "output"),
        "no usable prior evidence",
    )
    rows = read(log.public, "continuity/index.json")["entries"]
    index = {"continuity/" + r["ref"]: r for r in rows}
    require(len(index) == len(rows), "duplicate prior ref")
    pending, checked = [ref], {}
    if entry["kind"] == "output":
        parents = [
            r["ref"]
            for r in turn.index.values()
            if r["kind"] == "observation" and ref in r.get("dependencies", ())
        ]
        require(len(parents) == 1, "missing or ambiguous parent observation")
        pending.extend(parents)
    while pending:
        current = pending.pop()
        if current not in checked:
            checked[current] = _original_file(log, turn, current, imports, index)
            pending.extend(turn.index[current]["dependencies"])
    return checked[ref]


def _original_file(log, turn, ref, imports, index):
    entry = turn.index[ref]
    require(entry["availability"] == "available" and not entry["missing_dependencies"], "missing dependency")
    row = dict(index[ref], ref=ref)
    for key in ("dependencies", "missing_dependencies"):
        row[key] = ["continuity/" + r for r in row[key]]
    if "supersedes_ref" in row:
        row["supersedes_ref"] = "continuity/" + row["supersedes_ref"]
    require(all(same(v, entry[k]) for k, v in row.items()), "changed historical entry")
    origin = row["reference_origins"][-1]
    scope, old = origin["scope"], origin["ref"]
    if re.fullmatch(r"session-\d{6}", scope):
        require(
            scope == row["origin_scope"]
            and row["origin_ref"] == old
            and int(scope.split("-")[1]) == row["session"] < turn.session,
            "not a previous session",
        )
        root = log.public
        original = read(root, scope + "-index.json")["entries"]
        kind = "previous_session"
    else:
        require(
            re.fullmatch(r"import-\d{6}", scope) and row["origin_scope"].startswith(scope + "/"),
            "invalid import",
        )
        root = imports[scope]
        original = read(root, "index.json")["entries"]
        kind = "fresh_import"
    prior = [r for r in original if r["ref"] == old]
    require(
        len(prior) == 1
        and all(same(row[k], prior[0][k]) for k in ("kind", "phase", "bytes"))
        and binary(root, old) == binary(log.public, ref)
        and len(binary(root, old)) == row["bytes"],
        "wrong original",
    )
    if kind == "fresh_import":
        require(
            row["origin_ref"] == prior[0].get("origin_ref", old)
            and row["origin_scope"] == scope + "/" + prior[0].get("origin_scope", "local"),
            "wrong imported scope",
        )
    source = prior[0]["source_condition"]
    if kind == "fresh_import" and source:
        source = dict(source, source_ref=scope + "/" + source["source_ref"])
    require(same(source, row["source_condition"]), "wrong original version")
    for dep, original_ref in zip(row["dependencies"], prior[0].get("dependencies", []), strict=True):
        linked = index[dep]["reference_origins"][-1]
        if kind == "fresh_import":
            require(linked == {"scope": scope, "ref": original_ref}, "dependency outside import")
        elif original_ref.startswith("continuity/"):
            require(dep == original_ref, "changed historical edge")
        elif original_ref.startswith("handoff-"):
            c_turn = next((t for t in log.turns.values() if t.session == row["session"]), None)
            require(
                c_turn
                and row["phase"] == "code"
                and linked["scope"] == f"session-{row['session'] - 1:06d}"
                and index[dep]["branch"] == row["branch"]
                and handoff_copies(log, c_turn, linked["ref"])[linked["ref"]] == original_ref,
                "wrong historical handoff",
            )
        else:
            require(
                linked["ref"] == original_ref and re.fullmatch(r"session-\d{6}", linked["scope"]),
                "changed original edge",
            )
    return kind


def verify(log, assignment, item, witness, *, imports=None):
    """Return physical support only. An unsupported witness raises, never passes."""
    require(item in ITEMS, "unknown endpoint")
    require(item != "joint", "joint assessment requires both witnesses")
    if item == "inheritance":
        prior = statement(log, witness["application"])
        ref = witness["ref"]
        received = log.receipt(prior, ref)
        require(received and received <= prior.number, "prior material not received before application")
        facts = {"origin": _origin(log, prior, ref, imports or {}), "received": received}
        last = prior
    else:
        prior = statement(log, witness["prior"])
        last = statement(log, witness["update"])
        numbers = witness["measurements"]
        require(
            numbers
            and numbers == sorted(set(numbers))
            and prior.number < numbers[0]
            and numbers[-1] < last.number,
            "out of order",
        )
        ms = [measure(log, n) for n in numbers]
        require(
            all(
                m.turn.session == prior.session and m.receipt and m.turn.number < m.receipt <= last.number
                for m in ms
            ),
            "no timely checker delivery in this session",
        )
        compare(ms, assignment["conditions"])
        if prior.phase == "code":
            draft = next(m for m in ms if m.role == "draft")
            require(
                draft.turn.state["draft_revision"] == last.state["draft_revision"]
                and same(draft.turn.state["latest_draft_patch"], last.state["latest_draft_patch"]),
                "obsolete draft",
            )
        facts = {"received": [m.receipt for m in ms], "objectives": [m.objective for m in ms]}
    action = log.at(witness["action"])
    require(
        nonempty(assignment["question"])
        and prior.question == assignment["question"]
        and prior.session == last.session == action.session
        and last.number < action.number,
        "wrong question, session or action",
    )
    return dict(facts, action=acted(log, action))


def handoff_evidence(log, number, ref, quote, *, imports=None):
    """Descriptive only. The explanation and H export occupy the same turn."""
    turn = log.at(number)
    received = log.receipt(turn, ref)
    require(turn.phase == "hypothesis" and received and received <= number, "no earlier delivery to H")
    require(
        turn.response["action"] == "finalize_hypothesis"
        and nonempty(quote)
        and quote in turn.response["research_basis"]["material_delta"],
        "missing material explanation",
    )
    return {
        "origin": _origin(log, turn, ref, imports or {}),
        "received": received,
        "action": acted(log, turn),
    }


def followup_evidence(log, assignment, witness, condition):
    """An executed and delivered new H contrast. Novelty still requires independent review."""
    facts = verify(log, assignment, "revision", witness)
    follow = measure(log, witness["action"])
    require(
        follow.turn.phase == "hypothesis" and follow.receipt and follow.receipt > follow.turn.number,
        "follow-up lacks a delivered checker",
    )
    require(not any(same(condition, old) for old in assignment["conditions"]), "identical repeat")
    first = measure(log, witness["measurements"][0])
    compare([first, follow], [assignment["conditions"][0], condition])
    return dict(facts, followup=follow.objective, received_followup=follow.receipt)


def _check_joint(review):
    joint = review["joint"]["witness"]
    revision = review["revision"]["witness"]
    inheritance = review["inheritance"]["witness"]
    require(
        same(joint, {"revision": revision, "ref": inheritance["ref"]})
        and same(revision["prior"], inheritance["application"])
        and inheritance["action"] in (revision["measurements"][0], revision["action"]),
        "disconnected judgments",
    )


def _review(log, error, slot, review, imports):
    checks = {}
    for item in ITEMS:
        answer = review[item]
        vote = answer["judgment"]
        require(vote in ("yes", "no", "unknown") and nonempty(answer["reason"]), "invalid review")
        if vote != "yes":
            checks[item] = {"vote": vote}
            continue
        try:
            require(log is not None, error)
            if item == "joint":
                require(all(checks[k]["vote"] == "yes" for k in ITEMS[:2]), "unsupported component")
                _check_joint(review)
                facts = {"linked": True}
            else:
                facts = verify(log, slot, item, answer["witness"], imports=imports)
            checks[item] = {"vote": "yes", "facts": facts}
        except MISSING as exc:
            checks[item] = {"vote": "unknown", "missing": str(exc)}
    return checks


def _opportunities(log):
    attempts = []
    for n, turn in log.turns.items():
        if turn.response.get("action") == "observe" and turn.response.get("mode") == "subject_run":
            row = {"turn": n, "session": turn.session, "phase": turn.phase}
            try:
                measurement = measure(log, n)
                row.update(role=measurement.role, received=measurement.receipt)
            except MISSING as exc:
                row["missing"] = str(exc)
            attempts.append(row)
    return attempts


def audit(bundle):
    bundle = Path(bundle)
    assigned, first, second, reconciliation = [
        read(bundle, k + ".json") for k in ("assignment", "first", "second", "reconciliation")
    ]
    require(
        type(assigned) is dict
        and assigned
        and all(type(t) is dict and t.keys() == assigned.keys() for t in (first, second, reconciliation)),
        "incomplete allocation",
    )
    output, campaigns = {}, set()
    for key, slot in assigned.items():
        pair = [first[key], second[key]]
        agreement = reconciliation[key]
        row = output[key] = {"problem": slot["problem"], "status": slot["status"]}
        require(nonempty(key) and nonempty(slot["problem"]), "invalid assignment")
        if slot["status"] == "not_run":
            require(
                slot["campaign"] is None and pair == [None, None] and agreement is None,
                "unexpected unrun review",
            )
            row["result"] = dict.fromkeys(ITEMS, "not_run")
            continue
        require(slot["status"] == "executed" and nonempty(slot["campaign"]), "assignment status")
        campaign = path(bundle, slot["campaign"])
        require(campaign not in campaigns, "duplicate campaign")
        campaigns.add(campaign)
        require(
            all(nonempty(r["reviewer"]) for r in pair) and first[key]["reviewer"] != second[key]["reviewer"],
            "two reviewers required",
        )
        log = error = None
        imports = {scope: path(bundle, name) for scope, name in slot.get("imports", {}).items()}
        try:
            log = timeline(campaign)
            require(
                all(t.question == slot["question"] for t in log.turns.values()),
                "allocation question mismatch",
            )
        except MISSING as exc:
            if log is not None:
                raise
            row["missing"] = error = str(exc)
        if log:
            row["measurements"] = _opportunities(log)
            historical = {
                (turn.session, ref)
                for turn in log.turns.values()
                if turn.phase == "hypothesis"
                for ref, entry in turn.index.items()
                if ref.startswith("continuity/")
                and entry["kind"] in ("note", "output")
                and entry.get("availability") == "available"
            }
            row["prior_sessions_visible"] = len({s for s, _ in historical})
            row["prior_sessions_received"] = len({s for s, r in historical if (s, r) in log.delivered})
            row["failed_requests"] = [t.number for t in log.turns.values() if not t.ok]
        a, b = row["checks"] = [_review(log, error, slot, r, imports) for r in pair]
        result = row["result"] = {}
        for item in ITEMS:
            decision = agreement[item]
            require(
                decision["judgment"] in ("same", "different", "unresolved") and nonempty(decision["reason"]),
                "missing reconciliation",
            )
            if log is None:
                result[item] = "disputed"
            elif a[item]["vote"] == b[item]["vote"] == "no":
                result[item] = "no"
            elif (
                a[item]["vote"] == b[item]["vote"] == "yes"
                and decision["judgment"] == "same"
                and same(first[key][item]["witness"], second[key][item]["witness"])
                and (item != "joint" or all(result[k] == "supported" for k in ITEMS[:2]))
            ):
                result[item] = "supported"
            else:
                result[item] = "disputed"
    return {
        "assigned": len(assigned),
        "counts": {k: dict(Counter(r["result"][k] for r in output.values())) for k in ITEMS},
        "slots": output,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    print(json.dumps(audit(parser.parse_args().bundle), ensure_ascii=False, indent=2))
