#!/bin/bash
for spec in specimens/python/py-01-expense-tracker specimens/rust/rs-01-bank-core specimens/solidity/sol-01-token-vault specimens/solidity/sol-02-auction specimens/solidity/sol-03-staking-rewards; do
  name=$(basename "$spec")
  if grep -q "^$name ok" /tmp/lanec-status.txt; then echo "$name already-ok" >> /tmp/lanec-status.txt; continue; fi
  echo "$name mopup-start" >> /tmp/lanec-status.txt
  bash /tmp/runspec.sh "$spec"
done
echo "MOPUP-DONE" >> /tmp/lanec-status.txt
