#!/bin/bash
# One explicit invocation. The study never resumes a terminal allocation.
set -euo pipefail
umask 077
test "$#" = 1 && test "$1" = "--run" || exit 64
cd "$(dirname "$0")/../../../.."
root=/home/clawd/research/scion-experiments/v05-p6-loop-sol62-20261226
exe="$root/operator/execution"
dir=scion/experiments/v0.5/p6_loop_live
py=/home/clawd/miniconda3/envs/claw/bin/python
export PYTHONPATH="$root/source/scion:$root/source:$PWD/scion:$PWD" PYTHONDONTWRITEBYTECODE=1
test ! -e "$exe" && test ! -e "$root/runs" || exit 65
"$py" -B "$dir/launch_loop.py" audit
"$py" -B "$dir/launch_loop.py" run
test -f "$exe/batch-terminal.json" && test ! -e "$exe/active-slot.json" || exit 66
# No generation here. Unresolved post-run checks are kept separate from native dispositions.
status=0
"$py" -B "$dir/loop_checks.py" after >"$root/operator/exposure-after.log" 2>&1 || status=$?
printf '%s\n' "$status" >"$root/operator/exposure-after.exit"
first="$root/private/review/initial.json"
test ! -e "$first" && test ! -e "$first.pending" || exit 67
"$py" -B "$dir/packet_loop.py" "$root" >"$first.pending"
mv -n -- "$first.pending" "$first"
printf 'initial packet ready\n'
exit "$status"
