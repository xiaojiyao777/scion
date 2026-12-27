"""Physical prerequisites for positive votes, then full-allocation descriptive contrasts."""

from collections import Counter

from tools.p6_loop_evidence import require

KEYS = "DMVAPpGQSRELIiTtJjKk"
EXTERNAL = "PITJK"


def verified(key, times, source):
    """Check event order, source and delivery only. Do not infer meaning or causality."""
    events = {e["turn"]: e for e in source["events"]}
    rows = [events[t] for t in times]
    if not all(e.get("ok") and "response" in e for e in rows):
        return False
    checks = {m["turn"]: m for m in source["executions"]}

    def received(t, r):
        return t < r and checks.get(t, {}).get("receipt") == r

    def current(t):
        m = checks[t]
        return m.get("current") and m.get("main_settings")

    def action(n):
        return bool(
            checks.get(n, {}).get("checker") or events[n].get("confirmed_action")
        )

    if key == "V":
        return times[0] <= times[-1] == len(events) and (
            rows[-1].get("confirmed_action") == "conclude_research"
            or source.get("submission", {}).get("turn") == times[-1]
        )
    if len({e["session"] for e in (rows[:-1] if key in "Tt" else rows)}) != 1:
        return False
    if key == "D":
        n, r = times
        return (
            received(n, r)
            and current(n)
            and not any(
                current(t) or "unknown_condition" in checks[t] for t in checks if t < n
            )
        )
    if key == "M":
        b, br, d, dr, end = times
        decision = rows[-1]
        terminal = decision["response"].get(
            "action", decision["response"].get("outcome")
        )
        return (
            received(b, br)
            and received(d, dr)
            and current(b)
            and current(d)
            and max(br, dr) <= end
            and decision["active_revision"] == checks[d]["revision"]
            and (
                decision.get("confirmed_action") in ("abandon", "revise")
                or (
                    terminal in ("ready", "finalize_patch")
                    and any(
                        a["last_turn"] == end and a.get("patches_completed")
                        for a in source.get("attempts", [])
                    )
                )
            )
            and any(
                p["base"] == b and p["draft"] == d and p.get("strict")
                for p in source["pairs"]
            )
        )
    if key == "A":
        note, end = times
        return any(
            c["available"]
            and not c["missing_dependencies"]
            and c.get("abandoned_by", {}).get("note") == note
            and c["abandoned_by"]["abandon"] == end
            for c in source.get("code_notes", [])
        )
    if key in "GL":
        base, br, prior, variant, vr, interpretation, *after = times
        return (
            received(base, br)
            and received(variant, vr)
            and prior < variant
            and max(br, vr) <= interpretation
            and checks[variant]["own_input"]
            and base in checks[variant]["controlled_against"]
            and (
                not after
                if key == "G"
                else len(after) == 1 and interpretation < after[0] and action(after[0])
            )
        )
    if key in "QSR":
        prior, run, receipt, *after = times
        if not (prior < run and received(run, receipt)):
            return False
        if key == "Q":
            return not after
        if key == "S":
            return len(after) == 1 and receipt <= after[0]
        return len(after) == 2 and receipt <= after[0] < after[1] and action(after[1])
    if key == "E":
        prior, n, r, idea, test, result = times
        return (
            prior < n and received(n, r) and r <= idea < test and received(test, result)
        )
    received_at, application, *rest = times
    if key in "Kk":
        application = times[3]
    origin = "fresh_import" if key in EXTERNAL else "previous_session"
    if (
        rows[0]["phase"] != "hypothesis"
        or received_at > application
        or not any(
            doc.get("origin") == origin and (key not in "Pp" or "abandoned_by" in doc)
            for doc in rows[0].get("complete_before_response", [])
        )
    ):
        return False
    if key in "Jj":
        return verified("R", [application, *rest], source)
    if key in "Kk":
        return verified("L", times[1:], source)
    if key in "Tt":
        return (
            rest == [application + 1]
            and rows[-1]["phase"] == "code"
            and rows[1].get("confirmed_action")
            in ("finalize_hypothesis", "select_hypothesis_candidate")
        )
    return len(rest) == 1 and application < rest[0] and action(rest[0])


