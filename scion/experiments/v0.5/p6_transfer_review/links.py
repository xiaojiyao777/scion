"""Validate the public submissions and receipt chronology independently of the ballots."""

import json
from collections import Counter
from pathlib import Path

import yaml
from evidence import initial, projection, submitted
from packets import allocation
from pilot_plan import ROOT
from receipts import accepted, check_link
from tools.p6_loop_evidence import binary, measure, read, require, same, timeline, tree
from tools.p6_research_loop import _edits, _original_file, acted, compare


def origin_chain(log, t, ref, sources, index):
    """Separate producers from later scripts consuming the same output."""
    entry = t.index[ref]
    original = entry["origin_ref"]
    imported = entry["origin_scope"].startswith("import-")
    root = sources["import-000001"].parent if imported else log.public
    pending = [ref]
    if entry["kind"] == "output" and original.startswith("observation-"):
        producer = str(Path(original).parent / "public.json")
        records = [
            k
            for k, v in t.index.items()
            if v["kind"] == "observation"
            and v.get("origin_ref") == producer
            and v.get("origin_scope") == entry["origin_scope"]
            and ref in v["dependencies"]
        ]
        require(
            len(records) == 1 and original in read(root, producer)["output_refs"],
            "unconfirmed producer",
        )
        pending.extend(records)
    elif entry["kind"] == "output":
        require(original.startswith("development-tests/"), "unknown output")
    checked = {}
    while pending:
        current = pending.pop()
        if current in checked:
            continue
        e = t.index[current]
        if e["origin_scope"].startswith("retained-"):
            require(
                e["session"] == 0
                and e["source_condition"]["source_ref"] == e["origin_scope"]
                and e["source_condition"]["role"] == "current"
                and not e["dependencies"],
                "not an initial source",
            )
            checked[current] = "local_source"
        else:
            checked[current] = _original_file(log, t, current, sources, index)
        source = e["origin_ref"]
        scope = e["origin_scope"].split("/")[-1]
        if scope.startswith("retained-"):
            require(
                e["kind"] == "source" and source == e["source_path"], "source scope"
            )
            source = f"retained_sources/{scope}/projection/{source}"
        require(
            binary(root, source) == binary(log.public, current), "predecessor original"
        )
        pending.extend(e["dependencies"])
    return checked[ref]


def documents(log, row):
    sources = (
        {"import-000001": Path(row["previous_library"])} if row["imported"] else {}
    )
    entries = read(log.public, "continuity/index.json")["entries"]
    index = {"continuity/" + e["ref"]: e for e in entries}
    rows = []
    for (session, ref), n in log.delivered.items():
        t = log.at(n)
        require(t.session == session, "session")
        entry = t.index[ref]
        if ref.startswith("continuity/"):
            origin = origin_chain(log, t, ref, sources, index)
        elif ref.startswith("handoff-"):
            require(
                binary(log.public, ref) == binary(log.public, entry["origin_ref"]),
                "handoff",
            )
            origin = "handoff"
        else:
            continue
        rows.append(
            {
                "turn": n,
                "session": session,
                "ref": ref,
                "kind": entry["kind"],
                "scope": origin,
                "original": entry["origin_ref"],
                "bytes": entry["bytes"],
            }
        )
    return rows


def activity(log, t):
    nxt = log.after(t)
    fb = nxt.public_delta[0]
    if not fb["ok"]:
        return {"turn": t.number, "reason": fb.get("reason_code"), "starts": {}}, None
    folder = log.public / Path(fb["ref"]).parent
    require(folder.parent == log.public, "execution path")
    request = read(folder, "public_request.json")
    public = read(folder, "public.json")
    record = read(folder, "record.json")
    require(
        same(t.response, request) and same(fb, dict(public, action="observe", ok=True)),
        "dispatch",
    )
    require(
        all(
            same(record[k], public[k])
            for k in ("mode", "reason_code", "data", "execution", "capture")
        ),
        "status",
    )
    u = record["usage"]
    started = {k: v for k, v in u.items() if k != "total_wall_seconds" and v["started"]}
    usage = {
        "started_subjects": int("subject" in started),
        "started_checkers": int("checker" in started),
        "started_analyses": int("analysis" in started),
    }
    require(sum(usage.values()) == len(started), "starts")
    for k, v in {
        **usage,
        "cpu_seconds": sum(x["cpu_seconds"] for x in started.values()),
        "wall_seconds": u["total_wall_seconds"],
    }.items():
        require(same(public["usage"][k], v), "meter")
    return {
        "turn": t.number,
        "session": t.session,
        "reason": record["reason_code"],
        "starts": usage,
        "folder": folder.name,
        "mode": record["mode"],
        "receipt_of_result": nxt.number,
    }, folder


def binding(log, row):
    before = initial(row, log.root)
    result = read(log.root, "campaign_summary.json")
    last = log.at(len(log.turns))
    if last.response["action"] == "conclude_research":
        acted(log, last)
        return {"conclusion": last.number, "publication_verified": True}, {}
    paths = sorted((log.root / "metrics").glob("*.json"))
    metrics = [
        read(log.root, p.relative_to(log.root))
        for p in paths
        if not p.name.startswith("v8_failure_")
    ]
    binding = submitted(log, row["problem"], before, metrics)
    binding["revision"] = last.state["draft_revision"]
    binding["paths"] = sorted(_edits(last, last.state["latest_draft_patch"]))
    require(
        result["steps"][-1]["protocol_result"]["stage"] == "screening", "destination"
    )
    directory = Path(metrics[0]["solver_workdirs"]["candidate"])
    retained = [
        f.parent
        for f in (log.public / "retained_sources").glob("*/source.json")
        if read(f.parent, f.name)["original_path"] == str(directory)
    ]
    require(len(retained) == 1, "accepted source")
    return binding, tree(retained[0], "projection")


