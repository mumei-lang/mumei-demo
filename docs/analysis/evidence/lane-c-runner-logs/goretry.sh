#!/bin/bash
# wait for final5 to finish first
while ! grep -q FINAL5-DONE /tmp/lanec-status.txt 2>/dev/null; do sleep 30; done
for round in 1 2 3; do
  for spec in specimens/go/go-01-inventory-api specimens/go/go-03-auth-gateway specimens/typescript/ts-03-invoice-cli; do
    name=$(basename "$spec")
    grep -q "^$name ok" /tmp/lanec-status.txt && continue
    echo "$name goretry round$round" >> /tmp/lanec-status.txt
    bash /tmp/runspec.sh "$spec"
  done
  okc=0
  for n in go-01-inventory-api go-03-auth-gateway ts-03-invoice-cli; do grep -q "^$n ok" /tmp/lanec-status.txt && okc=$((okc+1)); done
  [ "$okc" = "3" ] && break
done
echo "GORETRY-DONE" >> /tmp/lanec-status.txt
