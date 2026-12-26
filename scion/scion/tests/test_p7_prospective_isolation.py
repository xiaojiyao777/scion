"""Synthetic, pre-confirmation only. No real panel, campaign or solver."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from tools.p7_prospective_isolation import audit
from tools.p7_synthetic_cases import GENERATORS, case_key, reproduce

TOOL = Path(__file__).resolve().parents[2] / "tools/p7_prospective_isolation.py"


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
    path.chmod(0o444)


def read(path):
    return json.loads(path.read_bytes())


def update(path, **changes):
    put(path, {**read(path), **changes})


def use(name, source, at, **kwargs):
    return dict(event=name, path=f"inputs/{source}.json", origin=source, at=at, **kwargs)


@pytest.fixture
def bundle(tmp_path):
    root = tmp_path
    slots = [
        {"slot": "a", "problem": "cvrp", "reserved": True},
        {"slot": "b", "problem": "warehouse", "reserved": True},
        {"slot": "c", "problem": "cvrp", "reserved": False},
        {"slot": "d", "problem": "warehouse", "reserved": True},
        {"slot": "e", "problem": "cvrp", "reserved": True},
    ]
    outcomes = ["nominated", "nominated", "nominated", "not_run", "no_candidate"]
    clock = ["plan", "start", "terminal", "reviews", "lock", "draw", "panel", "cutoff"]
    put(
        root / "events.json",
        [{"event": name, "at": i * 10} for i, name in enumerate(clock, 1)],
    )
    history = [use("old1", "old", 1), use("old2", "old", 2)]
    put(root / "history/terminal.json", {"ended": 3, "uses": history})
    planned = [use("planned-" + r["slot"], "visible-" + r["slot"], 10, slot=r["slot"]) for r in slots]
    actual = [
        use("side-a", "eval", 22, slot="a", side="baseline", pair="p1"),
        use("side-b", "eval", 22, slot="a", side="candidate", pair="p1"),
        *[use("public-" + s, "visible-" + s, 27, slot=s, side="public") for s in ("b", "c", "e")],
    ]
    refs = {}
    for n, event in enumerate(history + planned + actual):
        _, raw = reproduce("warehouse" if n < 2 else "cvrp", 0, 100)
        ref = f"observed/{event['event']}.json"
        refs[event["event"]] = ref
        put(root / event["path"], raw)
        put(root / ref, raw)
    put(root / "exposures.json", refs)
    positions = [
        {"problem": problem, "split": split, "template": 0}
        for problem in ("cvrp", "warehouse")
        for split in ("frozen", "retained")
    ]
    plan = {
        "schema": "p7-synthetic-v1",
        "at": 10,
        "slots": slots,
        "history_uses": history,
        "planned": planned,
        "budget": 4,
        "generators": GENERATORS,
        "random_source": "external-once",
        "positions": positions,
    }
    put(root / "plan.json", plan)
    put(root / "lock/plan.json", plan)
    put(
        root / "terminal.json",
        {
            "at": 30,
            "reviews_at": 40,
            "actual": actual,
            "outcomes": [{"slot": r["slot"], "outcome": o} for r, o in zip(slots, outcomes, strict=True)],
        },
    )
    put(root / "lock/comparisons.json", {"at": 50, "slots": ["a", "b"], "budget": 4})
    for slot in ("a", "b"):
        for side in ("baseline", "candidate"):
            for folder in ("research", "lock"):
                tree = root / folder / slot / side
                put(tree / "solver.py", f"# synthetic {slot} {side}".encode())
                put(tree / "nested/dependency.py", b"# dependency\n")
    put(
        root / "random-source.json",
        {"source": "external-once", "at": 60, "ref": "draw/input.bin"},
    )
    put(root / "draw/input.bin", b"".join(i.to_bytes(16, "big") for i in (1, 2, 3, 4)))
    manifest = []
    for i, position in enumerate(positions):
        origin, body = reproduce(position["problem"], position["template"], i + 1)
        ref = f"panel/{i}.json"
        put(root / ref, body)
        slot = "a" if i < 2 else "b"
        readings = {slot: {"baseline": ref, "candidate": ref}}
        manifest.append({**position, "origin": origin, "readings": readings})
    put(root / "panel.json", {"at": 70, "positions": manifest})
    put(
        root / "access.json",
        [
            {
                "at": at,
                "resource": resource,
                "role": role,
                "operation": action,
                "errno": code,
            }
            for at in (15, 75)
            for resource in ("inputs", "results")
            for role, actions, code in (
                ("research", ("read", "list", "alias", "write"), 13),
                ("evaluator", ("read",), 0),
            )
            for action in actions
        ],
    )
    return root


def check_blocked(bundle, reason=None):
    result = audit(bundle)
    assert result["prospective_draw"] in {"conflict", "unverified"}
    assert not result["admission"] and result["effect"] == "untested"
    if reason:
        assert reason in result["conflicts"] + result["evidence_gaps"]
    return result


def missing_history(root):
    for ref in ("inputs/old.json", "observed/old1.json", "observed/old2.json"):
        (root / ref).unlink()
    update(root / "exposures.json", old1=None, old2=None)


def test_i1_exact_synthetic_replay_is_read_only_even_when_consistent(bundle, capsys):
    snapshot = {p: p.read_bytes() for p in bundle.rglob("*") if p.is_file()}
    result = audit(bundle)
    assert result == {
        "scope": "synthetic_preconfirmation_only",
        "global_history": "recorded_cases_disjoint",
        "prospective_draw": "recorded_draw_consistent",
        "counts": {
            "allocated": 5,
            "comparisons": 2,
            "positions": 4,
            "history_uses": 2,
            "historical_missing_paths": 0,
            "planned_uses": 5,
            "actual_uses": 5,
            "access_probes": 20,
        },
        "conflicts": [],
        "evidence_gaps": [],
        "admission": False,
        "effect": "untested",
    }
    assert capsys.readouterr().out == ""
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(map(str, (TOOL.parents[1], TOOL.parents[2]))),
    }
    cli = subprocess.run(
        [sys.executable, "-B", str(TOOL), str(bundle)],
        env=env,
        check=True,
        capture_output=True,
    )
    assert json.loads(cli.stdout) == result and not cli.stderr
    assert snapshot == {p: p.read_bytes() for p in bundle.rglob("*") if p.is_file()}


def test_i2_old_missing_path_keeps_every_use_and_distinct_claim(bundle):
    missing_history(bundle)
    result = audit(bundle)
    assert result["counts"]["historical_missing_paths"] == 1
    assert result["counts"]["historical_missing_uses"] == result["counts"]["history_uses"] == 2
    assert result["global_history"] == "unverified"
    assert result["prospective_draw"] == "recorded_draw_consistent"
    assert result["evidence_gaps"] == ["historical_bytes_missing"] and not result["admission"]


@pytest.mark.parametrize("change", ["deleted", "late", "missing-terminal", "import", "found", "omitted"])
def test_i2_history_must_be_bounded_and_accounted_for(bundle, change):
    missing_history(bundle)
    record = bundle / "history/terminal.json"
    if change == "deleted":
        update(record, uses=read(record)["uses"][:1])
    elif change == "late":
        update(record, ended=21)
    elif change == "missing-terminal":
        record.unlink()
    elif change == "import":
        current = read(bundle / "terminal.json")["actual"]
        current[-1]["origin"] = "old"
        update(bundle / "terminal.json", actual=current)
    elif change == "found":
        put(bundle / "observed/old2.json", b"{}")
    elif change == "omitted":
        refs = read(bundle / "exposures.json")
        del refs["old1"]
        put(bundle / "exposures.json", refs)
    check_blocked(bundle)


@pytest.mark.parametrize("case", [0, 2])
def test_i3_equivalent_renamed_case_in_unstarted_slot_blocks_all_despite_old_gap(bundle, case):
    missing_history(bundle)
    body = read(bundle / f"panel/{case}.json")
    if case == 0:
        body["name"] = "new-seed"
        body["nodes"].reverse()
        body["depot"] += 1000
        for n in body["nodes"]:
            n["id"] += 1000
            n["x"] += 13
            n["y"] *= -1
    else:
        body.pop("_meta")
        body["orders"].reverse()
        for i, order in enumerate(body["orders"]):
            order["order_id"] = f"renamed-{i}"
            order["spu_list"].reverse()
            if order["locked_vehicle_id"]:
                order["locked_vehicle_id"] += "-renamed"
    for ref in ("observed/planned-d.json", "inputs/visible-d.json"):
        put(bundle / ref, body)
    result = check_blocked(bundle, "case_content_overlap")
    assert "case_bytes_overlap" not in result["conflicts"]
    assert "historical_bytes_missing" in result["evidence_gaps"] and result["global_history"] == "conflict"


def test_i3_warehouse_key_preserves_lock_groups(bundle):
    body = read(bundle / "panel/3.json")
    before = case_key(body)
    locked = [o for o in body["orders"] if o["locked_vehicle_id"]]
    locked[0]["locked_vehicle_id"] = locked[1]["locked_vehicle_id"]
    assert case_key(body) != before


@pytest.mark.parametrize(
    "change,reason",
    [
        ("old", "case_bytes_overlap"),
        ("same-origin", "case_source_overlap"),
        ("unreadable", "unverified_use"),
        ("missing-side", "missing_actual_side"),
        ("funnel", "case_bytes_overlap"),
        ("unknown", "unsupported_case"),
        ("reused", "case_content_overlap"),
        ("wrong-original", "exposure_bytes_changed"),
    ],
)
def test_i3_known_exposure_and_missing_evidence(bundle, change, reason):
    body = (bundle / "panel/0.json").read_bytes()
    if change == "old":
        for ref in ("inputs/old.json", "observed/old1.json", "observed/old2.json"):
            put(bundle / ref, body)
    elif change == "same-origin":
        rows = read(bundle / "terminal.json")["actual"]
        rows[0]["origin"] = read(bundle / "panel.json")["positions"][0]["origin"]
        update(bundle / "terminal.json", actual=rows)
    elif change == "unreadable":
        (bundle / "observed/side-a.json").unlink()
    elif change == "missing-side":
        update(
            bundle / "terminal.json",
            actual=read(bundle / "terminal.json")["actual"][1:],
        )
    elif change == "funnel":
        for ref in ("inputs/eval.json", "observed/side-a.json", "observed/side-b.json"):
            put(bundle / ref, body)
    elif change == "unknown":
        for ref in ("inputs/visible-d.json", "observed/planned-d.json"):
            put(bundle / ref, {"unexpected": 1})
    elif change == "reused":
        put(bundle / "panel/1.json", body)
    elif change == "wrong-original":
        put(bundle / "inputs/eval.json", body)
    check_blocked(bundle, reason)


@pytest.mark.parametrize(
    "change",
    ["omit", "replace", "baseline", "candidate", "budget", "template", "late-lock"],
)
def test_i4_all_comparisons_locked_before_draw(bundle, change):
    if change == "omit":
        update(
            bundle / "terminal.json",
            outcomes=read(bundle / "terminal.json")["outcomes"][:-1],
        )
    elif change == "replace":
        update(bundle / "lock/comparisons.json", slots=["c", "b"])
    elif change in ("candidate", "baseline"):
        put(bundle / f"lock/a/{change}/nested/dependency.py", b"# changed")
    elif change == "budget":
        update(bundle / "lock/comparisons.json", budget=5)
    elif change == "template":
        rows = read(bundle / "lock/plan.json")["positions"]
        rows[0]["template"] = 1
        update(bundle / "lock/plan.json", positions=rows)
    elif change == "late-lock":
        update(bundle / "lock/comparisons.json", at=65)
    check_blocked(bundle)


@pytest.mark.parametrize(
    "change",
    [
        "early",
        "extra-draw",
        "duplicate",
        "swap",
        "short",
        "missing",
        "extra",
        "altered",
        "one-side",
        "wrong-side",
    ],
)
def test_i5_one_draw_fixed_positions_no_replacement(bundle, change):
    path = bundle / "draw/input.bin"
    raw = path.read_bytes()
    if change == "early":
        update(bundle / "random-source.json", at=5)
    elif change == "extra-draw":
        put(bundle / "draw/other.bin", raw)
    elif change == "duplicate":
        put(path, raw[:16] + raw[:16] + raw[32:])
    elif change == "swap":
        put(path, raw[16:32] + raw[:16] + raw[32:])
    elif change == "short":
        put(path, raw[:-1])
    elif change == "missing":
        (bundle / "panel/0.json").unlink()
    elif change == "extra":
        put(bundle / "panel/4.json", b"{}")
    elif change == "altered":
        update(bundle / "panel/0.json", name="altered")
    elif change in ("one-side", "wrong-side"):
        manifest = read(bundle / "panel.json")
        sides = manifest["positions"][0]["readings"]["a"]
        if change == "one-side":
            del sides["candidate"]
        else:
            sides["candidate"] = "panel/1.json"
        put(bundle / "panel.json", manifest)
    check_blocked(bundle)


@pytest.mark.parametrize(
    "change",
    [
        "before",
        "after",
        "control",
        "read",
        "write",
        "disclose",
        "escape",
        "symlink",
        "hardlink",
        "unreadable",
        "event",
        "mutable",
    ],
)
def test_i6_no_access_or_evidence_shortcut_and_no_private_output(bundle, change):
    log = read(bundle / "access.json")
    panel = bundle / "panel/0.json"
    if change == "before":
        log = log[10:]
    elif change == "after":
        log.pop()
    elif change == "control":
        log[-1]["errno"] = 13
    elif change in ("read", "write"):
        next(x for x in log if x["operation"] == change)["errno"] = 0
    elif change == "disclose":
        log.append(
            {
                "at": 76,
                "role": "research",
                "resource": "results",
                "operation": "disclose",
                "errno": 0,
            }
        )
    elif change == "escape":
        update(bundle / "exposures.json", old1="../private-data.json")
    elif change in ("symlink", "hardlink"):
        other = bundle / "private-data.json"
        panel.rename(other)
        if change == "symlink":
            panel.symlink_to(other)
        else:
            panel.hardlink_to(other)
    elif change == "unreadable":
        put(bundle / "observed/planned-d.json", b"private-data")
    elif change == "event":
        put(bundle / "events.json", read(bundle / "events.json")[:-1])
    elif change == "mutable":
        panel.chmod(0o644)
    put(bundle / "access.json", log)
    result = check_blocked(bundle)
    assert not any(
        s in json.dumps(result) for s in (str(bundle), "private-data", "orders", "nodes", "input.bin")
    )


@pytest.mark.parametrize("name", ["leak.py", "leak.json"])
def test_i3_research_source_is_checked_even_with_matching_complete_tree_copies(bundle, name):
    case = read(bundle / "panel/0.json")
    raw = repr(case).encode() if name.endswith(".py") else json.dumps(case).encode()
    for folder in ("research", "lock"):
        put(bundle / folder / "a/candidate" / name, raw)
    check_blocked(bundle, "case_content_overlap")


@pytest.mark.parametrize("path", ["inputs/undeclared.json", "observed/extra.json"])
def test_i3_no_unlisted_files_in_recorded_exposure_scope(bundle, path):
    put(bundle / path, (bundle / "panel/0.json").read_bytes())
    result = check_blocked(bundle, "exposure_coverage")
    assert "case_bytes_overlap" in result["conflicts"]


def test_i4_unknown_lock_tree_blocks_even_if_comparison_list_matches(bundle):
    put(bundle / "lock/c/candidate/solver.py", b"raise RuntimeError('not executable')\n")
    check_blocked(bundle, "source_unverified")


def test_i5_draw_seed_cannot_be_preselected_in_plan(bundle):
    for path in ("plan.json", "lock/plan.json"):
        update(bundle / path, generation_seeds=[1, 2, 3, 4])
    check_blocked(bundle, "plan_or_draw_unverified")


@pytest.mark.parametrize("raw", [b'["nodes"]', b'{"orders":null}', b'{"nodes":[],"nodes":[]}', b"NaN"])
def test_i6_malformed_bodies_are_unknown_without_leaking_input(bundle, raw):
    for path in ("observed/planned-d.json", "inputs/visible-d.json"):
        put(bundle / path, raw)
    check_blocked(bundle, "unsupported_case")


@pytest.mark.parametrize("as_bytes", [False, True])
@pytest.mark.parametrize("position", [0, 2])
def test_i3_embedded_json_literal_with_old_gaps_blocks_both_claims(bundle, position, as_bytes):
    missing_history(bundle)
    body = (bundle / f"panel/{position}.json").read_bytes()
    literal = body if as_bytes else body.decode()
    source = f"import json\ncase = json.loads({literal!r})\n".encode()
    for folder in ("research", "lock"):
        put(bundle / folder / "a/candidate/solver.py", source)
    result = check_blocked(bundle, "case_content_overlap")
    assert result["global_history"] == "conflict"
    assert "historical_bytes_missing" in result["evidence_gaps"]


@pytest.mark.parametrize("extra", ["lock/earlier-draw.bin", "panel-2/0.json", "history/earlier.json"])
def test_i5_unlisted_draw_outside_the_panel_folder_is_rejected(bundle, extra):
    put(bundle / extra, (bundle / "draw/input.bin").read_bytes())
    check_blocked(bundle)


def test_i6_malformed_warehouse_amount_limits_reject_without_traceback(bundle):
    for path in ("inputs/old.json", "observed/old1.json", "observed/old2.json"):
        update(bundle / path, amount_limits=[])
    check_blocked(bundle, "unsupported_case")
