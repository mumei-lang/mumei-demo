#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1

echo "== apply_posting examples =="
python3 - <<'PY'
import posting_seq

for args in [(5, 6, 1000, 100), (5, 5, 1000, 100), (5, 3, 1000, 100)]:
    r = posting_seq.apply_posting(*args)
    print(f"apply_posting{args} = {r}")
PY
echo "run.sh: done"
