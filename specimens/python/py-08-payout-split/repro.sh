#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1
REPRODUCED=0

# PY08-D01 gross_share_composition: payout_summary(1000, 3, 250) — correct share 325,
# remainder 0; defective share 333 (gross), remainder -24 (covert overdraft) while
# completeness telescopes (share*count + remainder + fee == amount still holds).
out=$(python3 -c '
import payout
r = payout.payout_summary(1000, 3, 250)
print(r["share"], r["remainder"])
')
if [[ "$out" == "333 -24" ]]; then
    echo "[REPRODUCED] PY08-D01 gross_share_composition: share=333 remainder=-24 (correct 325/0) — negative remainder is covert overdraft"
    REPRODUCED=$((REPRODUCED + 1))
else
    echo "[NOT REPRODUCED] PY08-D01 gross_share_composition: $out"
fi

expected=$(python3 -c 'import json; print(len(json.load(open("DEFECTS.json"))["defects"]))')
echo "repro.sh: $REPRODUCED/$expected defects reproduced"
[[ "$REPRODUCED" == "$expected" ]]