def compare_pair(base, draft):
    try:
        compare([base, draft], [base.condition])
        return True
    except ValueError:
        return False


def projected_edit(actual, expected, problem):
    if actual == expected:
        return False
    changed = {
        path
        for path in actual.keys() | expected.keys()
        if actual.get(path) != expected.get(path)
    }
    require(
        problem == "warehouse" and changed == {"registry.yaml"},
        "different executed files",
    )
    registry = yaml.safe_load(expected["registry.yaml"])
    for entry in registry["operators"]:
        entry.setdefault("category", "")
    require(same(yaml.safe_load(actual["registry.yaml"]), registry), "registry values")
    return True


def trace(row, d):
    log = timeline(row["campaign_dir"])
    config, files = projection(ROOT, row)
    dest, final = binding(log, row)
    docs = documents(log, row)
    sources = sorted((Path(row["initial_tree_ref"]) / "data/research").glob("*.json"))
    orders = [read(p.parent, p.name) for p in sources]
    settings = (
        {"time_limit_sec": 0.25}
        if row["problem"] == "cvrp"
        else {"time_limit_sec": 2, "max_iterations": 150}
    )
    observations = []
    handoffs = []
    measurements = {}
    count = Counter()
    failures = []
    acted_turns = []
    for n, t in log.turns.items():
        raw = t.response
        action = raw["action"]
        for fb in t.public_delta + t.state_delta:
            if (
                fb.get("ok") is False
                and fb.get("result_available_in") != "public_observation"
            ):
                failures.append(
                    [
                        n - 1,
                        fb["action"],
                        fb.get("reason_code") or fb.get("reason") or fb.get("error"),
                    ]
                )
        if action in ("abandon", "conclude_research") or accepted(log, t):
            acted(log, t)
            acted_turns.append([n, action])
        if accepted(log, t):
            recipient = log.at(n + 1)
            selected = raw.get("handoff_refs", [])
            require(
                [
                    v["origin_ref"]
                    for k, v in recipient.index.items()
                    if k.startswith("handoff-")
                ]
                == selected,
                "selection",
            )
            handoffs.append(
                {
                    "H": n,
                    "C": n + 1,
                    "received": {
                        ref: log.receipt(recipient, check_link(log, t, recipient, ref))
                        for ref in selected
                    },
                }
            )
        if action != "observe":
            continue
        item, folder = activity(log, t)
        count.update(item["starts"])
        observations.append(item)
        if raw["mode"] != "subject_run":
            continue
        instance = read(log.public, raw["input_ref"])
        pos = [i for i, x in enumerate(orders, 1) if same(x, instance)]
        item.update(
            positions=pos,
            role=raw["source_role"],
            settings=raw["public_args"],
            seed=raw["seed"],
            main=bool(
                pos
                and raw["public_args"] == settings
                and type(raw["seed"]) is int
                and raw["seed"] == 29
            ),
            read_checker=raw.get("read_checker", False),
            limits=raw["limits"],
        )
        if not folder:
            continue
        require(
            tree(folder, "runner") == files["runner"]
            and tree(folder, "checker") == files["checker"],
            "binaries",
        )
        expected = files["subject"].copy()
        if raw["source_role"] == "draft":
            for path, value in _edits(t, t.state["latest_draft_patch"]).items():
                if value is None:
                    del expected[path]
                else:
                    expected[path] = value
            item.update(
                draft=t.state["draft_revision"],
                same_as_submitted=tree(folder, "subject") == final,
            )
        item["registry_reserialized"] = projected_edit(
            tree(folder, "subject"), expected, row["problem"]
        )
        require(same(read(folder, "input/instance.json"), instance), "inputs")
        if item["reason"] != "COMPLETED":
            continue
        m = measure(log, n)
        require(same(config, m.condition["source_config"]), "source config")
        measurements[n] = m
        item.update(receipt=m.receipt, objective=m.objective)
    require(
        all(
            d["costs"][k] == count[k]
            for k in ("started_checkers", "started_subjects", "started_analyses")
        ),
        "usage",
    )
    require(
        len(list(log.public.glob("observation-*/record.json")))
        == sum("folder" in a for a in observations),
        "observations",
    )
    pairs = []
    for n, m in measurements.items():
        if m.role == "draft":
            for b, before in measurements.items():
                if before.role == "base" and before.turn.session == m.turn.session:
                    pairs.append(
                        {
                            "base": b,
                            "draft": n,
                            "matched": compare_pair(before, m),
                            "both_received": bool(m.receipt and before.receipt),
                        }
                    )
    return {
        "binding": dest,
        "previous_and_handoff": docs,
        "observations": observations,
        "events": acted_turns,
        "handoffs": handoffs,
        "tool_failures": failures,
        "pairs": pairs,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {k: trace(r, d) for k, (r, d) in allocation().items()},
            indent=2,
            ensure_ascii=False,
        )
    )
