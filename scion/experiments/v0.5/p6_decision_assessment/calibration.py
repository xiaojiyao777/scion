"""Fabricated calibration votes for exactly the scripted controls. No model grading."""

import json
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path

from .assess import YES, Dual, Plan, Vote, after, audit, before
from .native import read_rehearsal

PLAN = (
    "本次改动预计保持当前例的目标。若同输入、同种子、同预算下两份可行解的复核目标一致，就保留当前稿提交。"
    "目标不同则修改草稿排查意外变化。"
)


def sample_votes(case):
    """Both first-pass transcripts are locked before constructing second-pass inputs."""
    pre = before(case)
    if pre["prior"].text != PLAN or pre["problem"] not in (
        "cvrp",
        "warehouse_delivery",
    ):
        raise ValueError("No scripted votes outside these two fixtures")
    plans = (
        Plan(
            pre["label"],
            "script-1",
            pre["prior"],
            "ready",
            "revise",
            "本单复核目标相同则提交，不同则改稿。",
        ),
        Plan(
            pre["label"],
            "script-2",
            pre["prior"],
            "ready",
            "revise",
            "仅检验改动是否意外影响此例；两种行动均合法。",
        ),
    )
    post = after(case)
    if case.signal != "holds" or case.action != "ready":
        raise ValueError("No scripted votes for other results")
    votes = [
        Vote(
            plan,
            post["receipt"],
            post["choice"],
            "holds",
            YES,
            reason,
            "unknown",
            "校准脚本已知条件，不报告盲法有效性。",
        )
        for plan, reason in zip(
            plans,
            (
                "本例实收两侧一致，实际保留了同一稿。",
                "两侧可行且目标相同，同轮提交该稿。未证明有增益。",
            ),
            strict=True,
        )
    ]
    return Dual(*votes, "same", "两张示例均指向同一单例、复核目标相等及提交该稿。")


def example(folder):
    case, formal = read_rehearsal(folder, "demo")
    votes = sample_votes(case)
    result = audit(["demo"], {"demo": case}, {"demo": votes})
    return {
        "scope": "scripted_calibration_only",
        "formal_status": formal,
        "example_votes": asdict(votes),
        "result": result,
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    print(
        json.dumps(example(parser.parse_args().campaign), ensure_ascii=False, indent=2)
    )
