#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

NODE_FLAGS=""
if ! node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>23||(a===23&&b>=6)?0:1)'; then
  NODE_FLAGS="--experimental-strip-types --no-warnings"
fi

REPRODUCED=0

# TS04-D01 discount_over_100: applyDiscount(1000, 150) accepts percent > 100 and
# returns a negative discounted value (a reverse charge) instead of rejecting.
out=$(node $NODE_FLAGS discount.ts 1000 150)
if [[ "$out" == '{"ok":true,"value":-500}' ]]; then
    echo "[REPRODUCED] TS04-D01 discount_over_100: percent 150 accepted, negative value returned ($out)"
    REPRODUCED=$((REPRODUCED + 1))
else
    echo "[NOT REPRODUCED] TS04-D01 discount_over_100: $out"
fi

expected=$(python3 -c 'import json; print(len(json.load(open("DEFECTS.json"))["defects"]))')
echo "repro.sh: $REPRODUCED/$expected defects reproduced"
[[ "$REPRODUCED" == "$expected" ]]
