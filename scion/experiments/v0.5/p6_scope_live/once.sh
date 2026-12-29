#!/bin/bash
# Caller runs in the repository root. Neither a health probe nor a slot can be resumed.
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
E=scion/experiments/v0.5
N=$E/p6_scope_live
W=/home/clawd/research/scion-experiments/v05-p6-scope-stage-20261229
L=/home/clawd/research/scion-experiments/v05-p6-scope-sol62-20261229
test -f "$W/frozen/preparation.json"
test ! -e "$L/operator"
set -C
trap 'echo $? > "$W/exit.code"' EXIT
rc=0
bash "$N/driver.sh" --run >"$W/live.log" 2>&1 || rc=$?
if test -f "$L/operator/execution/batch-terminal.json"; then
    PYTHONPATH="$N:$E/p6_choice_factorial:$E/p6_inquiry_live:$E/p6_transfer_live:$E/p6_transfer_pilot:$E/p7_research_custody:$E/p6_loop_live:$E:scion:." \
        /home/clawd/miniconda3/envs/claw/bin/python -B "$N/scope_close.py" --initial >"$W/close.log" 2>&1
fi
exit "$rc"
