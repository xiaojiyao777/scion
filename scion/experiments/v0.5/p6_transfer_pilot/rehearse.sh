#!/bin/bash
# Fresh rehearsal only. No user credentials or network provider.
set -eu
umask 077
name="${1:?supply a fresh rehearsal directory name}"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here"/../../../.. && pwd)
check=/home/clawd/research/scion-experiments/v05-p6-transfer-pilot-check-20261226
python=/home/clawd/miniconda3/envs/claw/bin/python
mkdir -p "$check"
env -i PATH=/usr/bin:/bin PYTHONPATH="$repo/scion:$repo" "$python" -B "$here/pilot_plan.py" "$name"
cd "$check/$name/source"
exec env -i PATH=/usr/bin:/bin PYTHONPATH="$PWD/scion:$PWD:$repo/scion:$repo" "$python" -B "$here/rehearse_cli.py" "$@"
