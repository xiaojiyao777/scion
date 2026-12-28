#!/bin/bash
# Clean controller, no inherited model/route credentials.
set -eu
umask 077
cd "$(dirname "$0")/../../../.."
base="$PWD/scion/experiments/v0.5"
exec env -i PATH=/usr/bin:/bin OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  PYTHONPATH="$base/p7_research_custody:$base:$PWD/scion:$PWD" \
  /home/clawd/miniconda3/envs/claw/bin/python -B -m p6_decision_pilot.carrier "$@"
