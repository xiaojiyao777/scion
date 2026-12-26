"""D5. Recheck the frozen 347 requests without executing any research material."""

import base64
import json
from pathlib import Path

from scion.observation.materials import ResearchMaterials
from scion.proposal.bounded_research import bounded_json
from tools.p6_loop_evidence import binary, measure, read, require, timeline

ROOT = Path("/home/clawd/research/scion-experiments/v05-p6-choice-sol62-20261214")


def replay(row, status, prior):
    log = timeline(row["campaign_dir"])
    require(
        status["run_ref"] == row["run_ref"] and len(log.turns) == len(status["trace_refs"]),
        "allocation drift",
    )
    budget = read(log.public, "configuration.json")["budget"]
    store = ResearchMaterials(
        log.public,
        **{
            k: budget[k]
            for k in (
                "max_storage_bytes",
                "max_read_bytes",
                "max_search_matches",
                "max_search_scan_bytes",
            )
        },
    )
    planned = {(int(p["request"][1:]), p["ref"]): p for p in prior["simulated_pages"]}
    sizes, checks = {"read_script": [], "read_checker": []}, []
    for n, turn in log.turns.items():
        raw = turn.response
        if not turn.ok:
            continue
        if raw.get("action") == "write_research" and raw["kind"] == "script":
            via, kind = "read_script", "script"
        elif raw.get("action") == "observe" and raw["mode"] == "subject_run" and turn.phase == "code":
            via, kind = "read_checker", "output"
        else:
            continue
        nxt = log.turns.get(n + 1)
        if not nxt or nxt.session != turn.session:
            continue
        (result,) = nxt.public_delta
        require(result["ok"] and result["action"] == raw["action"], "missing primary action")
        if kind == "script":
            ref = result["ref"]
            body = raw["content"].encode()
        else:
            condition = result["source_condition"]
            role = raw["source_role"]
            require(
                role in ("base", "draft")
                and condition["role"] == role
                and condition["source_ref"] == f"session-{turn.session:06d}/{role}"
                and result["data"] == "valid"
                and result["execution"] == "completed"
                and result["capture"] == "complete"
                and read(log.public, result["request_ref"]) == raw,
                "measurement drift",
            )
            if role == "draft":
                require(
                    turn.state["draft_revision"]
                    == condition["draft_revision"]
                    == nxt.state["draft_revision"]
                    > 0,
                    "revision drift",
                )
            ref = result["ref"].removesuffix("public.json") + "checker.result"
            require(ref in result["output_refs"], "checker outside selection")
            body = binary(log.public, ref)
            checker = json.loads(body)
            require(checker["feasibility"] == checker["consistency"] == "pass", "checker failure")
            if nxt.ok:
                require(
                    measure(log, n).objective == checker["recomputed_objective"], "objective mismatch"
                )
            checks.append(
                {
                    "turn": n,
                    "session": turn.session,
                    "role": role,
                    "next_success": nxt.ok,
                    "actual_delivery": log.delivered.get((turn.session, ref)),
                    "distance": checker["recomputed_objective"]["total_distance"],
                }
            )
        entry = nxt.index[ref]
        require(
            entry["kind"] == kind
            and entry["phase"] == turn.phase
            and "origin_scope" not in entry
            and entry["source_condition"] == result["source_condition"]
            and entry.get("availability", "available") == "available",
            "incorrect scope",
        )
        page = store.read(
            ref, visible=tuple(nxt.index), offset=0, length=min(store.max_read_bytes, 4096)
        )
        old = planned.pop((n + 1, ref))
        require(
            old["complete"] == page["complete"] is True
            and old["successful_turn"] == nxt.ok
            and old["bytes"] == len(body) == entry["bytes"]
            and base64.b64decode(page["data"], validate=True) == body,
            "page mismatch",
        )
        simulated = dict(page, action="read_research", ok=True, via=via)
        if kind == "output":
            simulated["text"] = body.decode("utf-8")
        sizes[via].append(len(bounded_json(simulated)))
    require(not planned, "missing page")
    if row["run_ref"] == "slot-01":
        a, b = (log.at(i) for i in (135, 137))
        require(
            a.session == b.session == log.at(139).session
            and log.at(139).response["action"] == "ready"
            and b.state["latest_draft_patch"] == log.at(139).state["latest_draft_patch"]
            and all(a.response[k] == b.response[k] for k in ("input_ref", "seed", "public_args"))
            and a.response["limits"] != b.response["limits"],
            "191 comparison",
        )
    if row["run_ref"] == "slot-02":
        require(
            log.at(113).session != log.at(144).session
            and log.at(144).response["action"] == "ready"
            and not any(item["session"] == log.at(144).session for item in checks),
            "814 wrong version",
        )
    return {
        "traces": len(log.turns),
        "checks": checks,
        "pages": {k: len(v) for k, v in sizes.items()},
        "encoded_bytes": {k: sum(v) for k, v in sizes.items()},
    }


def main():
    plan = read(ROOT, "run-plan.json")["sequential_runs"]
    results = read(ROOT, "operator/execution/results.json")["dispositions"]
    prior = read(ROOT, "private/review/readback.json")["by_slot"]
    report = {
        row["run_ref"]: replay(row, result, prior[row["run_ref"]])
        for row, result in zip(plan, results, strict=True)
    }
    require(
        len(report) == 4 and sum(row["traces"] for row in report.values()) == 347, "incomplete study"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
