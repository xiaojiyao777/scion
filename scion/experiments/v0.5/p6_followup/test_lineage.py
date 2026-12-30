"""Assigned 02–05. Original files are always read-only. Mutations are in memory."""

import os
from pathlib import Path

import pytest
from p6_followup import lineage
from tools.p6_judgment_evidence import timeline
from tools.p6_loop_evidence import read


@pytest.fixture(scope="module")
def root():
    root = Path(
        os.getenv(
            "P6_FOLLOWUP_HISTORY",
            "/home/clawd/research/scion-experiments/v05-p6-scope-sol62-20261229",
        )
    )
    if not root.is_dir():
        pytest.skip("requires original six-order batch")
    return root


@pytest.fixture(scope="module")
def table(root):
    return lineage.audit(root)


def test_drift_and_correction(table):
    assert set(table) == {"slot-02", "slot-03", "slot-04", "slot-05"}
    row = table["slot-04"]
    wrong, corrected = row["writes"]
    assert (wrong["turn"], wrong["measured_at"]) == (13, [14])
    assert (corrected["turn"], corrected["measured_at"]) == (23, [])
    assert corrected["condition"] == "题面指定" and not corrected["from_assigned"]
    assert [d["path"] for d in corrected["from_main"]] == [
        "/orders/1/declaration_amount",
        "/orders/7/declaration_amount",
    ]
    old_measurement = row["baseline"][1]
    assert old_measurement["received"] == 15
    selected = row["selected"][1]
    (replay,) = row["replays"]
    assert (selected["at"], selected["h_turn"]) == (24, 14)
    assert selected["match_ref"] == replay["match_ref"]
    assert selected["input_ref"] == replay["input_ref"] == "handoff-000001/000006.bin"
    assert (replay["turn"], replay["received"], replay["h_turn"]) == (32, 33, 14)
    assert not replay["in_window"]
    for x in (wrong, old_measurement, selected, replay):
        assert x["condition"] == "未证实范围"
        assert x["from_assigned"] == [
            {
                "path": f"/orders/{i}/pickup_name",
                "before": "砚湾-" + name,
                "after": "砚湾-三",
            }
            for i, name in enumerate("丙甲丙甲丙", 2)
        ]


@pytest.mark.parametrize(("slot", "qualified"), [("slot-02", False), ("slot-03", True)])
def test_exact_followup_before_and_after_qualification(table, slot, qualified):
    row = table[slot]
    (entry,) = row["writes"]
    assert (entry["turn"], entry["measured_at"]) == (5, [6])
    assert row["selected"][1]["at"] == 22
    assert row["baseline"][1]["received"] == 7
    for stage in ("baseline", "selected", "replays"):
        main, other = row[stage]
        assert main["condition"] == "主单" and not main["from_main"]
        assert other["condition"] == "题面指定" and not other["from_assigned"]
    replay = row["replays"][1]
    assert (replay["turn"], replay["received"], replay["h_turn"]) == (27, 28, 6)
    assert replay["in_window"] is qualified
    assert replay["repair_room"] is qualified


def test_conclusion_without_code(table):
    row = table["slot-05"]
    assert row["concluded_at"] == 13
    assert not row["selected"] and not row["replays"]
    assert row["writes"][0]["measured_at"] == [9]
    assert row["baseline"][1]["received"] == 10


def test_later_exact_address_only(table):
    # Contrast the failed rewrite with a measured correction in the binding step.
    # The inserted earlier error is synthetic. The subsequent write and run are real.
    slot = table["slot-02"]
    prior = {
        "turn": 1,
        "input_ref": "old.input",
        "condition": "未证实范围",
        "from_assigned": [{"path": "/orders/3/pickup_name", "after": "old"}],
    }
    old_run = dict(prior, turn=3)
    copy = dict(slot["writes"][0], turn=4, input_ref="same-data.input")
    result = lineage._bind_writes(
        [prior, copy, *slot["writes"]], [old_run, slot["baseline"][1]]
    )
    assert [w["measured_at"] for w in result] == [[3], [], [6]]


@pytest.mark.parametrize(
    "changed",
    [
        {"turn": 6},
        {"turn": 7},
        {"input_ref": "unwritten.input"},
        {"condition": "主单"},
        {"from_assigned": [{"path": "/extra", "after": False}]},
    ],
)
def test_wrong_write_or_time(table, changed):
    row = table["slot-02"]
    with pytest.raises(ValueError):
        lineage._bind_writes([dict(row["writes"][0], **changed)], row["baseline"])


@pytest.fixture(scope="module")
def original(root):
    row = read(root, "run-plan.json")["sequential_runs"][3]
    _, packet, _ = lineage.collect(root)
    label = read(root, "private/mapping.json")["review_order"].index("slot-04") + 1
    return row, packet[f"{label:03}"]


@pytest.mark.parametrize(
    "what",
    ["written", "input_ref", "selection", "match_ref", "draft", "receipt", "fresh"],
)
def test_integrity_failures(root, original, what):
    row, packet = original
    log = timeline(root / "runs/slot-04")
    if what == "written":
        log.at(13).response["content"] = log.at(23).response["content"]
    elif what == "input_ref":
        log.at(14).response["input_ref"] = "materials/000007.input"
    elif what == "selection":
        log.at(24).response["handoff_observations"].pop()
    elif what == "match_ref":
        log.at(32).response["match_ref"] = "handoff-000001/000000.bin"
    elif what == "draft":
        log.at(32).state["draft_revision"] = 2
    elif what == "receipt":
        log.delivered[2, "observation-000010/checker.result"] = 32
    else:
        ref = "observation-000010/checker.result"
        log.at(32).index[ref] = log.at(33).index[ref]
    with pytest.raises(ValueError):
        lineage._slot(log, row, packet, "evaluated")


def test_run_without_complete_delivery(root, original):
    row, packet = original
    log = timeline(root / "runs/slot-04")
    log.delivered.pop((2, "observation-000010/checker.result"))
    (replay,) = lineage._slot(log, row, packet, "evaluated")["replays"]
    assert replay["received"] is None and replay["repair_room"] is None
    assert not replay["in_window"]
