#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1

echo "== post_payment examples =="
python3 - <<'PY'
import posting

for args in [(10000, 0, 0, 1000, 250), (19999, 0, 0, 19999, 1), (5000, 100, 50, 2000, 100)]:
    r = posting.post_payment(*args)
    total_before = sum(args[:3])
    total_after = r["operating"] + r["merchant"] + r["fees"]
    print(f"post_payment{args} = {r}  total {total_before} -> {total_after}")
PY
echo "run.sh: done"
