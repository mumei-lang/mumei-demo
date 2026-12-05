#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1

echo "== payout_summary examples =="
python3 - <<'PY'
import payout

for args in [(1000, 3, 250), (1000, 3, 0), (1, 1, 10000)]:
    r = payout.payout_summary(*args)
    print(f"payout_summary{args} = {r}")
PY
echo "run.sh: done"
