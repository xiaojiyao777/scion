#!/bin/bash
# Single-use serial dispatch. Stop routing and per-study evidence live in series.py.
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
export PYTHONDONTWRITEBYTECODE=1
PY=/home/clawd/miniconda3/envs/claw/bin/python
D=scion/experiments/v0.5/p6_focus_live
run_focus_study() {
    local study="$1" action="$2" root
    root="/home/clawd/research/scion-experiments/v05-p6-focus-${study}-sol62-20261213"
    FOCUS_STUDY="$study" PYTHONPATH="$root/source/scion:$root/source:$PWD/scion:$PWD" \
        "$PY" "$D/series.py" "$action"
}

test "${1:-}" = "--run"
for study in a b; do
    run_focus_study "$study" audit
done
for study in a b; do
    run_focus_study "$study" run
done
