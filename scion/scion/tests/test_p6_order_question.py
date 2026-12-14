"""P6 operator-side single order assignment, independent of source role and history."""

from copy import deepcopy

import pytest
from tools.p6_order_question import order_research_input


@pytest.fixture
def args(tmp_path):
    ref = "materials/000037.input"
    data = b'{"d": 1, "n": 2}'
    (tmp_path / "materials").mkdir()
    (tmp_path / ref).write_bytes(data)
    entry = {
        "ref": ref,
        "kind": "input",
        "phase": "public",
        "bytes": len(data),
        "source_condition": None,
    }
    earlier = dict(entry, ref="history/old.input", origin_ref=ref, origin_scope="old")
    return {
        "question": "哪种改法适合本批订单？",
        "ref": ref,
        "public": tmp_path,
        "expected": b'{"n":2, "d":1}',
        "context": {
            "public_observation": {
                "phase": "hypothesis",
                "limits": {"max_input_bytes": 100, "max_json_depth": 4, "max_collection_items": 10},
            },
            "research_material_index": [earlier, entry],
        },
    }


def test_explicit_local_address_even_if_previous_has_the_same_name(args):
    original = deepcopy(args)
    assert order_research_input(**args) == {
        "current_question": args["question"]
        + "\n本题所说的订单是本次公开材料索引中 ref 为 materials/000037.input 的输入。",
        "observations": [],
    }
    assert args == original


def test_question_cannot_reassign_or_overflow_cli_envelope(args):
    previous = order_research_input(**args)["current_question"]
    with pytest.raises(ValueError, match="already assigns"):
        order_research_input(**{**args, "question": previous.replace("000037", "000001")})
    with pytest.raises(ValueError, match="too large"):
        order_research_input(**{**args, "question": "x" * 262080})


@pytest.mark.parametrize(
    "bad",
    [
        "unavailable",
        "duplicate",
        "absent",
        "multiple",
        "origin",
        "history_chain",
        "size",
        "not_local",
        "escape",
        "alias",
        "link",
        "missing",
        "wrong_phase",
    ],
)
def test_refuse_ambiguous_or_unusable_targets(args, bad):
    index = args["context"]["research_material_index"]
    entry = index[1]
    path = args["public"] / args["ref"]
    if bad == "duplicate":
        index.append(dict(entry))
    elif bad == "multiple":
        index.append(dict(entry, ref="materials/000008.input"))
    elif bad == "absent":
        index.pop()
    elif bad == "not_local":
        args["ref"] = index[0]["ref"]
    elif bad == "escape":
        args["ref"] = entry["ref"] = "materials/../materials/000037.input"
    elif bad == "unavailable":
        entry["availability"] = "unavailable"
    elif bad == "origin":
        entry["origin_ref"] = "old"
    elif bad == "history_chain":
        entry["reference_origins"] = [{"scope": "previous", "ref": args["ref"]}]
    elif bad == "wrong_phase":
        args["context"]["public_observation"]["phase"] = "code"
    elif bad == "size":
        entry["bytes"] += 1
    elif bad == "link":
        path.symlink_to(path.rename(path.with_suffix(".copy")))
    elif bad == "missing":
        path.unlink()
    else:
        (args["public"] / "alias").hardlink_to(path)
    with pytest.raises((ValueError, FileNotFoundError)):
        order_research_input(**args)


@pytest.mark.parametrize(
    "expected",
    [
        b'{"d":true,"n":2}',
        b'{"d":1.0,"n":2}',
        b'{"d":1,"n":3}',
        b'{"d":1,"n":5,"n":2}',
        b" " * 100 + b"{}",
    ],
)
def test_typed_comparison_and_public_decoder(args, expected):
    with pytest.raises(ValueError):
        order_research_input(**{**args, "expected": expected})
