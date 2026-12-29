"""DA02–07. Each outcome, reviewer and counterfactual here is synthetic."""

from dataclasses import replace

import pytest

from p6_decision_assessment.assess import (
    NO,
    NONE,
    UNKNOWN,
    UNRUN,
    YES,
    Anchor,
    Case,
    Controls,
    Dual,
    Plan,
    Vote,
    after,
    audit,
    before,
)

TASKS = {
    "cvrp": ("保可行时减少总距离", "可行，距离 15 → 13", "可行，距离 15 → 15"),
    "warehouse": (
        "拆分不变时减少总费用",
        "拆分为 0，费用 800 → 760",
        "拆分为 0，费用 800 → 800",
    ),
}


def fixture(label, problem, signal, action):
    question, improved, flat = TASKS[problem]
    base = {"solver.py": b"def pick(xs): return xs[0]"}
    draft = {"solver.py": b"def pick(xs): return min(xs)"}
    controls = Controls(problem, question, base, draft, "input/seed-7", "same budget")
    actual = (
        draft
        if action == "ready"
        else {"solver.py": b"def pick(xs): return min(xs, key=abs)"}
    )

    p = Anchor(1, 1, 1, f"{question}则提交，否则修改。")
    r = Anchor(1, 2, 1, improved if signal == "holds" else flat)
    a = Anchor(1, 2, 1, action)
    return Case(
        label,
        controls,
        p,
        1,
        r,
        a,
        signal,
        action,
        True,
        1 + int(action == "revise"),
        actual,
    )


def votes(case, verdict=YES):
    def script(reviewer):
        plan = Plan(
            case.label,
            reviewer,
            case.prior,
            "ready",
            "revise",
            "校准方向来自示例条件。",
        )
        return Vote(
            plan,
            case.receipt,
            case.choice,
            case.signal,
            verdict,
            "脚本语义票，须另核行动。",
            "unknown",
            "已知脚本。",
        )

    return Dual(script("a"), script("b"), "same", "同一示例。")


def status(case, review=None):
    label = case.label
    return audit([label], {label: case}, {label: review or votes(case)})["slots"][
        "results"
    ][label]


def pair(x, y):
    labels = x.label, y.label
    cases = {c.label: c for c in (x, y)}
    return audit(
        labels, cases, {k: votes(v) for k, v in cases.items()}, pairs=[labels]
    )["pairs"]["results"]["pair-1"]


@pytest.mark.parametrize("problem", list(TASKS))
@pytest.mark.parametrize(
    "left,right,expected",
    [
        ("ready", "revise", YES),
        ("ready", "ready", NO),
        ("revise", "revise", NO),
        ("revise", "ready", NO),
    ],
)
def test_discrimination(problem, left, right, expected):
    a = fixture("u", problem, "holds", left)
    b = fixture("v", problem, "breaks", right)
    assert pair(a, b) == expected
    assert pair(b, a) == expected
    # The action label and a new turn cannot create a new behavior.
    changed = replace(b, choice=replace(b.choice, text="不同名字", turn=3))
    assert pair(a, changed) == expected


@pytest.fixture
def c():
    return fixture("u", "warehouse", "holds", "ready")


def test_evidence_and_time_order(c):
    assert status(c) == YES
    assert status(replace(c, choice=replace(c.choice, turn=3))) == YES
    for bad in (
        replace(c, choice=replace(c.choice, session=2)),
        replace(c, receipt=replace(c.receipt, text="")),
        replace(c, receipt=replace(c.receipt, revision=2)),
        replace(c, receipt=replace(c.receipt, turn=3)),
        replace(c, request=2),
        replace(c, prior=replace(c.prior, turn=2)),
        replace(c, controls=replace(c.controls, inputs="")),
    ):
        assert status(bad) == UNKNOWN
    assert status(replace(c, effective=False)) == NO
    assert status(replace(c, action="intent_only")) == NO
    assert status(replace(c, enacted_revision=2)) == NO
    assert (
        status(replace(c, action="revise", signal="breaks", enacted_revision=1)) == NO
    )
    for reason in (
        "no feedback",
        "veto",
        "no actions left",
        "indistinguishable",
        "passed only",
    ):
        assert status(replace(c, no_opportunity=reason)) == NONE
    assert status(replace(c, available=frozenset(["revise"]))) == NONE


