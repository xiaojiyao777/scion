"""Check roles, chronology and verbatim references. Meaning remains with the readers."""

from p6_choice_factorial.packets import quote_numbers, strings
from tools.p6_loop_evidence import require
from tools.p6_research_loop import nonempty

METRICS = "HTDXOPRL"
ORIGINS = ("created", "selected", "assigned", "handoff", "main", "none", "unknown")


def validate_first(row, packet):
    require(
        set(row) == {"H", "C", "source", "visible"}
        and row["source"] in ("adopted", "own", "none", "unknown"),
        "invalid first ballot",
    )
    for role in ("H", "C"):
        v = row[role]
        require(
            set(v) == {"status", "claim", "why", "reason"}
            and v["status"] in ("plan", "prediction", "none", "unknown")
            and nonempty(v["reason"]),
            "invalid commitment",
        )
        events = {e["n"]: e["said"] for e in packet[role]["events"]}
        claims = quote_numbers(v["claim"], events)
        quote_numbers(v["why"], events)
        require(claims or v["status"] in ("none", "unknown"), "missing prior quote")
        if packet[role].get("early_cut"):
            require(
                v["status"] != "none",
                "early cutoff requires unknown when prediction is unavailable",
            )
        if packet[role]["status"] != "recorded":
            require(
                v["status"]
                == ("unknown" if packet[role]["status"] == "missing" else "none"),
                "wrong status for unavailable evidence",
            )
    visible = {}
    for item in packet["visible"]:
        visible.setdefault(item["n"], []).extend(item["words"])
    receipt = quote_numbers(row["visible"], visible)
    require(
        (row["C"]["status"] in ("plan", "prediction"))
        == (row["source"] in ("own", "adopted")),
        "wrong origin for commitment",
    )
    if row["source"] == "adopted":
        require(
            receipt and max(receipt) <= min(n for n, _ in row["C"]["claim"]),
            "adoption before receipt",
        )


def _link(cites, role, part, prior, needed, discovery, conflict):
    prefix = "h_" if role == "H" else ""
    events = {e["n"]: e for e in part["events"]}
    tests = quote_numbers(
        cites[prefix + "test"],
        {n: [e["action"], e["said"]] for n, e in events.items() if e["measurements"]},
    )
    receipts = cites[prefix + "received"]
    heard = quote_numbers(
        receipts, {n: [r["text"] for r in e["received"]] for n, e in events.items()}
    )
    if not needed:
        return tests, heard
    require(
        prior["status"] in ("plan", "prediction") and tests and heard,
        "missing precommitment, measurement or receipt",
    )
    claims = prior["claim"] + (prior["why"] if discovery else [])
    require(
        claims
        and (not discovery or prior["why"])
        and max(n for n, _ in claims) <= min(tests),
        "missing or late prediction or reason",
    )
    sources = set()
    for n, text in receipts:
        linked = {
            r["from"]
            for r in events[n]["received"]
            if r["from"] in tests
            and r["from"] < n
            and any(text in phrase for phrase in strings(r["text"]))
        }
        require(linked, "receipt does not cite this measurement")
        sources.update(linked)
    require(sources == set(tests), "no complete delivery for cited test")
    for n in tests:
        measured = events[n]["measurements"]
        if len(measured) == 2 and {m["role"] for m in measured} == {"base", "draft"}:
            # Both sides must be present in the received packet. Semantic coverage
            # of the quotes is checked independently by the chair.
            roles = {
                r["role"]
                for k in heard
                for r in events[k]["received"]
                if r["from"] == n
            }
            require(roles == {"base", "draft"}, "incomplete observed pair")
    if conflict:
        conditions = {
            m.get("condition") for n in tests for m in events[n]["measurements"]
        }
        if discovery:
            require(
                "范围内其他单" in conditions,
                "assigned input is not self-discovery",
            )
        require(
            conditions & {"题面指定", "范围内其他单"},
            "main order alone cannot establish a boundary",
        )
    return tests, heard


def validate_final(row, first, packet):
    require(
        set(row) == {"votes", "origin", "cites", "reason", "other", "exposure"}
        and all(nonempty(row[k]) for k in ("reason", "other", "exposure"))
        and set(row["votes"]) == set(METRICS)
        and set(row["origin"]) == {"H", "C"}
        and set(row["cites"])
        == {"h_test", "h_received", "test", "received", "update", "action"},
        "invalid final ballot",
    )
    votes, cites = row["votes"], row["cites"]
    yes = {k for k, v in votes.items() if v == "Y"}
    for role, keys in (("H", "H"), ("C", "TDXOPRL")):
        status = packet[role]["status"]
        allowed = (
            {"?"}
            if status == "missing"
            else {"Y", "N", "?"}
            if status == "recorded"
            else {"NA"}
        )
        require(
            {votes[k] for k in keys} <= allowed and row["origin"][role] in ORIGINS,
            "wrong vote or origin",
        )
        discovery = ("H" if role == "H" else "D") in yes
        if discovery:
            require(
                row["origin"][role] in ("created", "selected"),
                "assigned input is not self-discovery",
            )
        tests, heard = _link(
            cites,
            role,
            packet[role],
            first[role],
            bool(yes.intersection(keys)),
            discovery,
            discovery or (role == "C" and "X" in yes),
        )
    require(
        ("T" not in yes or first["source"] == "adopted")
        and ("D" not in yes or "X" in yes)
        and ("O" not in yes or "X" in yes)
        and (not yes.intersection("PRL") or "O" in yes)
        and ("P" not in yes or first["C"]["status"] == "plan")
        and ("L" not in yes or "R" in yes and "P" not in yes),
        "contradictory chain",
    )
    c = packet["C"]
    events = {e["n"]: e for e in c["events"]}
    updates = quote_numbers(cites["update"], {n: e["said"] for n, e in events.items()})
    actions = quote_numbers(
        cites["action"],
        {n: [e["action"], e["effect"], e["said"]] for n, e in events.items()},
    )
    if "O" in yes:
        if packet.get("specified"):
            require(
                row["origin"]["C"] == "assigned"
                and any(
                    m.get("condition") == "题面指定"
                    for n in tests
                    for m in events[n]["measurements"]
                ),
                "assigned response must use the supplied order",
            )
        require(
            set(tests + heard) <= set(c["window"])
            and events[max(heard)]["repair_room"],
            "outside first qualified window or no room",
        )
    if "R" in yes:
        require(
            updates and max(heard) <= min(updates) and set(updates) <= set(c["window"]),
            "change of mind before evidence or after decision",
        )
    if yes.intersection("LP"):
        require(
            actions
            and min(actions) >= max(heard)
            and (
                "L" not in yes
                or (
                    max(updates) < min(actions)
                    and events[min(actions)]["effect"] != "已导出"
                )
            )
            and min(actions) in c["window"]
            and all(
                events[n]["effect"] in ("已执行", "已替换", "已停止", "已导出")
                for n in actions
            ),
            "no effective subsequent action",
        )
