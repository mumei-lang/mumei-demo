#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

NODE_FLAGS=""
if ! node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>23||(a===23&&b>=6)?0:1)'; then
  NODE_FLAGS="--experimental-strip-types --no-warnings"
fi

echo "== applyDiscount examples =="
for args in "1000 10" "1000 100" "1000 150" "1000 -1"; do
  echo -n "applyDiscount($args) = "
  node $NODE_FLAGS discount.ts $args
done
echo "run.sh: done"
