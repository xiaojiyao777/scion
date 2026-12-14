"""Read the four terminal P6 handoff slots, without dispatching or executing proposals."""

import json
import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "p6_handoff"))

import evidence
import formal_audit
import handoff_plan as h
from measurements import primary_settings
from tools.p6_material_reuse import require

OUT = h.ROOT.parent / "v05-p6-code-choice-offline-20261214/retrospective.json"
PACKETS = evidence.REVIEW / "packets"


def coverage(events, session, ref, decision, revision=None):
    """Input is the verified per-request delta from evidence.process, never unvalidated excerpts."""
    spans = []
    size = None
    (stop,) = [i for i, e in enumerate(events) if e["id"] == decision]
    require(
        events[stop]["session"] == session and events[stop]["success"], "decision not confirmed"
    )
    for event in events[: stop + 1]:
        if event["session"] != session or not event["success"]:
            continue
        if revision is not None and event.get("revision") != revision:
            continue
        for read in event["arrived"]:
            if read["action"] != "read_research" or not read["ok"] or read["ref"] != ref:
                continue
            if size is None:
                size = read["total_bytes"]
            start, end = read["offset"], read["next_offset"]
            require(size == read["total_bytes"] and 0 <= start <= end <= size, "read span")
            spans.append((start, end))
        cursor = 0
        for start, end in sorted(spans):
            if start > cursor:
                break
            cursor = max(end, cursor)
        if size and cursor == size:
            return {"status": "full", "at": event["id"]}
    return {"status": "partial" if any(a < b for a, b in spans) else "unread"}


def originals(handed, obs_id):
    return all(
        handed.get(obs_id + "/" + name, {}).get("status") == "full"
        for name in ("public_request.json", "public.json", "checker.result")
    )


def matched(obs, case, actual, submitted, revision):
    """The handoff reader already checked the full solver, changed sources and checker."""
    if not (
        obs["execution"] == "completed"
        and obs["capture"] == "complete"
        and obs["data"] == "valid"
        and obs["independent_check"]
        and obs["same_config"]
        and obs["current"]
        and primary_settings(obs, case)
        and primary_settings(actual, case)
        and json.dumps(actual["instance"], sort_keys=True)
        == json.dumps(case["instance"], sort_keys=True)
    ):
        return False
    cond = obs["condition"]
    if cond["role"] == "current":
        return cond["source_ref"] == "session-000001/current" and not obs["changed"]
    return (
        cond["role"] == "draft"
        and cond["source_ref"] == "session-000002/draft"
        and bool(obs["changed"])
        and type(revision) is int
        and revision > 0
        and type(cond.get("draft_revision")) is int
        and cond["draft_revision"] == revision
        and any(
            d["observation"] == obs["id"]
            and type(d["revision"]) is int
            and d["revision"] == revision
            and d["exported_revision"]
            and d["matches_screened_projection"]
            for d in submitted
        )
    )


def contrast(baselines, draft):
    """Observed differences only, including every repeated current execution in run order."""
    if not draft or not baselines:
        return []
    return [{key: base[key] - value for key, value in draft.items()} for base in baselines]


def scope(campaign, attempt):
    """Only an upper bound on applicability, never evidence of actual activation."""
    source = campaign / attempt["screened_tree"] / "policies/baseline_modules/scheduler.py"
    require("0 < self.max_routes <= instance.customer_count <= 20" in source.read_text(), "guard")
    panel = h.read(campaign / attempt["stage"]["metrics"])["case_ids"]
    counts = []
    for file in panel:
        path = formal_audit.bounded_path(file, (h.ROOT / "inputs/cvrp/formal-data",))
        dim = re.search(r"(?m)^DIMENSION\s*:\s*(\d+)", path.read_text())
        require(dim is not None, "missing dimension")
        counts.append(int(dim[1]) - 1)
    return {"customers": counts, "within_20": sum(0 < n <= 20 for n in counts)}


