"""Independent limits for the sixteen inquiry slots. No launcher or provider."""

import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType

SLOTS = 16
GIB = 2**30
LIMITS_DIR = Path(__file__).resolve().parent.parent / "p6_transfer_pilot/limits"


def _inquiry_limits():
    """Use the tested transfer accounting with a separate set of constants.

    The accounting and settlement modules bind relative .policy imports and
    derive their limits at import time. Give them a private package path, set
    this study's limits first, then load the two readers. The ordinary limits
    package, its policy and any historical analysis importing it stay intact.
    """
    name = "_p6_inquiry_limits"
    package = ModuleType(name)
    package.__path__ = [str(LIMITS_DIR)]
    sys.modules[name] = package
    policy = import_module(name + ".policy")
    policy.SLOTS = SLOTS
    policy.BUDGET.update(physical_calls=112, outer_wall_seconds=2700)
    policy.CEILING = {k: v * SLOTS for k, v in policy.BUDGET.items()}
    policy.CEILING["outer_wall_seconds"] = 9 * 3600
    policy.RULES.update(
        prelaunch_free_bytes=12 * GIB,
        total_generation_ceiling=policy.CEILING["physical_calls"] + 1,
    )
    policy.ENVELOPE.update(
        provider_call_cap=policy.BUDGET["physical_calls"],
        outer_hardwall_sec=policy.BUDGET["outer_wall_seconds"],
    )
    return policy, import_module(name + ".settle")


policy, settle = _inquiry_limits()
BUDGET = policy.BUDGET
CEILING = policy.CEILING
RULES = policy.RULES
ENVELOPE = policy.ENVELOPE
check_argv = policy.check_argv
check_plan = policy.check_plan
storage_stop = policy.storage_stop
check_slot = settle.check_slot
tally = settle.tally
no_run = settle.no_run
probe_cost = settle._probe_cost
