"""Recreate the five pickup changes as public input data, without replaying old code."""

import json
from copy import deepcopy

from p6_scope_live.warehouse.cases import instances
from scion.tests.test_followup_inputs import (
    compare,
    context,
    make_controller,
    opened,
    turn,
    write,
)
from scion.tests.test_public_research_sessions import hypothesis


def test_warehouse_comparison_respects_handoff_and_reports_five_changes(tmp_path):
    required = instances()["S"]
    wrong = deepcopy(required)
    for row in wrong["orders"][2:7]:
        row["pickup_name"] = "砚湾-三"
    ctrl = make_controller(
        tmp_path,
        warehouse=True,
        compare_inputs=True,
        followup_input=json.dumps(required, ensure_ascii=False),
    )
    h = opened(ctrl)
    a, b = write(h, wrong), write(h, required)
    expected = [
        {
            "path": f"/orders/{i}/pickup_name",
            "before": "砚湾-三",
            "after": required["orders"][i]["pickup_name"],
        }
        for i in range(2, 7)
    ]
    assert compare(h, a, b)["changes"] == expected
    handoff = h.freeze_handoff(hypothesis(), [a])
    c = opened(ctrl, "code", handoff=handoff)
    c.research_context = lambda: context(limit=1)
    public = c.augment(turn("code"), can_submit=True).structured_context[
        "public_observation"
    ]
    copy = c.handoff_entries[0]["ref"]
    new = public["followup_input_ref"]
    assert compare(c, copy, new)["changes"] == expected
    assert compare(c, b, new)["reason_code"] == "REF_NOT_VISIBLE"
