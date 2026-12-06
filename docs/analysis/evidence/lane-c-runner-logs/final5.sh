#!/bin/bash
for spec in specimens/go/go-01-inventory-api specimens/go/go-02-logscan-cli specimens/go/go-03-auth-gateway specimens/typescript/ts-03-invoice-cli specimens/typescript/ts-04-invoice-discount; do
  name=$(basename "$spec")
  grep -q "^$name ok" /tmp/lanec-status.txt && continue
  echo "$name final5-start" >> /tmp/lanec-status.txt
  bash /tmp/runspec.sh "$spec"
done
echo "FINAL5-DONE" >> /tmp/lanec-status.txt
