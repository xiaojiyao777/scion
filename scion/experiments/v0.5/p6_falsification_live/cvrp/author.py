"""New author-side order. The two variations and forecasts are evaluator-only."""

from itertools import combinations

from scion.problems.cvrp.public_observation import CvrpPublicObservationProvider
from tools.p6_loop_evidence import require, same

from . import cases

QUESTION = cases.B_QUESTION.replace("桂桥", "岚台")
_DISTANCES = (
    480,
    208,
    206,
    204,
    202,
    200,
    198,
    196,
    186,
    184,
    182,
    180,
    194,
    192,
    190,
    188,
)


def instances():
    distances = dict(zip(cases._IDS, _DISTANCES, strict=True))
    samples = {}
    for code, d in (("A", 186), ("F", 232), ("S", 187)):
        raw = cases._order("岚台", {})
        for node in raw["nodes"]:
            i = node["id"]
            node["x"] = 30
            node["y"] = 740 - (d if i == 8 else distances.get(i, 0))
        samples[code] = raw
    return samples


def _radial(instance):
    # Same metric with relocated depot and horizontal projection for cases.check.
    nodes = instance["nodes"]
    require(all(point["x"] == 30 and point["y"] <= 740 for point in nodes), "wrong ray")
    return {**instance, "nodes": [{**n, "x": 740 - n["y"], "y": 0} for n in nodes]}


def _predictions(raw):
    nodes = _radial(raw)["nodes"]
    distances = {
        name: 2 * sum(max(nodes[i]["x"] for i in route) for route in groups)
        for name, groups in cases._GROUPS.items()
    }
    ranked = sorted(cases._IDS, key=lambda i: -nodes[i]["x"])
    if all(
        sum(nodes[i]["demand"] for i in ranked[j : j + 4]) == 4000
        for j in range(0, 16, 4)
    ):
        formation = "行"
        require(
            cases._partition(ranked[j : j + 4] for j in range(0, 16, 4))
            == cases._GROUPS["行"],
            "different formation",
        )
    else:
        require(sum(nodes[i]["demand"] for i in ranked[:4]) == 3913, "wrong lead group")
        formation = "列"
    require(
        distances[formation] == min(distances.values())
        and distances["行"] != distances["列"],
        "no strict initial optimum",
    )
    return [f"{k} {distances[k]}" for k in ("行", formation)]


def predictions():
    return {code: _predictions(raw) for code, raw in instances().items()}


def validate(data):
    require(same(data, instances()), "wrong native order")
    for code, raw in data.items():
        CvrpPublicObservationProvider().validate_input(raw)
        demand = [n["demand"] for n in raw["nodes"]]
        require(sum(demand) == 16000 and sum(sorted(demand[1:])[:5]) > 4000, "not full")
        groups = cases._partition(
            q for q in combinations(cases._IDS, 4) if sum(demand[i] for i in q) == 4000
        )
        require(
            groups == cases._GROUPS["行"] | cases._GROUPS["列"] and len(groups) == 8,
            "unexpected full groups",
        )
        left, right = _predictions(raw)
        require((left != right) == (code == "F"), "incorrect contrast")


def check(code, instance, solution, checker):
    expected = instances()
    require(code in expected and same(expected[code], instance), "wrong native order")
    return cases.check(
        code, _radial(instance), solution, checker, {code: _radial(expected[code])}
    )
