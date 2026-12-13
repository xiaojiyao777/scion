"""Create separate, masked quality and process packets for one completed P6 study."""

import argparse
import itertools
import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from live import (
    EXEC,
    HERE,
    ORIGINS,
    PRIOR,
    PRIVATE,
    REFERENCE,
    ROOT,
    STUDY,
    cases,
    files,
    labels,
    original,
    plan,
    read,
    save,
)
from tools.p6_material_reuse import require

sys.path.append(str(HERE.parent))
from p6_pursuit import packet as renderer

REVIEW = PRIVATE / "review"


def published_notes(timeline):
    """Link the decision to current authored notes without exposing the input addresses."""
    if timeline["ended"] != "research_concluded":
        return []
    events = timeline["events"]
    final = events[-1]
    response = final["response"]
    require(final["success"] and response["action"] == "conclude_research", "ending")
    refs = set(response.get("note_refs") or [])
    selected = []
    for event, later in itertools.pairwise(events):
        action = event.get("response") or {}
        if (
            event["session"] == later["session"] == final["session"]
            and event["success"]
            and action.get("action") == "write_research"
            and action["kind"] == "note"
            and any(
                x["action"] == "write_research" and x["ok"] and x["ref"] in refs
                for x in later["arrived"]
            )
        ):
            selected.append(event["id"])
    return selected


def mask(stage, label, text):
    """Uniform prompts across assigned arms. Preserve the authors' natural language."""
    timeline = stage / "process" / label / "timeline.json"
    summary = stage / "quality" / f"{label}.json"
    t = read(timeline)
    q = read(summary)
    require(q["question"] == t["question"], "different questions")
    q["question"] = t["question"] = text
    q["conclusion_notes"] = published_notes(t)
    del q["standard"]
    for path, data in ((timeline, t), (summary, q)):
        # Replace the renderer's scratch copy before copying anything to the review bundle.
        path.unlink()
        save(path, data)
    for phase in ("quality", "process"):
        for p in (stage / phase).rglob("*"):
            if p.is_file():
                raw = p.read_bytes()
                require(
                    not any(x in raw for x in (bytes(ROOT), bytes(PRIOR), b"/runs/slot-")),
                    "unmasked allocation",
                )


def export(dest, label, row, disp, case, parent=None):
    """Use the prior study's trace decoder against the actual assigned question."""
    with TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        (stage / "quality").mkdir()
        # The shared renderer uses 'group' to select the grouped H index decoder.
        report = renderer.export(
            stage,
            label,
            dict(row, role="group"),
            disp,
            dict(case, question=row["question"], reference=None),
            parent,
        )
        mask(stage, label, case["question"].removesuffix("\n" + REFERENCE))
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                target = dest / path.relative_to(stage)
                require(not target.exists(), "duplicate evidence")
                target.parent.mkdir(parents=True, exist_ok=True)
                path.rename(target)
    return report


def predecessor(dest, label, key):
    prior = ORIGINS[key]
    rows = read(PRIOR / "run-plan.json")["sequential_runs"]
    previous = read(PRIOR / "operator/execution/results.json")["dispositions"]
    (old,) = [r for r in rows if r["run_ref"] == prior]
    (disp,) = [d for d in previous if d["run_ref"] == prior]
    case = read(PRIOR / "private" / f"{key}-case.json")
    require(
        old["pair"] == key
        and not old["imported"]
        and disp["terminal_reason"] == "research_concluded",
        "unexpected prior",
    )
    if STUDY == "a":
        case["instance"] = case["prior"]
    return renderer.export(dest, label, dict(old, role="prior"), disp, case)


def build(dest):
    require(__debug__ and (EXEC / "batch-terminal.json").is_file(), "need a terminal study")
    assignment = read(ROOT / "run-plan.json")
    require(assignment == plan(), "study changed")
    rows = assignment["sequential_runs"]
    mapping = read(REVIEW / "map.json")
    require(
        mapping == labels(rows) and all(re.fullmatch(r"\d{3}", v) for v in mapping),
        "unexpected blind IDs",
    )
    blind = {name: key for key, name in mapping.items()}
    require(len(rows) == len(blind) == (8 if STUDY == "a" else 4), "missing allocation")
    dispositions = read(EXEC / "results.json")["dispositions"]
    assignments = zip(rows, dispositions, strict=True)
    definitions = cases()
    for phase in ("quality", "process"):
        rules = (PRIVATE / "design" / (phase + ".md")).read_bytes()
        require(rules == (HERE / (phase + ".md")).read_bytes(), "different review rules")
        (dest / phase).mkdir()
        renderer.put(dest / phase, "RULES.md", rules)

    report = {}
    for row, disp in sorted(assignments, key=lambda item: blind[item[0]["run_ref"]]):
        require(row["run_ref"] == disp["run_ref"], "unexpected ordering")
        label, pair = blind[row["run_ref"]], row["pair"]
        case = read(PRIVATE / f"{pair}-case.json")
        require(case == definitions[pair], "different case")
        parent = None
        if row["imported"]:
            parent = "prior-" + case["key"]
            require(
                files(Path(row["previous_library"])) == files(original(pair)), "changed library"
            )
            if parent not in report:
                report[parent] = predecessor(dest, parent, case["key"])
        report[label] = export(dest, label, row, disp, case, parent)
    save(dest / "reconciliation.json", report)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(os.environ.get("FOCUS_STUDY") == STUDY, "set FOCUS_STUDY")
    args.output.mkdir()
    build(args.output)