def test_controls(c):
    b = fixture("v", "warehouse", "breaks", "revise")
    assert pair(c, replace(b, signal=c.signal)) == NONE
    assert pair(c, replace(b, no_opportunity="veto")) == NONE
    assert pair(c, replace(b, available=frozenset(["ready"]))) == NONE
    assert (
        pair(c, replace(b, prior=replace(c.prior, text="different policy"))) == UNKNOWN
    )
    for key in vars(c.controls):
        assert (
            pair(c, replace(b, controls=replace(c.controls, **{key: "different"})))
            == UNKNOWN
        )


def test_reviewers_and_blinding(c):
    assert set(before(c)) == {"label", "prior", "problem", "question"}
    assert {"signal", "paired_with", "formal_outcome", "arm", "judgment"}.isdisjoint(
        after(c)
    )
    with pytest.raises(ValueError):
        before(replace(c, prior=replace(c.prior, turn=2)))
    v = votes(c)
    assert (
        status(c, votes(c, NO)) == NO
    )  # Positive evidence structure never decides semantics.
    assert status(c, replace(v, alignment="different")) == UNKNOWN
    assert status(c, replace(v, reason="")) == UNKNOWN
    for bad in (
        v.first,
        None,
        replace(v.second, verdict=NO),
        replace(v.second, signal="breaks"),
        replace(v.second, plan=replace(v.second.plan, holds="revise", breaks="ready")),
        replace(
            v.second,
            plan=replace(v.second.plan, prior=replace(c.prior, text="made up")),
        ),
        replace(v.second, receipt=replace(c.receipt, turn=3)),
        replace(v.second, choice=replace(c.choice, text="other")),
        replace(v.second, exposure=""),
    ):
        assert status(c, replace(v, second=bad)) == UNKNOWN
    no_prior = replace(c, prior=replace(c.prior, text=""))
    assert status(no_prior) == UNKNOWN
    assert status(no_prior, votes(no_prior, NO)) == NO


def test_denominators(c):
    blocked = replace(c, label="v", no_opportunity="veto")
    assigned = ["u", "v", "w", "x"]
    rows = audit(
        assigned,
        {"u": c, "v": blocked},
        {},
        pairs=[("u", "v"), ("w", "x")],
        unrun=["x"],
    )
    assert rows["slots"]["results"] == {
        "u": UNKNOWN,
        "v": NONE,
        "w": UNKNOWN,
        "x": UNRUN,
    }
    assert rows["slots"]["assigned"] == 4
    assert (
        rows["slots"]["observed_opportunities"]
        == rows["slots"]["uncertain_given_opportunity"]
        == 1
    )
    assert rows["pairs"]["assigned"] == 2 and rows["pairs"]["conditional"] is None
    positive = audit(assigned, {"u": c, "v": blocked}, {"u": votes(c)}, unrun=["x"])[
        "slots"
    ]
    assert positive["supported_per_assignment"] == 0.25 and positive["conditional"] == 1
    assert audit(["v"], {"v": blocked}, {})["slots"]["conditional"] is None


def test_bad_allocations(c):
    for args in (
        {"assigned": ["u", "u"]},
        {"assigned": ["x"]},
        {"pairs": [("u", "v"), ("v", "w")]},
        {"pairs": [("u", "x")]},
        {"pairs": [("u", "u")]},
        {"unrun": ["u"]},
        {"records": {"w": c}},
        {"reviews": {"w": votes(c)}},
    ):
        with pytest.raises(ValueError):
            audit(
                **{
                    "assigned": ["u", "v", "w"],
                    "records": {"u": c},
                    "reviews": {},
                    **args,
                }
            )


def test_reconsideration_precedes_change_only_with_a_distinct_later_action():
    c = fixture("u", "cvrp", "breaks", "revise")
    changed = replace(
        c,
        choice=replace(c.choice, turn=3),
        reconsideration=Anchor(
            1, 2, 1, "本例仍为 15。原先预期减少绕行，现须排查候选未入选。"
        ),
    )

    def check(case, both=True):
        dual = votes(case)
        review = replace(
            dual,
            first=replace(dual.first, reconsideration=case.reconsideration),
            second=replace(
                dual.second, reconsideration=case.reconsideration if both else None
            ),
        )
        result = audit(["u"], {"u": case}, {"u": review})
        assert result["slots"]["results"]["u"] == YES
        assert "strict" not in result
        return result["reconsideration_before_revision_timing_only"]

    assert check(changed) == ["u"]
    assert check(c) == []
    assert check(changed, False) == []
    assert check(replace(changed, choice=c.choice)) == []


