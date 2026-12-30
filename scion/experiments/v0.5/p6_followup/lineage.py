"""Read-only H input, handoff and C replay evidence for the four assigned orders."""

from importlib import import_module

from p6_scope_review.packets import collect, identify, orders
from scion.observation.input_comparison import changes
from tools.p6_cross_role import _handoff
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import binary, measure, read, require, same


def _describe(value, main, assigned):
    # Preserve raw differences even where the problem accepts equivalent encodings.
    return {
        "condition": identify(value, main, assigned),
        "from_main": list(changes(main, value)),
        "from_assigned": list(changes(assigned, value)),
    }


def _write(log, turn, main, assigned):
    nxt = log.after(turn)
    (receipt,) = nxt.public_delta
    ref = receipt["ref"]
    data = binary(log.public, ref)
    saved = read(log.public, f"session-{turn.session:06d}-index.json")
    require(
        nxt.index.keys() - turn.index.keys() == {ref}
        and same([x for x in saved["entries"] if x["ref"] == ref], [nxt.index[ref]])
        and "origin_ref" not in nxt.index[ref]
        and "origin_scope" not in nxt.index[ref]
        and nxt.index[ref]["phase"] == "hypothesis"
        and nxt.index[ref]["kind"] == "input"
        and same(receipt, dict(nxt.index[ref], action="write_research", ok=True))
        and data == turn.response["content"].encode()
        and same(receipt["bytes"], len(data)),
        "unconfirmed input write",
    )
    return {
        "turn": turn.number,
        "input_ref": ref,
        **_describe(read(log.public, ref), main, assigned),
    }


def _run(log, turn, main, assigned, cases):
    m = measure(log, turn.number)
    observed = m.checker_ref.split("/")[0] + "/public.json"
    fresh = log.after(turn).index.keys() - turn.index.keys()
    require(
        {observed, m.checker_ref} <= fresh
        and same(m.condition["seed"], cases.SEED)
        and same(m.condition["public_args"], cases.ARGS)
        and (
            m.receipt is None
            or (m.receipt > turn.number and log.at(m.receipt).session == turn.session)
        ),
        "reused observation, changed condition or invalid delivery",
    )
    return {
        "turn": turn.number,
        "observation": observed,
        "input_ref": m.request["input_ref"],
        "checker_ref": m.checker_ref,
        "received": m.receipt,
        **_describe(m.condition["instance"], main, assigned),
    }


def _bind_writes(writes, runs):
    """Only a new physical measurement of the exact written input counts."""
    by_ref = {w["input_ref"]: dict(w, measured_at=[]) for w in writes}
    require(len(by_ref) == len(writes), "reused input address")
    for run in runs:
        ref = run["input_ref"]
        if ref == "materials/000001.input":
            require(run["condition"] == "主单", "wrong main order")
            continue
        require(ref in by_ref, "no such written order")
        w = by_ref[ref]
        require(
            w["turn"] < run["turn"]
            and w["condition"] == run["condition"]
            and same(w["from_assigned"], run["from_assigned"]),
            "wrong write or measurement order",
        )
        w["measured_at"].append(run["turn"])
    return list(by_ref.values())


def _slot(log, row, packet, disposition):
    main, assigned = orders(row)
    cases = import_module(f"p6_scope_live.{row['problem']}.cases")
    require(
        assigned is not None
        and packet["H"]["status"] == "recorded"
        and all(t.ok and t.question == row["question"] for t in log.turns.values()),
        "incomplete assigned session",
    )
    writes, baseline, code = [], [], []
    for t in log.turns.values():
        r = t.response
        if t.phase == "code":
            code.append(t)
        elif r["action"] == "write_research" and r["kind"] == "input":
            writes.append(_write(log, t, main, assigned))
        elif r["action"] == "observe" and r["mode"] == "subject_run":
            baseline.append(_run(log, t, main, assigned, cases))
    report = {
        "writes": _bind_writes(writes, baseline),
        "baseline": baseline,
        "selected": [],
        "replays": [],
        "concluded_at": None,
    }
    if not code:
        last = log.at(len(log.turns))
        require(
            disposition == "research_concluded"
            and packet["C"]["status"] == "absent"
            and last.response["action"] == "conclude_research"
            and read(log.root, "campaign_summary.json")["run_result"][
                "last_execution_outcome"
            ]["outcome"]
            == disposition,
            "unconfirmed H conclusion",
        )
        report["concluded_at"] = last.number
        return report

    c = packet["C"]
    require(
        c["status"] == "recorded"
        and disposition == "evaluated"
        and {t.session for t in code} == {2},
        "unconfirmed C session",
    )
    h, copies = _handoff(log, code[0])
    lookup = {b["observation"]: b for b in baseline}
    require(len(lookup) == len(baseline), "reused H observation")
    selected = {}
    for ref in h.response["handoff_observations"]:
        require(ref in lookup, "unmeasured selection")
        b = lookup[ref]
        source = b["input_ref"]
        copy = source if source == "materials/000001.input" else copies[source]
        selected[copies[ref]] = {
            "at": h.number,
            "h_turn": b["turn"],
            "match_ref": copies[ref],
            "input_ref": copy,
            **_describe(read(log.public, copy), main, assigned),
        }
    report["selected"] = list(selected.values())
    events = {e["n"]: e for e in c["events"]}
    for t in code:
        match = t.response.get("match_ref")
        if match is None:
            continue
        require(match in t.index, "missing observation address")
        if match not in t.handoff:
            require(t.index[match]["phase"] == "code", "missing H handoff")
            continue  # Intra-C measurements are separate from cross-role replay.
        require(match in selected, "not a selected H observation")
        parent = selected[match]
        run = _run(log, t, main, assigned, cases)
        require(
            run["input_ref"] == parent["input_ref"]
            and same(run["from_assigned"], parent["from_assigned"])
            and t.response["source_role"] == "draft",
            "wrong copied input or role",
        )
        received = run["received"]
        report["replays"].append(
            dict(
                run,
                match_ref=match,
                h_turn=parent["h_turn"],
                draft_revision=t.state["draft_revision"],
                in_window=t.number in c["window"] and received in c["window"],
                repair_room=events[received]["repair_room"] if received else None,
            )
        )
    return report


def audit(root):
    """Use the original review window without reading or changing any votes."""
    require(
        read(root, "operator/execution/batch-terminal.json")["status"] == "complete",
        "expected the completed six-slot batch",
    )
    _, after, index = collect(root)
    rows = read(root, "run-plan.json")["sequential_runs"]
    labels = {v["run_ref"]: k for k, v in index.items()}
    result = {}
    for row in rows:
        if row["assignment"] == "O":
            continue
        ref = row["run_ref"]
        label = labels[ref]
        result[ref] = _slot(
            timeline(root / "runs" / ref),
            row,
            after[label],
            index[label]["disposition"],
        )
    return result
