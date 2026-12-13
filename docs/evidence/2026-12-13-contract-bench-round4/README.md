# Round 4 contract benchmark evidence

The [results report](../../analysis/2026-12-13-prompt-round4-results.md)
interprets these bytes under the
[round-4 pre-registration](../../analysis/2026-12-13-prompt-round4-preregistration.md).
The frozen generation harness is `27e6cb1acb2defa95d2b1a93bc6461490c55e0cb`.

- `measurement/` is the unmodified runner output: manifest, preflight
  metadata and response, per-arm result artifacts, and captured process logs.
- `analysis/` is the unmodified offline analyzer output, including its
  byte-identical copies of the measurement inputs, mutation reports, and
  generated summary. The analyzer still uses its historical round-3 file
  and schema names; the linked round-4 report applies the registered verdict.
- `run.log` records the outer runner's exit status.
- `execution-binding.json` links this execution to the exact frozen
  pre-registration and receipt from the merge of PR #910. Its
  `execution_start_utc` records the pre-network binding step; the runner
  records its own start and finish in the measurement manifest.

From this directory, run `sha256sum -c SHA256SUMS` to verify the vendored
payloads. From the repository root, verify the committed binding with:

```bash
python3 scripts/contract_bench_preregistration.py verify-binding \
  --binding docs/evidence/2026-12-13-contract-bench-round4/execution-binding.json \
  --input docs/analysis/2026-12-13-prompt-round4-preregistration.frozen.json \
  --receipt docs/analysis/2026-12-13-prompt-round4-preregistration.freeze-receipt.json
```

This bundle records generation-quality observations on fixed inputs. It is
not correctness, adequacy, human approval, or production acceptance evidence.
