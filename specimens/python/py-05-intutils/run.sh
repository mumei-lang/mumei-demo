#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1

echo "== clamp_int examples =="
python3 - <<'PY'
import intutils

for x, lo, hi in [(5, 0, 10), (-3, 0, 10), (15, 0, 10), (7, 2, 8)]:
    print(f"clamp_int({x}, {lo}, {hi}) = {intutils.clamp_int(x, lo, hi)}")
PY
echo "run.sh: done"