def affected(source):
    """Gaps that make a double negative uncertain. Never infer receipt from a missing artifact."""
    events = source.get("events", [])
    if "missing" in source or any(
        "missing" in e or e.get("unverified") for e in events
    ):
        return set(KEYS)
    gaps = set()
    runs = source.get("executions", [])
    roles = {r.get("role") for r in runs}
    code_pair = {"base", "draft"} <= roles
    if "missing_attempts" in source:
        gaps.add("V")
        if code_pair or not events:
            gaps.add("M")
    if "missing_submission" in source:
        gaps.add("V")
    if "missing_notes" in source or any(
        n.get("unverified_abandonment") or n.get("missing_dependencies")
        for n in source.get("code_notes", [])
    ):
        gaps.add("A")
    for event in events:
        if "unconfirmed_action" in event:
            raw = event.get("response", {})
            kind = raw.get("action", raw.get("outcome"))
            if kind == "abandon":
                gaps.add("A")
            elif kind == "conclude_research":
                gaps.add("V")
        for doc in event.get("complete_before_response", []):
            scope = doc.get("origin_scope", "")
            imported = (
                scope.startswith("import-") or doc.get("origin") == "fresh_import"
            )
            local = (
                scope.startswith("session-") or doc.get("origin") == "previous_session"
            )
            if "missing_origin" in doc:
                keys = (
                    "ITJK"
                    if doc.get("author") == "hypothesis" or doc.get("kind") == "output"
                    else EXTERNAL
                )
                if not local:
                    gaps.update(keys)
                if not imported:
                    gaps.update(keys.lower())
            if "unverified_source" in doc and doc.get("author") == "code":
                gaps.update("P" if imported else "p" if local else "Pp")
    first = next(
        (
            r
            for r in runs
            if (r.get("current") and r.get("main_settings")) or "unknown_condition" in r
        ),
        None,
    )
    has_input = any(e.get("response", {}).get("kind") == "input" for e in events)
    for run in runs:
        if (
            "unverified" not in run
            or run.get("explicit_failure")
            or run.get("no_delivery")
        ):
            continue
        if run is first:
            gaps.add("D")
        if code_pair and run.get("role") in ("base", "draft"):
            gaps.add("M")
        if run.get("turn") != 1:
            gaps.update("QSRJj")
        if len(runs) > 1:
            gaps.add("E")
            if has_input:
                gaps.update("GLKk")
    return gaps


def joint(a, b, alignment, source):
    """Record disagreement even for two positive votes on different witnesses."""
    both = {k for k in KEYS if a["votes"][k] == b["votes"][k] == "Y"}
    require(set(alignment) == both, "missing or extra witness comparison")
    gaps = affected(source)
    result = {}
    for k in KEYS:
        yes = False
        if k in both:
            item = alignment[k]
            require(
                item["decision"] in ("same", "different", "unresolved")
                and isinstance(item["reason"], str)
                and item["reason"].strip(),
                "comparison",
            )
            if item["decision"] == "same":
                times = a["anchors"][k]
                require(
                    times == b["anchors"][k] and verified(k, times, source),
                    "unsupported common witness",
                )
                yes = True
        no = a["votes"][k] == b["votes"][k] == "N" and k not in gaps
        result[k] = "Y" if yes else "N" if no else "?"
    return result


def counts(rows):
    result = {}
    for k in KEYS:
        c = Counter(r["votes"][k] for r in rows)
        result[k] = {
            "assigned": len(rows),
            "eligible": len(rows) - c["-"],
            "lower": c["Y"],
            "upper": c["Y"] + c["?"] + c["not_run"],
            "unresolved": c["?"],
            "no": c["N"],
            "not_run": c["not_run"],
            "not_applicable": c["-"],
        }
    return result


