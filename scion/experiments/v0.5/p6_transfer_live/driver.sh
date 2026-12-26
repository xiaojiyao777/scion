#!/bin/bash
# Use the recorded Python and do not inherit proxy or account overrides.
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
base="$PWD/scion/experiments/v0.5"
live="$base/p6_transfer_live"
case "${1-}" in
    --run) entry=launch ;;
    --status) entry=status; shift ;;
    --rehearse) entry=rehearse; shift ;;
    *) echo "expected --run, --status or --rehearse NAME" >&2; exit 2 ;;
esac
exec env -i PATH=/usr/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    PYTHONPATH="$live:$base/p6_transfer_pilot:$base/p7_research_custody:$PWD/scion:$PWD" \
    /home/clawd/miniconda3/envs/claw/bin/python -B "$live/$entry.py" "$@"
