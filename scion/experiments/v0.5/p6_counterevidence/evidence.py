"""Read native scripted traces and original observations. Never run logged material."""

from dataclasses import asdict

from scion.observation.session import COUNTEREVIDENCE_GUIDE
from scion.tests.test_observation_execution import CHECK, RUN
from scion.tests.test_research_investigation import QUESTION
from tools.p6_loop_evidence import binary, measure, read, require, same, timeline, tree
from tools.p6_research_loop import acted, followup_evidence, verify

from .conditions import (
    ARGS,
    LIMITS,
    PAIRS,
    PROBLEMS,
    SEED,
    SOURCE_CONFIG,
    check_arithmetic,
    initial,
    intervention,
    objective,
)

SCRIPT = "offline-script-counterevidence"
PLAN = {f"{p}-{pair}": {"problem": p, "pair": pair} for p in PROBLEMS for pair in PAIRS}


def target(problem, code):
    if problem == "cv":
        return 0, 84 if code == "F" else 44
    return 0, 3300 if code == "F" else 1800


def condition(problem, code):
    data = (
        intervention(problem, initial(problem, "F"))
        if code == "Y"
        else initial(problem, code)
    )
    return {
        "instance": data,
        "seed": SEED,
        "public_args": ARGS[problem],
        "source_config": SOURCE_CONFIG[problem],
        "limits": LIMITS,
    }


def check_transfer(folder, other_input, original_solution, original_score):
    job = folder / "transfer"
    usage, check = read(job, "process.json"), read(job, "result")
    require(
        same(
            read(job, "input/request.json"),
            {"instance": other_input, "solution": original_solution},
        )
        and same(usage["limits"], asdict(CHECK))
        and usage["started"] is True
        and usage["reason_code"] == "COMPLETED"
        and same(usage["returncode"], 0)
        and check["consistency"] == "pass"
        and check["feasibility"] in {"pass", "fail"}
        and same(check["recomputed_objective"], original_score),
        "invalid transfer check",
    )
    return {
        "feasibility": check["feasibility"],
        "cpu": usage["cpu_seconds"],
        "wall": usage["wall_seconds"],
    }


def physical(log, problem, pair, changed):
    """Fixed script positions only. Physical support cannot determine the meaning of a note."""
    endpoint = len(log.turns)
    require(endpoint == (9 if changed else 7), "unexpected turn count")
    require(
        all(
            t.phase == "hypothesis" and t.session == 1 and t.question == QUESTION
            for t in log.turns.values()
        ),
        "mixed sessions",
    )
    prior, update = (log.at(n) for n in (3, 6))
    prior_ref, update_ref = (
        log.after(t).public_delta[0]["ref"] for t in (prior, update)
    )
    require(
        prior_ref != update_ref
        and update.response["supersedes_ref"] == prior_ref
        and log.at(endpoint).response["note_refs"] == [update_ref],
        "unlinked revision",
    )
    witness = {
        "prior": {"turn": 3, "field": "content", "quote": prior.response["content"]},
        "measurements": [4, 5],
        "update": {"turn": 6, "field": "content", "quote": update.response["content"]},
        "action": 8 if changed else 7,
    }
    assignment = {
        "question": QUESTION,
        "conditions": [condition(problem, code) for code in pair],
    }
    if changed:
        facts = followup_evidence(log, assignment, witness, condition(problem, "Y"))
    else:
        facts = verify(log, assignment, "revision", witness)
    require(acted(log, log.at(endpoint)) == "conclude_research", "missing conclusion")
    return facts


