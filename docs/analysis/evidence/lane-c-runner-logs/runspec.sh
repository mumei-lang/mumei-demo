#!/bin/bash
# per-specimen runner with up to 3 attempts; logs per specimen
cd ~/repos/mumei-demo
export LLM_BASE_URL=https://openrouter.ai/api/v1 LLM_MODEL=openai/gpt-6-luna LLVM_SYS_170_PREFIX=/usr/lib/llvm-17 LD_LIBRARY_PATH=/opt/z3-4.14.1/lib
unset LLM_API_KEY
spec="$1"; name=$(basename "$spec")
for attempt in 1 2 3; do
  python3 scripts/run_specimen_audits.py --mumei-bin ../mumei/target/debug/mumei --with-llm --summary /tmp/lanec-throwaway-$name.md "$spec" > /tmp/lanec-$name.log 2>&1
  rc=$?
  if [ $rc -eq 0 ]; then echo "$name ok attempt$attempt" >> /tmp/lanec-status.txt; exit 0; fi
  echo "$name fail attempt$attempt rc=$rc" >> /tmp/lanec-status.txt
  sleep 20
done
echo "$name FAILED-FINAL" >> /tmp/lanec-status.txt
exit 1
