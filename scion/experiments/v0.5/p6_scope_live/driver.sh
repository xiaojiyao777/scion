#!/bin/bash
# Use the dedicated interpreter, with no inherited proxy or account overrides.
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
base="$PWD/scion/experiments/v0.5"
study="$base/p6_scope_live"
case "${1-}" in
    --run|--prepare) test "$#" -eq 1 ;;
    --rehearse) test "$#" -eq 2 ;;
    *) echo "expected --prepare, --run or --rehearse NAME" >&2; exit 2 ;;
esac
exec env -i PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    PYTHONPATH="$study:$base/p6_choice_factorial:$base/p6_inquiry_live:$base/p6_transfer_live:$base/p6_transfer_pilot:$base/p7_research_custody:$base/p6_loop_live:$base:$PWD/scion:$PWD" \
    /home/clawd/miniconda3/envs/claw/bin/python -B "$study/scope_batch.py" "$@"
