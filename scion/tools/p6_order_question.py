"""Operator preparation of single-order P6 tasks from a public H preview."""

import json
import re
from pathlib import Path

from scion.core.research_input import normalize_research_input
from scion.observation.continuity import validate_entry
from scion.problem.public_input import decode_public_json
from tools.p6_material_reuse import require


def order_research_input(
    question: str, *, ref: str, expected: bytes, public: Path, context: dict
) -> dict:
    """Prepare --research-input without looking up a target in prior research.

    The caller supplies both the assigned JSON and an explicit local address in
    a preview of this task. Verify the resulting first turn again when freezing.
    """
    require(type(question) is str and question.strip(), "missing question")
    prefix = "本题所说的订单是本次公开材料索引中 ref 为 "
    require(prefix not in question, "question already assigns an order input")
    require(
        type(ref) is str and re.fullmatch(r"materials/[0-9]{6,}\.input", ref), "invalid address"
    )
    exposure = context["public_observation"]
    require(exposure["phase"] == "hypothesis", "expected public H preview")
    entries = context["research_material_index"]
    for entry in entries:
        validate_entry(entry)
    require(len({e["ref"] for e in entries}) == len(entries), "duplicate address")
    local = [
        e
        for e in entries
        if e["kind"] == "input"
        and e["phase"] == "public"
        and "origin_scope" not in e
        and "origin_ref" not in e
    ]
    require(len(local) == 1 and local[0]["ref"] == ref, "expected a single current input")
    item = local[0]
    require(not item.get("reference_origins"), "historical input chain")
    require(item.get("availability", "available") == "available", "unavailable input")
    limits = exposure["limits"]
    size = limits["max_input_bytes"]
    path = public / ref
    require(path.resolve(strict=True) == path.absolute() and path.is_file(), "unsafe input path")
    stat = path.stat()
    require(
        stat.st_nlink == 1 and stat.st_size == item["bytes"] <= size, "invalid input size or alias"
    )

    def canonical(raw):
        obj = decode_public_json(
            raw,
            max_bytes=size,
            max_depth=limits["max_json_depth"],
            max_collection_items=limits["max_collection_items"],
        )
        # Python mapping equality alone conflates booleans, integers and floats.
        return json.dumps(obj, sort_keys=True, allow_nan=False)

    with path.open("rb") as stream:
        body = stream.read(item["bytes"] + 1)
    require(len(body) == item["bytes"] and canonical(body) == canonical(expected), "wrong input")
    return normalize_research_input(
        {
            "current_question": f"{question}\n{prefix}{ref} 的输入。",
            "observations": [],
        }
    )
