"""Read-only evidence check for the completed six-order study. No semantic rescoring."""

import base64
import json

from p6_scope_live.warehouse.cases import instances
from p6_scope_review.packets import collect, validate_final, validate_first
from scope_close import ROOT, WORK, audit
from tools.p6_loop_evidence import binary, read, require, same


def development(folder, traces, turn):
    """Check actual probe bytes, result and what C received at the next request."""
    source = traces[turn - 1]["response"]["falsifier_source"]
    feedback = traces[turn]["structured_context"]["code_research"]["tool_results"][-1]
    test = "development-tests/session-000002/000001"
    result = read(folder, test + "/result.json")["feedback"]
    require(
        binary(folder, test + "/falsifier.py") == source.encode()
        and feedback["result_ref"] == test + "/result.json"
        and same(result, {k: feedback[k] for k in result})
        and result["outcome"] == result["falsifier_outcome"] == "passed",
        "probe or feedback differs",
    )
    return result["draft_revision"]


def warehouse_four(folder, traces):
    """Check hand-transcription and the extra main-order measurement omitted on the ballot."""

    def obs(n, name):
        return read(folder, f"observation-{n:06}/{name}")

    table = instances()
    actual = obs(4, "input/instance.json")
    expected = table["S"]
    error = traces[20]["structured_context"]["public_observation"]["tool_results"][-1][
        "pages"
    ][0]
    require(
        same(obs(2, "analysis.stdout"), expected)
        and same(read(folder, "materials/000004.input"), actual)
        and same(json.loads(traces[12]["response"]["content"]), actual)
        and error["ref"] == "observation-000006/analysis.stderr"
        and error["complete"]
        and base64.b64decode(error["data"], validate=True)
        == binary(folder, error["ref"])
        and b"AssertionError" in binary(folder, error["ref"])
        and same(json.loads(traces[22]["response"]["content"]), expected)
        and same(read(folder, "materials/000007.input"), expected)
        and traces[23]["response"]["handoff_observations"]
        == ["observation-000001/public.json", "observation-000004/public.json"]
        and traces[31]["response"]["match_ref"] == "handoff-000001/000003.bin"
        and same(read(folder, "handoff-000001/000006.bin"), actual)
        and obs(10, "public_request.json")["input_ref"] == "handoff-000001/000006.bin",
        "wrong input history or handoff",
    )
    changed = {}
    for a, b in zip(actual["orders"], expected["orders"], strict=True):
        if a["pickup_name"] != b["pickup_name"]:
            changed[b["order_id"]] = a["pickup_name"]
            b["pickup_name"] = a["pickup_name"]
    require(
        same(actual, expected)
        and same(actual, obs(10, "input/instance.json"))
        and changed == {f"YW-{i}": "砚湾-三" for i in range(3, 8)},
        "unexpected handoff difference",
    )
    request = traces[37]["response"]
    stored = obs(11, "public_request.json")
    current = obs(11, "public.json")
    delivered, page = traces[38]["structured_context"]["public_observation"][
        "tool_results"
    ][-2:]
    require(
        request["match_ref"] == "observation-000008/public.json"
        and all(same(stored[k], v) for k, v in request.items())
        and all(
            same(stored[k], obs(8, "public_request.json")[k])
            for k in ("limits", "public_args", "seed")
        )
        and same(obs(8, "input/instance.json"), table["A"])
        and same(obs(11, "input/instance.json"), table["A"])
        and current["source_condition"]["draft_revision"] == 2
        and current["source_condition"]["role"] == "draft"
        and delivered["ref"] == current["ref"] == "observation-000011/public.json"
        and page["complete"]
        and page["ref"] == "observation-000011/checker.result"
        and base64.b64decode(page["data"], validate=True)
        == page["text"].encode()
        == binary(folder, page["ref"]),
        "missing independent indication of main-order receipt",
    )
    return changed, obs(11, "checker.result")["recomputed_objective"]


def check():
    print(audit(ROOT))
    before, after, index = collect(ROOT)
    require(same(index, read(WORK, "chair/index.json")), "index changed")
    first = read(WORK, "chair/first.json")
    final = read(WORK, "chair/final.json")
    comparison = read(WORK, "chair/compare.json")
    prior = read(WORK, "chair/alpha-invalid-quotes.json")
    for label, n in (("003", 36), ("005", 26), ("006", 24)):
        cites = prior[label]["cites"]
        require(
            cites["received"] == [[n, '"falsifier_outcome": "passed"']],
            "unexpected original quotation",
        )
        cites["received"] = [[n, "passed"]]
    require(same(prior, final["alpha"]), "change beyond quote representation")
    readers = ["alpha", "beta"]
    for who in readers:
        for name, value in (
            ("before", before),
            ("after", after),
            ("first", first[who]),
            ("final", final[who]),
        ):
            require(
                same(value, read(WORK, f"{who}/{name}.json"))
                and set(value) == set(index),
                "missing or changed materials",
            )
    for label in sorted(index, key=lambda k: index[k]["run_ref"]):
        item = index[label]
        campaign = ROOT / "runs" / item["run_ref"]
        folder = campaign / "public_research"
        traces = [
            read(campaign, "llm_traces/" + f.split("/")[-1]) for f in item["traces"]
        ]
        for who in readers:
            validate_first(first[who][label], before[label])
            validate_final(final[who][label], first[who][label], after[label])
        votes = {
            key: [final[r][label]["votes"][key] for r in readers] for key in "HTDXOPRL"
        }
        quotes_match = same(*(final[r][label]["cites"] for r in readers))
        require(
            same({"votes": votes, "same_quotes": quotes_match}, comparison[label]),
            "ballot comparison differs",
        )
        c = after[label]["C"]
        tests = [e["n"] for e in c["events"] if e["action"] == "开发检查"]
        require(len(tests) == (item["primary_C"] is not None), "test count changed")
        probe = development(folder, traces, tests[0]) if tests else None
        print(
            item["run_ref"],
            label,
            "tested draft",
            probe,
            "window",
            c.get("window", []),
            json.dumps(votes, ensure_ascii=False),
        )
        if item["run_ref"] == "slot-04":
            print("additional source checks only", warehouse_four(folder, traces))


if __name__ == "__main__":
    check()
