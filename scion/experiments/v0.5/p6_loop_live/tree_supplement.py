"""Project only public version linkage. Release with the second packet after both initial reports."""

import json

from loop_study import ROOT
from tools.p6_loop_evidence import read, require

RECORDS = ROOT.parent / "v05-p6-loop-review-20261226/records"


def project():
    labels = read(ROOT, "private/review/map.json")
    require((RECORDS / "initial/sealed-utc").is_file(), "missing first phase")
    for reviewer in ("north", "south"):
        require(
            set(read(RECORDS, f"initial/{reviewer}-verdict.json")) == set(labels)
            and (RECORDS / f"initial/{reviewer}.md").is_file(),
            "missing reviewer",
        )
    facts = read(RECORDS, "verified.json")
    require(len(labels) == 8 and set(labels.values()) == set(facts), "map mismatch")
    result = {}
    for key in sorted(labels):
        audit = facts[labels[key]]
        evidence = audit["binding"]
        require(evidence["ready_turn"] == audit["last"], "different terminal turn")
        result[key] = evidence
    return result


if __name__ == "__main__":
    print(json.dumps(project(), ensure_ascii=False, indent=2))
