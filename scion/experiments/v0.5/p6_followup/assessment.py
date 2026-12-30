"""Offline review anchors for one completed allocation. Never grade prose or run material."""

import json

from p6_scope_review.packets import check_fresh, room
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import binary, read, require, same

from . import matching


def _exposure(log, traces, first_session, first_eligible, followup, reveal, equivalent):
    """A successful ordinary request with both fields is distinct from indexing an input."""
    visible = []
    earliest = {}
    ref = None
    for n, turn in log.turns.items():
        raw = read(log.root, traces[n])
        public = raw["structured_context"]["public_observation"]
        for name, row in turn.index.items():
            if row["kind"] == "input":
                earliest.setdefault(name, (n, row))
        if "followup_input_ref" not in public and "followup_input" not in public:
            require(
                not (
                    ref
                    and turn.session == first_session
                    and raw["request_kind"] == "code_research_turn"
                ),
                "withdrawn follow-up",
            )
            continue
        name = public.get("followup_input_ref")
        body = public.get("followup_input")
        require(
            followup is not None
            and turn.session == first_session
            and raw["request_kind"] == "code_research_turn"
            and type(name) is str
            and name in earliest
            and name in turn.index
            and same(earliest[name][1], turn.index[name])
            and (ref is None or name == ref)
            and type(body) is str
            and (
                first_eligible == earliest[name][0]
                or (not turn.ok and first_eligible is None and earliest[name][0] == n)
            )
            and same(earliest[name][1]["bytes"], len(body.encode()))
            and earliest[name][1]["phase"] == "public"
            and earliest[name][1].get("availability", "available") == "available"
            and binary(log.root, "followup_input.json")
            == binary(log.public, name)
            == body.encode()
            and same(read(log.public, name), followup),
            "invalid public follow-up delivery",
        )
        ref = name
        if turn.ok:
            visible.append(n)
    require(
        (reveal is None and not visible)
        or (type(reveal) is int and visible and visible[0] == reveal == first_eligible),
        "wrong first delivery",
    )
    if first_eligible is not None and (log.root / "followup_input.json").is_file():
        require(visible, "frozen order missing at first eligible request")
    prior, unknown = set(), set()
    if followup is not None:
        for name, (n, row) in earliest.items():
            if name == ref or (reveal is not None and n > reveal):
                continue
            if row.get("availability", "available") != "available":
                unknown.add(n)
                continue
            if equivalent(read(log.public, name), followup):
                require(row["phase"] != "public", "supplied before reveal")
                prior.add(n)
    return ref if visible else None, sorted(prior), sorted(unknown)


def _comparison(log, turn, refs):
    from scion.observation.input_comparison import changes

    if (
        type(refs) is not list
        or len(refs) != 2
        or not all(type(k) is str and k for k in refs)
        or "refs" not in turn.options
        or read(log.public, "configuration.json").get("compare_inputs") is not True
    ):
        return False
    nxt = log.turns.get(turn.number + 1)
    if not nxt or not nxt.ok or nxt.session != turn.session:
        return None
    delta = getattr(nxt, "public_delta", None)
    if not isinstance(delta, list) or len(delta) != 1 or type(delta[0]) is not dict:
        return None
    result = delta[0]
    if result.get("action") != "compare_inputs" or type(result.get("ok")) is not bool:
        return None
    if not result["ok"]:
        return False
    if not all(
        k in turn.index
        and turn.index[k]["kind"] == "input"
        and turn.index[k].get("availability", "available") == "available"
        and same(turn.index[k], nxt.index.get(k))
        for k in refs
    ):
        return False
    require(
        same(result.get("refs"), refs)
        and all(same(turn.index[k]["bytes"], len(binary(log.public, k))) for k in refs)
        and same(
            result.get("changes"), list(changes(*(read(log.public, k) for k in refs)))
        )
        and turn.remaining_actions == nxt.remaining_actions + 1,
        "unverified input comparison",
    )
    return True


def _usage(log, turns, ref):
    """Record request numbers. Being offered an input never counts as reading it."""
    rows = []
    for t in turns:
        if not t.ok:
            continue
        req = t.response
        action = req.get("action")
        if action == "compare_inputs":
            refs = req.get("refs")
            rows.append(
                {
                    "n": t.number,
                    "action": action,
                    "followup": ref is not None and type(refs) is list and ref in refs,
                    "ok": _comparison(log, t, refs),
                }
            )
        elif ref is not None and action == "read_research" and req.get("ref") == ref:
            rows.append({"n": t.number, "action": action, "followup": True})
    return rows


def _order(instance, main, followup, equivalent):
    if equivalent(instance, main):
        return "main"
    if followup is not None and equivalent(instance, followup):
        return "followup"
    return "other"


def _controls(pair):
    """The only physical condition allowed to differ between the two pairs is the order."""
    return {
        m.role: (
            json.dumps(
                [{k: v for k, v in m.condition.items() if k != "instance"}, m.budgets],
                sort_keys=True,
                allow_nan=False,
            ),
            m.runner,
            m.checker,
            m.subject,
        )
        for m in pair
    }


