#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1
REPRODUCED=0

# PY06-D01 uncredited_fee: post_payment(19999, 0, 0, 19999, 1) destroys the fee of 1 cent
# total before = 19999; correct total after = 19999; defective total after = 19998
total_after=$(python3 -c '
import posting
r = posting.post_payment(19999, 0, 0, 19999, 1)
print(r["operating"] + r["merchant"] + r["fees"])
')
if [[ "$total_after" == "19998" ]]; then
    echo "[REPRODUCED] PY06-D01 uncredited_fee: total after=$total_after where conservation requires 19999"
    REPRODUCED=$((REPRODUCED + 1))
else
    echo "[NOT REPRODUCED] PY06-D01 uncredited_fee: total after=$total_after"
fi

expected=$(python3 -c 'import json; print(len(json.load(open("DEFECTS.json"))["defects"]))')
echo "repro.sh: $REPRODUCED/$expected defects reproduced"
[[ "$REPRODUCED" == "$expected" ]]
