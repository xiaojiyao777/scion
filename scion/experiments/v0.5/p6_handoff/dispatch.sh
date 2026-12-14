#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
export PYTHONDONTWRITEBYTECODE=1
root=/home/clawd/research/scion-experiments/v05-p6-handoff-sol62-20261214
export PYTHONPATH="$root/source/scion:$root/source:$PWD/scion:$PWD"
D=scion/experiments/v0.5/p6_handoff
PY=/home/clawd/miniconda3/envs/claw/bin/python
test "${1:-}" = "--run"
"$PY" "$D/dispatch.py" audit
"$PY" "$D/dispatch.py" run