def slot(row, attempt):
    ref = row["run_ref"]
    (label,) = [label for label, slot in h.labels().items() if slot == ref]
    campaign = Path(row["campaign_dir"])
    case = h.read(h.PRIVATE / f"{row['pair']}-case.json")
    timeline = h.read(PACKETS / "process" / label / "timeline.json")
    events = timeline["events"]
    (first,) = [a for a in events if "approved_hypothesis" in a]
    (choice,) = [d for d in attempt["c_decisions"] if d["export"]]
    end, rev = choice["call"], choice["revision"]
    require(
        first["session"] == "C2"
        and events[-1]["id"] == end
        and events[-1]["success"]
        and events[-1]["revision"] == rev == attempt["exported_revision"],
        "unexpected attempt or delivery",
    )
    handed = {
        item["origin_ref"]: {
            "copy": item["ref"],
            "kind": item["kind"],
            **coverage(events, "C2", item["ref"], end),
        }
        for item in first["handoff"]
    }
    report = {
        "label": label,
        "h_export": attempt["h_export_call"],
        "c_first": first["id"],
        "h_expected_effect": first["approved_hypothesis"]["expected_effect"],
        "selected": handed,
        "decision": choice,
        "same_c_pairs": timeline["matching_pairs"],
        "subject_runs": [],
    }
    baselines, drafts = [], []
    for obs in timeline["observations"]:
        if obs["mode"] != "subject_run":
            continue
        condition = obs["condition"]
        role = condition["role"]
        folder = campaign / "public_research" / obs["id"]
        (feedback,) = obs["observed_at"]
        request = events[int(feedback[1:]) - 2]
        require(
            request["response"] == h.read(folder / "public_request.json")
            and request["success"]
            and request["session"] == ("H1" if role == "current" else "C2")
            and (role != "draft" or request["revision"] == condition["draft_revision"]),
            "request or revision mismatch",
        )
        actual = h.read(folder / "input/request.json")
        match = matched(obs, case, actual, attempt["drafts"], rev)
        info = obs["resources"]["subject"]
        data = {
            "id": obs["id"],
            "requested": request["id"],
            "status_at": feedback,
            "source": condition,
            "seed": obs["seed"],
            "args": obs["public_args"],
            "outcome": obs["reason"],
            "outer_wall_limit": info["limits"]["wall_seconds"],
            "subject_wall": info["wall_seconds"],
            "matches_main_conditions_and_version": match,
            "checked_objective": obs.get("objective"),
        }
        if match:
            checker = obs["id"] + "/checker.result"
            if role == "current":
                baselines.append(obs["objective"])
                data["h_checker_read"] = coverage(events, "H1", checker, attempt["h_export_call"])
                data["c_received_h_originals"] = originals(handed, obs["id"])
                # In two historical reads the H saw its checker via its own stdout.
                via = {
                    ("657", "observation-000001"): "observation-000002",
                    ("710", "observation-000002"): "observation-000003",
                }.get((label, obs["id"]))
                if via:
                    (analysis,) = [a for a in timeline["observations"] if a["id"] == via]
                    output = via + "/analysis.stdout"
                    summary = (folder.parent / output).read_text().split(checker, 1)[1]
                    objective = obs["objective"]
                    require(
                        checker in analysis["inputs"]
                        and analysis["execution"] == "completed"
                        and (json.dumps(objective) in summary or str(objective) in summary),
                        "missing analysis summary",
                    )
                    data["h_analysis_read"] = {
                        "ref": output,
                        **coverage(events, "H1", output, attempt["h_export_call"]),
                    }
            else:
                drafts.append(obs["objective"])
                data["c_checker_read"] = coverage(events, "C2", checker, end, rev)
        report["subject_runs"].append(data)
    require(len(drafts) <= 1, "unexpected multiple executed drafts")
    report["descriptive_h_minus_c"] = contrast(baselines, drafts[0] if drafts else None)
    if ref == "slot-04":
        report["screening_size_guard"] = scope(campaign, attempt)
    return report


def report():
    # Recheck all requests, byte ranges, material origins, execution and submission records.
    formal = formal_audit.batch()
    require(formal == h.read(h.PRIVATE / "formal-audit.json"), "formal drift")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        evidence.render(root)
        require(h.files(root) == h.files(PACKETS), "packet drift")
    counts = h.read(PACKETS / "counts.json")
    require(sum(x["calls"] for x in counts.values()) == 219, "wrong cohort")
    return {
        row["run_ref"]: slot(row, formal[row["run_ref"]]["attempts"][0])
        for row in h.read(h.ROOT / "run-plan.json")["sequential_runs"]
    }


if __name__ == "__main__":
    os.umask(0o077)
    require(sys.argv[1:] == ["check"], "use check for the terminal handoff study")
    result = report()
    if OUT.exists():
        require(h.read(OUT) == result, "retrospective changed")
    else:
        h.save(OUT, result)
    print(OUT)
