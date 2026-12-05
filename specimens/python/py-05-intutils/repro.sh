#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1
REPRODUCED=0

# PY05-D01 off_by_one_upper_bound: clamp_int(15, 0, 10) must return 10 but returns 11
got=$(python3 -c 'import intutils; print(intutils.clamp_int(15, 0, 10))')
if [[ "$got" == "11" ]]; then
    echo "[REPRODUCED] PY05-D01 off_by_one_upper_bound: clamp_int(15, 0, 10)=$got (correct clamp would give 10)"
    REPRODUCED=$((REPRODUCED + 1))
else
    echo "[NOT REPRODUCED] PY05-D01 off_by_one_upper_bound: clamp_int(15, 0, 10)=$got"
fi

expected=$(python3 -c 'import json; print(len(json.load(open("DEFECTS.json"))["defects"]))')
echo "repro.sh: $REPRODUCED/$expected defects reproduced"
[[ "$REPRODUCED" == "$expected" ]]
