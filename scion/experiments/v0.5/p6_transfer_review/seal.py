"""Freeze both independent assessments before disclosing the next view."""

import json
import sys
from collections import Counter
from datetime import datetime, timezone

from packets import REVIEW
from pilot_plan import save
from tools.p6_loop_evidence import binary, read, require

KEYS = "DVXREITJitj"
SIDES = ("east", "west")
RECORDS = REVIEW / "records"


def verify(side, final):
    folder = REVIEW / side
    name = "final.json" if final else "first.json"
    answers = read(folder, name)
    require(sorted(answers) == [f"{i:03}" for i in range(1, 13)], "slot inventory")
    gaps = []
    counts = Counter()
    for k, item in answers.items():
        views = ["initial", "source"] if final else ["initial"]
        copies = []
        for view in views:
            relative = view + "/" + k + ".json"
            require(
                binary(folder, relative) == binary(REVIEW, relative), "different packet"
            )
            copies.append(read(folder, relative)["events"])
        require(
            set(item["votes"]) == set(KEYS)
            and set(item["votes"].values()) <= set("YN?-"),
            "votes",
        )
        for col, value in item["votes"].items():
            if value == "Y":
                require(item["anchors"].get(col), "missing anchor")
        for n, quote in item["quotes"]:
            counts["quotes"] += 1
            if not any(
                quote in json.dumps(events[n - 1], ensure_ascii=False)
                or quote in str(events[n - 1])
                for events in copies
            ):
                gaps.append([k, n, quote])
    return {"quotes": counts["quotes"], "not_literal": gaps}


def close(final):
    name = "final" if final else "initial"
    filename = "final.json" if final else "first.json"
    checks = {s: verify(s, final) for s in SIDES}
    for s in SIDES:
        file = RECORDS / name / (s + ".json")
        save(file, binary(REVIEW / s, filename))
        file.chmod(0o400)
    save(
        RECORDS / (name + "-closed.json"),
        {"utc": datetime.now(timezone.utc).isoformat(), "checks": checks},
    )
    print({s: (c["quotes"], len(c["not_literal"])) for s, c in checks.items()})


if __name__ == "__main__":
    require(sys.argv[1:] in (["initial"], ["final"]), "stage")
    close(sys.argv[1] == "final")
