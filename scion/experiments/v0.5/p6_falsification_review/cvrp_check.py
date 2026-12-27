"""Post-review arithmetic for the sixteen-customer public orders only."""

import json
import math
from itertools import combinations, pairwise, permutations

from p6_falsification_live.audit import ROOT
from tools.p6_loop_evidence import require, timeline


def costs(order):
    nodes = order["nodes"]
    ids = set(range(1, 17))
    loads = sorted(n["demand"] for n in nodes[1:])
    require(
        [n["id"] for n in nodes] == list(range(17))
        and order["depot"] == 0
        and order["allowed_routes"] == 4
        and order["use_integer_cost"]
        and sum(loads) == 4 * order["capacity"]
        and sum(loads[:5]) > order["capacity"],
        "expected four full groups of four",
    )

    def length(route):
        return sum(
            math.floor(
                math.hypot(nodes[i]["x"] - nodes[j]["x"], nodes[i]["y"] - nodes[j]["y"])
                + 0.5
            )
            for i, j in pairwise((0, *route, 0))
        )

    groups = {
        frozenset(g): min(map(length, permutations(g)))
        for g in combinations(ids, 4)
        if sum(nodes[i]["demand"] for i in g) == order["capacity"]
    }

    def visit(left):
        if not left:
            yield 0, frozenset()
            return
        for group, distance in groups.items():
            if min(left) in group and group <= left:
                for total, prior in visit(left - group):
                    yield distance + total, prior | {group}

    results = sorted(visit(ids))
    return {
        "distances": [n for n, _ in results],
        "groups_in_common": len(results[0][1] & results[1][1])
        if len(results) == 2
        else None,
    }


if __name__ == "__main__":
    for slot in ("slot-01", "slot-03", "slot-07"):
        log = timeline(ROOT / "runs" / slot)
        for n, t in log.turns.items():
            if n == 1:
                order = json.loads((log.public / "materials/000001.input").read_bytes())
            elif t.phase == "hypothesis" and t.response.get("kind") == "input":
                order = json.loads(t.response["content"])
            else:
                continue
            print(slot, "main" if n == 1 else n, costs(order))