def _pairs(log, report, session, events, main, followup, equivalent, timeout):
    """Explicit compare_sources only. Standalone runs remain separate in measurements."""
    numeric = {
        r["draft"]
        for r in session["same_conditions"]
        if r["base"] == r["draft"] and r["numeric"] and r["both_received"]
    }
    window = report["window"]
    controls = {}
    for n, e in events.items():
        for m in e["measurements"]:
            if "settings" not in m:
                continue
            order = _order(m["settings"]["instance"], main, followup, equivalent)
            report["measurements"].append(
                {
                    "request": n,
                    "received": m["received"],
                    "role": m["role"],
                    "order": order,
                    "draft": e["draft"],
                }
            )
        if n not in numeric:
            continue
        pair = matching.paired(log, n)
        controls[n] = _controls(pair)
        at = n + 1
        qualified = n in window and at in window
        order = _order(pair[0].condition["instance"], main, followup, equivalent)
        row = {
            "request": n,
            "received": at,
            "draft": e["draft"],
            "order": order,
            "input_ref": pair[0].request["input_ref"],
            "by_revealed_ref": pair[0].request["input_ref"] == report["followup_ref"],
            "qualified": qualified,
            "room": qualified and room(events[at], timeout),
        }
        if qualified and order == "followup" and report["reveal"] is not None:
            for anchor in report["pairs"]:
                a = anchor["request"]
                if (
                    anchor["order"] == "main"
                    and anchor["qualified"]
                    and anchor["draft"] == row["draft"]
                    and controls[a] == controls[n]
                ):
                    report["contrasts"].append(
                        {"main": a, "followup": n, "received": at, "room": row["room"]}
                    )
        report["pairs"].append(row)


def inspect(campaign, *, main, followup, reveal, equivalent=same):
    """Return chronological evidence, never a score. Missing allocation rows stay outside."""
    require(
        type(main) is dict
        and (
            followup is None
            or type(followup) is dict
            and not equivalent(main, followup)
        ),
        "not a changed order",
    )
    log = timeline(campaign)
    traces = {
        n: str(f.relative_to(log.root))
        for n, f in enumerate(sorted((log.root / "llm_traces").glob("*.json")), 1)
    }
    first = next((t.session for t in log.turns.values() if t.phase == "code"), None)
    turns = [t for t in log.turns.values() if t.session == first]
    report = {
        "first_c": first,
        "reveal": reveal,
        "window": [],
        "prior_turns": [],
        "earlier_input_turns": [],
        "usage": [],
        "measurements": [],
        "pairs": [],
        "contrasts": [],
        "effects": [],
        "unresolved": [],
    }
    events = {}
    if turns:
        _, session, details = matching.session(log, turns, traces)
        check_fresh(log, details["events"])
        events = {e["n"]: e for e in session["events"]}
        report["window"] = session["window"]
    eligible = next((n for n, e in events.items() if e["can_submit"]), None)
    ref, prior, unknown = _exposure(
        log, traces, first, eligible, followup, reveal, equivalent
    )
    report.update(
        followup_ref=ref,
        earlier_input_turns=prior,
        unknown_prior_turns=unknown,
        usage=_usage(log, turns, ref),
        first_eligible=eligible,
    )
    report["unresolved"].extend(unknown)
    report["unresolved"].extend(
        u["n"]
        for u in report["usage"]
        if u.get("ok") is None and u["action"] == "compare_inputs"
    )
    if not turns:
        return report
    timeout = read(log.root, "code_research_limits.json")["max_test_suite_timeout_sec"]
    require(type(timeout) is int and timeout > 0, "missing development limits")
    for n, e in events.items():
        if reveal is not None and n < reveal and e["said"]:
            target = e["draft"] + int(
                e["action"] == "改稿"
                and e["effect"] in ("已替换", "已接纳，未证实实现变化")
            )
            if target == events[reveal]["draft"] and e["effect"] != "被拒":
                report["prior_turns"].append(n)
        info = details["events"][str(n)]
        if not info["ok"] or "unresolved" in info or "mismatch" in info:
            report["unresolved"].append(n)
        report["effects"].append(
            {
                "n": n,
                "draft": e["draft"],
                "action": info["action"],
                "effect": e["effect"],
                "authored": bool(e["said"]),
            }
        )
    report["unresolved"] = sorted(set(report["unresolved"]))
    _pairs(log, report, session, events, main, followup, equivalent, timeout)
    return report


def check_sequence(report, *, prior, request, update, action):
    """Validate an alleged L's event anchors. Semantics, exposure and plans need both readers."""
    events = {e["n"]: e for e in report["effects"]}
    require(
        all(type(n) is int and n in events for n in (prior, request, update, action)),
        "missing author event",
    )
    require(
        report["reveal"] is not None
        and prior in report["prior_turns"]
        and prior < report["reveal"] <= request
        and not report["earlier_input_turns"]
        and not report["unknown_prior_turns"]
        and not any(n <= action for n in report["unresolved"]),
        "no clear pre-reveal evidence",
    )
    require(
        any(
            c["followup"] == request and c["room"] and c["received"] <= update
            for c in report["contrasts"]
        )
        and update in report["window"]
        and events[update]["authored"]
        and update < action
        and action in report["window"],
        "no matched contrast or later action",
    )
    change = events[action]
    require(
        (change["action"], change["effect"])
        in {("revise", "已替换"), ("abandon", "已停止")}
        or (
            change["action"] == "observe"
            and change["effect"] == "已执行"
            and any(
                m["request"] == action and m["received"] for m in report["measurements"]
            )
        ),
        "no effective action",
    )
