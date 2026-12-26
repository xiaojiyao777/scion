"""Operator limits fixed before the first probe."""

import os

GIB = 2**30
MODEL = "gpt-6.2-sol"
SLOTS = 12
BUDGET = {
    "physical_calls": 144,
    "outer_wall_seconds": 3600,
    "formal_evaluated_rounds": 1,
    "public_wall_seconds": 900,
    "public_cpu_seconds": 600,
    "public_storage_bytes": GIB,
    "public_subject_runs": 48,
    "public_analysis_runs": 48,
    "public_checker_runs": 48,
}
CEILING = {k: v * SLOTS for k, v in BUDGET.items()}
RULES = {
    "min_free_bytes": 8 * GIB,
    "prelaunch_free_bytes": 14 * GIB,
    "per_slot_reserve_bytes": 3 * GIB // 2,
    "min_free_inodes": 100_000,
    "additional_health_dispatches": 1,
    "total_generation_ceiling": CEILING["physical_calls"] + 1,
    "p7_nominations": 0,
    "independent_confirmations": 0,
}
ENVELOPE = {
    "provider_call_cap": BUDGET["physical_calls"],
    "outer_hardwall_sec": BUDGET["outer_wall_seconds"],
    "stop_on_proxy_unavailable": True,
}


def storage_stop(path, phase):
    floor = {
        "prelaunch": RULES["prelaunch_free_bytes"],
        "slot": RULES["min_free_bytes"] + RULES["per_slot_reserve_bytes"],
        "running": RULES["min_free_bytes"],
    }[phase]
    try:
        st = os.statvfs(path)
    except OSError:
        return "storage_unavailable"
    if st.f_favail < RULES["min_free_inodes"]:
        return "inode_floor"
    if st.f_bavail * st.f_frsize < floor:
        return "storage_floor"
    return None


def check_argv(argv):
    from tools.p6_shared_proxy import STOP_FLAG, guarded_options

    if (
        not isinstance(argv, list)
        or not all(type(a) is str and a for a in argv)
        or argv[-2:] != ["--isolate-formal", STOP_FLAG]
        or argv.count("--isolate-formal") != 1
    ):
        raise ValueError("missing isolation or proxy stop")
    opts = guarded_options(argv[:-2] + [STOP_FLAG])
    expected = {
        "--run-intent": "investigation",
        "--formal-stage-limit": str(BUDGET["formal_evaluated_rounds"]),
        "--provider-call-cap": str(BUDGET["physical_calls"]),
        "--outer-hardwall-sec": str(BUDGET["outer_wall_seconds"]),
        "--time-limit-sec": "5",
    }
    if any(opts.get(k) != v for k, v in expected.items()) or "--rounds" in opts:
        raise ValueError("wrong investigation limits")
    return opts


def _matches(actual, expected):
    return isinstance(actual, dict) and all(
        type(actual.get(k)) is type(v) and actual[k] == v for k, v in expected.items()
    )


def check_plan(plan):
    """Check every resource declaration before the probe. Allocation is checked separately."""
    policy = {
        "requested": MODEL,
        "reasoning": "high",
        "endpoint": "http://127.0.0.1:8080",
        "sdk_retries": 0,
        "scion_redispatch": 0,
    }
    rows = plan.get("sequential_runs", [])
    if (
        not _matches(plan.get("model_policy"), policy)
        or len(rows) != SLOTS
        or not _matches(plan.get("ceiling"), CEILING)
        or plan["ceiling"] != CEILING
        or not _matches(plan.get("rules"), RULES)
        or plan["rules"] != RULES
    ):
        raise ValueError("unexpected policy, slot count or ceiling")
    env = {
        "SCION_MODEL": MODEL,
        "SCION_BASE_URL": policy["endpoint"],
        "SCION_REASONING_EFFORT": policy["reasoning"],
    }
    refs, paths = set(), set()
    for seq, row in enumerate(rows, 1):
        opts = check_argv(row.get("argv"))
        ref, path = row.get("run_ref"), opts.get("--campaign-dir")
        if (
            not _matches(row, {"sequence": seq})
            or not _matches(row.get("budget"), BUDGET)
            or row["budget"] != BUDGET
            or not _matches(row.get("environment"), env)
            or "SCION_API_KEY" in row["environment"]
            or ref != f"slot-{seq:02}"
            or ref in refs
            or not path
            or path in paths
            or path != row.get("campaign_dir")
        ):
            raise ValueError(f"invalid limits or campaign at slot {seq}")
        refs.add(ref)
        paths.add(path)
