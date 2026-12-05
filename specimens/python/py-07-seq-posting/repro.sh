#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PYTHONDONTWRITEBYTECODE=1
REPRODUCED=0

# PY07-D01 replay_acceptance: apply_posting(5, 5, 1000, 100) accepts a replay at the
# boundary (posting_seq == last_seq) and double-applies the amount.
out=$(python3 -c '
import posting_seq
r = posting_seq.apply_posting(5, 5, 1000, 100)
print(r["accepted"], r["balance"])
')
if [[ "$out" == "True 1100" ]]; then
    echo "[REPRODUCED] PY07-D01 replay_acceptance: boundary replay accepted, balance double-applied ($out)"
    REPRODUCED=$((REPRODUCED + 1))
else
    echo "[NOT REPRODUCED] PY07-D01 replay_acceptance: $out"
fi

expected=$(python3 -c 'import json; print(len(json.load(open("DEFECTS.json"))["defects"]))')
echo "repro.sh: $REPRODUCED/$expected defects reproduced"
[[ "$REPRODUCED" == "$expected" ]]