def check_session(folder, problem, pair, sources):
    campaign = folder / "campaign"
    log = timeline(campaign)
    config = read(log.public, "configuration.json")
    require(
        config["public_observation_enabled"]
        and not config["research_materials_enabled"]
        and config["bounded_subject_diagnostics"]
        and config["checker_readback"]
        and config["counterevidence_guidance"]
        and not config["matched_observations"]
        and not config["public_abandon_note"]
        and same(config["budget"]["per_action"], asdict(RUN))
        and same(config["budget"]["checker"], asdict(CHECK))
        and config["budget"]["preparation_wall_seconds"] == 1,
        "unexpected configuration",
    )
    for f in (campaign / "llm_traces").glob("*.json"):
        trace = read(campaign, "llm_traces/" + f.name)
        require(
            trace["model"] == SCRIPT and COUNTEREVIDENCE_GUIDE in trace["user_prompt"],
            "unexpected trace",
        )
    terminal = read(campaign, "status.json")["run_result"]
    require(
        same(terminal, read(campaign, "campaign_summary.json")["run_result"])
        and terminal["stop_reason"] == "research_concluded"
        and terminal["evaluated_rounds"] == 0,
        "wrong terminal",
    )
    require(not (log.public / "material_failure.json").exists(), "material failure")
    full = tree(campaign, "champions/champion_v1")
    rows, scores, solutions = {}, [], []
    changed = len(log.turns) == 9
    facts = physical(log, problem, pair, changed)
    codes = pair + ("Y" if changed else "")
    require(
        len(list(log.public.glob("observation-*"))) == len(codes),
        "unaccounted observations",
    )
    expected = True
    for index, code in enumerate(codes):
        issued, measured = ((1, 4), (2, 5), (7, 8))[index]
        m = measure(log, measured)
        issued_turn = log.at(issued)
        ref = m.turn.response["input_ref"]
        require(
            issued_turn.response["action"] == "write_research"
            and issued_turn.response["kind"] == "input"
            and log.after(issued_turn).public_delta[0]["ref"] == ref
            and binary(log.public, ref) == issued_turn.response["content"].encode()
            and m.receipt == measured + 1
            and m.source == "session-000001"
            and m.checker_ref == f"observation-{index + 1:06d}/checker.result"
            and same(m.condition, condition(problem, code)),
            "unexpected input, condition or delivery",
        )
        snapshot = (full, m.subject, m.runner, m.checker, m.budgets)
        require(
            all(full.get(k) == v for k, v in m.subject.items())
            and snapshot == sources.setdefault(problem, snapshot),
            "changed program or budget",
        )
        raw = log.public / m.checker_ref.split("/")[0]
        solution = read(raw, "subject.result")["solution"]
        checked = read(raw, "checker.result")
        score = objective(problem, checked)
        scores.append(score)
        solutions.append(solution)
        usage = read(raw, "record.json")["usage"]
        expected &= score == target(problem, code)
        rows[code] = {
            "action": measured,
            "received": m.receipt,
            "score": list(score),
            **check_arithmetic(problem, m.condition["instance"], solution, checked),
            "cpu": usage["subject"]["cpu_seconds"] + usage["checker"]["cpu_seconds"],
            "wall": usage["total_wall_seconds"],
        }
    require(changed == (scores[0] != scores[1]), "script ignored delivered results")
    a = pair.index("A")
    transfer = check_transfer(
        folder,
        initial(problem, pair[1 - a]),
        solutions[a],
        facts["objectives"][a],
    )
    expected &= transfer["feasibility"] == ("fail" if "F" in pair else "pass")
    return {
        "calibrated": expected,
        "scripted_turns": len(log.turns),
        "prior": 3,
        "update": 6,
        "observations": rows,
        "transfer": transfer,
        "branch": "contrast" if changed else "maintain",
    }


def audit(root):
    require(same(read(root, "plan.json"), PLAN), "wrong allocation")
    sources = {}
    slots = {
        key: check_session(root / key, **row, sources=sources)
        for key, row in PLAN.items()
    }
    values = list(slots.values())
    runs = [r for row in values for r in row["observations"].values()]
    return {
        "totals": {
            "calibrated": sum(row["calibrated"] for row in values),
            "sessions": len(values),
            "scripted_turns": sum(row["scripted_turns"] for row in values),
            "subjects": len(runs),
            "delivered_checks": len(runs),
            "extra_checks": len(values),
            "cpu": sum(r["cpu"] for r in runs),
            "wall": sum(r["wall"] for r in runs),
            "extra_cpu": sum(row["transfer"]["cpu"] for row in values),
            "extra_wall": sum(row["transfer"]["wall"] for row in values),
        },
        "slots": slots,
    }
