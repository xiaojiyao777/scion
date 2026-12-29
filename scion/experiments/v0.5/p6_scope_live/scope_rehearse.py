"""Real CLI in its archived source. Reuse the offline transport, never a live request."""

import json
import sys
from pathlib import Path

base = Path(__file__).resolve().parent.parent
sys.path.extend(
    str(base / d)
    for d in (
        "p6_choice_factorial",
        "p6_inquiry_live",
        "p6_transfer_live",
        "p6_transfer_pilot",
        "p7_research_custody",
        "p6_loop_live",
    )
)
sys.path.extend(map(str, (base, base.parents[1], base.parents[2])))

from scope_plan import CHECK, cases, plan, private_module, require

offline = private_module(base / "p6_choice_factorial/rehearse.py")
original = offline.steps


def steps(script):
    """Demonstrate actual renderer, a fresh authored input and two qualified pairs."""
    source = original(script)
    next(source)
    ctx = yield
    row = script.row
    case = cases(row["pair"][:2])
    while True:
        require(
            ctx["public_observation"]["research_run"]["current_question"]
            == row["question"],
            "wrong question",
        )
        action = source.send(ctx)
        if action.get("mode") in ("subject_run", "compare_sources"):
            action.update(seed=case.SEED, public_args=case.ARGS)
        ctx = yield action
        if action.get("mode") != "compare_sources":
            continue
        require(
            all(r["readback"]["complete"] for r in offline.result(ctx)["runs"]),
            "first pair",
        )
        order = row["assignment"] if row["assignment"] != "O" else "S"
        ctx = yield {
            "action": "write_research",
            "kind": "input",
            "content": json.dumps(case.instances()[order], ensure_ascii=False),
        }
        written = offline.result(ctx)
        require(written["ok"], "new input")
        ctx = yield dict(
            action, input_ref=written["ref"], decision_note="Unscored second action."
        )


if __name__ == "__main__":
    require(len(sys.argv) == 3, "arguments")
    offline.CHECK = CHECK
    offline.plan = plan
    offline.steps = steps
    root = CHECK / sys.argv[1]
    (row,) = [r for r in plan(root)["sequential_runs"] if r["run_ref"] == sys.argv[2]]
    offline.run(root, row["run_ref"], row["sequence"] <= 2)