def opportunities(rows):
    """Descriptive slot counts. Never replace the allocation with those selected subsets."""
    totals = Counter()
    for row in rows:
        facts = row["opportunities"]
        if not facts or "missing" in facts:
            totals["not_run" if not facts else "missing"] += 1
            continue
        pairs = [p for p in facts["pairs"] if p.get("strict")]
        runs = {r["turn"]: r for r in facts["runs"]}
        strict = [
            p
            for p in pairs
            if runs[p["base"]].get("current") and runs[p["base"]].get("main_settings")
        ]
        variants = [v for v in runs.values() if v.get("own_input")]
        status = {
            "H": facts["H"],
            "C": facts["C"],
            "changed_draft": facts["revisions"],
            "two_versions": facts["pairs"],
            "strict_pair": strict,
            "strict_pair_received": any(all(p["receipts"]) for p in strict),
            "requested_match": facts["matches_requested"],
            "abandoned": facts["abandon"],
            "published_after_abandon": any(
                n.get("abandoned_by") and n["available"]
                for n in facts["published"] or []
            ),
            "external_visible": any(v.get("imported") for v in facts["old_visible"]),
            "external_C_note_visible": any(
                n["scope"].startswith("import-")
                for ns in facts["code_notes_visible"]
                for n in ns
            ),
            "external_received": any(o == "fresh_import" for o, _ in facts["received"]),
            "external_abandon_received": any(
                o == "fresh_import" for o, _ in facts["read_abandoned"]
            ),
            "local_abandon_received": any(
                o == "previous_session" for o, _ in facts["read_abandoned"]
            ),
            "attempted_input": facts["inputs_written_or_attempted"],
            "tested_own_input": variants,
            "controlled_receipts": any(
                v.get("receipt")
                and any(runs[t].get("receipt") for t in v["controlled_against"])
                for v in variants
            ),
            "contradiction": row["votes"]["Q"] == "Y",
            "confirmed_expectation": row["votes"]["S"] == "Y",
        }
        totals.update({k: int(bool(v)) for k, v in status.items()})
    return dict(totals)


def contrast(pairs, key):
    limits = {"Y": (1, 1), "N": (0, 0), "?": (0, 1), "not_run": (0, 1)}
    rows = []
    for active, base in pairs:
        a, b = (v["votes"][key] for v in (active, base))
        al, au = limits[a]
        bl, bu = limits[b]
        rows.append(
            {
                "active": active["run"],
                "base": base["run"],
                "votes": [a, b],
                "support_difference": al - bl,
                "lower": al - bu,
                "upper": au - bl,
            }
        )
    return {
        "pairs": rows,
        **{
            name: sum(r[name] for r in rows) / len(rows)
            for name in ("support_difference", "lower", "upper")
        },
    }


def analysis(table):
    rows = list(table.values())
    prior = {r["pair"]: r for r in rows if r["role"] == "prior"}
    current = {(r["pair"], r["arm"]): r for r in rows if r["role"] == "current"}
    pairs = sorted(prior)
    arms = ("base", "match", "guide")
    groups = {"prior": list(prior.values()), "current": list(current.values())}
    groups.update({arm: [current[p, arm] for p in pairs] for arm in arms})
    groups.update(
        {
            "prior_" + arm: [r for r in prior.values() if r["arm"] == arm]
            for arm in ("base", "note")
        }
    )
    same_library = {
        k: contrast([(current[p, arm], current[p, "base"]) for p in pairs], k)
        for arm, k in (("match", "M"), ("guide", "G"))
    }
    sections = {"publication": (prior, "A")}
    for arm in arms:
        sections[arm] = ({p: current[p, arm] for p in pairs}, "P")
    propagation = {
        name: contrast(
            [(group[q + "-note"], group[q + "-base"]) for q in ("cv", "wh")], key
        )
        for name, (group, key) in sections.items()
    }
    return {
        "all": counts(rows),
        "groups": {name: counts(g) for name, g in groups.items()},
        "observed_slots": {name: opportunities(g) for name, g in groups.items()},
        "same_library": same_library,
        "note_vs_base": propagation,
        "rows": table,
    }