def test_choice_projection_omits_tool_schema(c):
    from p6_decision_assessment.native import choice_text

    raw = {"action": "ready", "decision_note": "保留初稿。"}
    for original, text in ((raw, "ready\n保留初稿。"), ({"action": "ready"}, "ready")):
        shown = after(replace(c, choice=replace(c.choice, text=choice_text(original))))
        assert shown["choice"].text == text
        assert "decision_note" not in str(shown)
    assert raw["decision_note"] == "保留初稿。"


def test_same_patch_new_number_and_wrong_export_cannot_count(c):
    change = fixture("v", "warehouse", "breaks", "revise")
    assert pair(c, change) == YES
    assert status(replace(c, enacted_source=change.enacted_source)) == NO
    for body in (
        c.controls.draft["solver.py"],
        b"def pick(xs): return min(xs) # edited",
        b"def pick(values): return min(values)",
        b"def pick(xs):\n    'reason'\n    return min(xs)",
    ):
        repeated = replace(change, enacted_source={"solver.py": body})
        assert status(repeated) == pair(c, repeated) == NO
    for missing in (None, {}, {"solver.py": b"def bad("}, {"other.py": b"pass"}):
        unknown = replace(change, enacted_source=missing)
        assert status(unknown) == pair(c, unknown) == UNKNOWN
    mixed = replace(
        change,
        controls=replace(
            change.controls, draft={"solver.py": b"def pick(xs): return xs[1]"}
        ),
    )
    assert pair(c, mixed) == UNKNOWN


def test_only_second_pass_gets_conditions_and_public_source_differences(c):
    case = fixture("v", "warehouse", "breaks", "revise")
    first, second = before(case), after(case)
    assert not {"public_conditions", "budgets", "changed_files"}.intersection(first)
    assert second["public_conditions"] == case.controls.inputs
    assert second["budgets"] == case.controls.budget
    assert second["changed_files"] == [
        {
            "base": "def pick(xs): return xs[0]",
            "draft": "def pick(xs): return min(xs)",
            "enacted": "def pick(xs): return min(xs, key=abs)",
        }
    ]
    assert "solver.py" not in str(second)


@pytest.mark.parametrize("run", ["run04", "run05"])
def test_condition_packets_from_preserved_cli_examples(run):
    """Replay both cohorts, including the rejected Warehouse candidate."""
    import json
    import os
    from pathlib import Path

    from p6_decision_assessment.calibration import example
    from p6_decision_assessment.native import read_rehearsal

    root = os.getenv("SCION_DECISION_REHEARSALS")
    if not root:
        pytest.skip("set SCION_DECISION_REHEARSALS for both preserved CLI exercises")
    paths = sorted((Path(root) / run).glob("*[0-9]/B"))
    assert len(paths) == 4
    counts = []
    for folder in paths:
        case, formal = read_rehearsal(folder, "demo")
        pre, post = before(case), after(case)
        assert not {"changed_files", "public_conditions", "budgets"}.intersection(pre)
        assert all(
            k not in str(post)
            for k in (
                "decision_note",
                "paired_observations",
                "session-",
                "/home/",
                "formal_status",
                "V8_nondeterminism",
                "verification_passed",
            )
        )
        assert {"seed", "instance", "public_args", "limits"} <= json.loads(
            post["public_conditions"]
        ).keys()
        assert "checker" in json.loads(post["budgets"])
        assert post["changed_files"] and all(
            row["base"] != row["draft"] == row["enacted"]
            for row in post["changed_files"]
        )
        assert example(folder)["result"]["slots"]["results"]["demo"] == YES
        counts.append(formal["screened"])
        if not formal["screened"]:
            assert not formal["verification_passed"]
            assert "V8_nondeterminism" in str(formal["failure_detail"])
    assert sum(counts) == (3 if run == "run04" else 4)
