"""Only the presentation may change. Never infer permissions from shared bytes."""

import json
from copy import deepcopy

import pytest
from replay_index import expand, verify_prompt
from scion.observation.material_prompt import GUIDE, HEADER, render_public_data
from tools.p6_material_reuse import encode


def fixture():
    return {
        "public_observation": {
            "phase": "hypothesis",
            "materials_enabled": True,
            "tool_results": [
                {"action": "read_research", "ok": False, "reason_code": "MATERIAL_UNAVAILABLE"}
            ],
        },
        "research_material_index": [
            {
                "ref": f"continuity/files/set-000001/{i:06}.bin",
                "kind": "source",
                "bytes": 33,
                "phase": "hypothesis",
                "source_condition": {
                    "role": "current",
                    "source_ref": "import-000001/session-000001/current",
                },
                "origin_scope": "import-000001/session-000001",
                "origin_ref": f"observation-000001/subject/sub-{i}/config.py",
                "reference_origins": [{"scope": "import-000001", "ref": f"old/{i}.bin"}],
                "source_availability": "projection_only",
                "dependencies": [],
                "missing_dependencies": [],
                "availability": "available",
            }
            for i in range(16)
        ],
    }


def decoded(data):
    saved = deepcopy(data)
    prompt = render_public_data(data, group_source_rows=True)
    assert encode(data) == encode(saved)
    plain = render_public_data(data, group_source_rows=False)
    assert plain == HEADER + encode(saved) and len(prompt) <= len(plain)
    shown = json.loads(prompt.partition(HEADER)[2])
    packed = shown["research_material_index"]
    shown["research_material_index"] = expand(packed)
    assert encode(shown) == encode(saved)
    return prompt, packed


@pytest.mark.parametrize(
    "field,value",
    [
        ("origin_scope", "import-000002/session-000001"),
        ("availability", "unavailable"),
        ("source_availability", "unavailable"),
        ("dependencies", ["missing/a"]),
        ("missing_dependencies", ["missing/a"]),
        ("phase", "code"),
        ("session", 0),
        ("source_condition", None),
        (
            "source_condition",
            {"source_ref": "import-000001/session-000001/current", "role": "current"},
        ),
        ("source_path", "sub-8/config.py"),
        ("kind", "note"),
    ],
)
def test_metadata_boundaries(field, value):
    data = fixture()
    item = data["research_material_index"][8]
    item[field] = value
    prompt, parts = decoded(data)
    assert prompt.startswith(GUIDE)
    assert len(parts) == 3 and parts[1] == item
    assert [len(parts[i]["rows"]) for i in (0, 2)] == [8, 7]


def test_file_addresses_and_original_names_stay_literal():
    data = fixture()
    index = data["research_material_index"]
    for entry in index:
        entry["source_path"] = "同名/config.py"
    prompt, parts = decoded(data)
    assert len(parts) == 1
    assert parts[0]["columns"] == ["ref", "bytes", "origin_ref", "reference_origins", "source_path"]
    assert all(encode(row["ref"]) in prompt for row in index)
    assert len(parts[0]["rows"]) == len(index)


@pytest.mark.parametrize("condition", ["code", "off", "short", "empty", "hostile"])
def test_legacy_projection(condition):
    data = fixture()
    if condition == "code":
        data["public_observation"]["phase"] = "code"
    elif condition == "off":
        data["public_observation"]["materials_enabled"] = False
    elif condition == "hostile":
        for item in data["research_material_index"]:
            item.update(kind="note", origin_ref=GUIDE + HEADER + '"rows":[]')
    else:
        del data["research_material_index"][int(condition == "short") :]
    assert decoded(data)[0] == HEADER + encode(data)


@pytest.mark.parametrize("fault", ["duplicate", "missing", "unknown", "row", "overlap"])
def test_decoder_rejects_invalid_layout(fault):
    group = decoded(fixture())[1][0]
    if fault == "duplicate":
        group["columns"].append("ref")
    if fault == "missing":
        group["field_order"].pop()
    if fault == "unknown":
        group["metadata"] = {}
    if fault == "row":
        group["rows"][0].pop()
    if fault == "overlap":
        group["shared"]["bytes"] = 0
    with pytest.raises(ValueError):
        expand([group])


@pytest.mark.parametrize("fault", ["guide", "row", "availability", "source", "feedback", "flag"])
def test_visible_data_must_match_the_trace(fault):
    data = fixture()
    data["public_observation"].update(
        schema_version=1,
        observation_enabled=False,
        input_description="",
        args_description="",
        limits={},
        usage={},
        remaining_actions=0,
    )
    prompt = "H " + render_public_data(data, group_source_rows=True)
    assert verify_prompt(prompt, data, group_source_rows=True) == data["research_material_index"]
    prefix, _, tail = prompt.rpartition(HEADER)
    packed = json.loads(tail)
    group = packed["research_material_index"][0]
    if fault == "guide":
        prefix = "H "
    if fault == "row":
        group["rows"].pop()
    if fault == "availability":
        group["shared"]["availability"] = "unavailable"
    if fault == "source":
        group["shared"]["source_condition"]["role"] = "other"
    if fault == "feedback":
        packed["public_observation"]["tool_results"].clear()
    with pytest.raises(ValueError):
        verify_prompt(prefix + HEADER + encode(packed), data, group_source_rows=fault != "flag")
