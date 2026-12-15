"""Offline reconstruction of both reviewer views for the four sealed C decisions."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

LIVE = Path(__file__).resolve().parent.parent / "p6_choice_live"
sys.path.insert(0, str(LIVE))
from choice_study import study
from qualify import options
from tools.p6_material_reuse import require


def blind(timeline, case):
    """Only public actions and arrived evidence. Hide assignment, versions and formal results."""
    events = []
    for e in timeline["events"]:
        event = {k: e[k] for k in ("id", "session", "turn", "success", "response")}
        if "approved_hypothesis" in e:
            event["approved_hypothesis"] = e["approved_hypothesis"]
        for result in e["arrived"] + e["other_results"]:
            if result.get("action") not in (
                "read_research",
                "observe",
                "test_patch",
                "ready",
                "revise",
                "finalize_hypothesis",
                "write_research",
            ):
                continue
            keep = {
                k: v
                for k, v in result.items()
                if k not in ("entry", "source_condition")
            }
            if "source_condition" in result:
                keep["source_role"] = result["source_condition"].get("role")
            if "decoded" in result and "external_text" in result["decoded"]:
                keep["decoded"] = {"bytes": result["decoded"]["bytes"], "see": e["id"]}
            event.setdefault("feedback", []).append(keep)
        events.append(event)
    return {
        "id": timeline["id"],
        "question": timeline["question"],
        "instance": case["instance"],
        "events": events,
    }


def clean(value):
    serialized = json.dumps(value, ensure_ascii=False)
    require(
        not any(
            k in serialized
            for k in (
                "/home/clawd",
                "/runs/slot-",
                "code_evidence_guidance",
                "early_code_abandon",
                "gpt-6.",
                "tool_schema",
                "user_prompt",
                "system_blocks",
                "option-0.json",
                "option-1.json",
            )
        ),
        "unmasked fields",
    )
    return value


def review(h, out):
    import evidence
    import formal_audit
    import preview

    end = h.read(h.EXEC / "batch-terminal.json")
    result = h.read(h.EXEC / "results.json")
    require(
        end["started"] == 4
        and end["stop_reason"] is None
        and not result["study_issues"]
        and not (h.EXEC / "active-slot.json").exists(),
        "not complete",
    )
    plan = h.read(h.ROOT / "run-plan.json")
    require(
        plan == h.plan() and h.read(h.PRIVATE / "review/map.json") == h.labels(),
        "plan drift",
    )
    audit = formal_audit.batch()
    require(
        all("attempts" in a and not a["unlinked_metrics"] for a in audit.values()),
        "incomplete",
    )
    h.save(out / "formal-audit.json", audit)
    counts = {}
    for row, disp in zip(plan["sequential_runs"], result["dispositions"], strict=True):
        ref = row["run_ref"]
        (label,) = [k for k, v in h.labels().items() if v == ref == disp["run_ref"]]
        campaign = Path(row["campaign_dir"])
        case = h.cases()[row["pair"]]
        paths = [Path(p) for p in disp["trace_refs"]]
        preview.inspect(row, actual=h.read(paths[0]))

        def checked(paths, guidance):
            for p in paths:
                t = h.read(p)
                options(t["request_kind"], t["user_prompt"], t["tool_schema"], guidance)
                yield t

        counts[label] = evidence.order(
            row,
            case,
            disp,
            label,
            out,
            checked(paths, row["guidance"]),
            h.read(campaign / "campaign_summary.json"),
            campaign / "public_research",
        )
        detail = out / "process" / label
        timeline = clean(h.read(detail / "timeline.json"))
        attempts = audit[ref]["attempts"]
        events = timeline["events"]
        offset = 0
        for attempt in attempts:
            span = events[offset : offset + attempt["calls"]]
            require(
                span
                and span[0]["turn"] == 0
                and sum(e["session"][0] == "C" for e in span) == attempt["c_calls"],
                "attempt coverage",
            )
            attempt["start"] = span[0]["id"]
            attempt["end"] = span[-1]["id"]
            offset += len(span)
        require(offset == len(events) == len(paths), "event count")
        h.save(
            detail / "formal.json",
            clean(
                [
                    {
                        k: v
                        for k, v in a.items()
                        if k
                        not in (
                            "candidate_workspace",
                            "screened_tree",
                            "verified_workspace_bytecode",
                            "stage",
                        )
                    }
                    for a in attempts
                ]
            ),
        )
        # The previous study's quality view omits many H actions and includes revision audits.
        # Keep its process evidence only. Build an action-by-action initial view here.
        (out / "quality" / (label + ".json")).unlink()
        h.save(
            out / "quality" / (label + ".json"),
            clean(evidence.mask(blind(timeline, case))),
        )
        for e in events:
            for item in e["arrived"]:
                name = item.get("decoded", {}).get("external_text")
                if name:
                    content = (detail / name).read_text(errors="replace")
                    (out / "quality" / f"{label}-{name}").write_text(clean(content))
    h.save(out / "counts.json", counts)


def main():
    os.umask(0o077)
    with study() as h, TemporaryDirectory(dir=h.PRIVATE) as t:
        tmp = Path(t) / "packets"
        review(h, tmp)
        dest = h.PRIVATE / "review/packets"
        if dest.exists():
            require(h.files(tmp) == h.files(dest), "packet drift")
        else:
            tmp.rename(dest)
        print("Verified four complete event streams and sealed reviewer views.")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit("run without options or arguments")
    main()
