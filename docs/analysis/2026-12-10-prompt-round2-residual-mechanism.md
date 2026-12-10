# Prompt round 2 residual false-acceptance mechanism (2026-12-10)

Offline byte-level analysis of the vendored prompt-round-2 artifacts. No new
LLM calls and no re-measurement. Scope: generation-quality mechanism evidence
for the next pre-registration; never semantic equivalence, correctness,
extraction fidelity, adequacy, approval, or outcome-quality evidence.

## Inputs and recompute rule

The measured rows below are recomputed from the ten vendored artifacts pinned
in the digest section. A case is counted as raw false acceptance here exactly
when the artifact records `buggy.outcome == "proven"`; this matches the
defect-acceptance definition correction in
`2026-12-06-correction-fa-definition-and-lint-verifiability.md`. The reference
`contract.json` and `fixed.mm` inputs are pinned only to bind the quoted
requirement/reference shape; reference bytes are measurement inputs, not
generated evidence.

A minimal recompute command is:

```bash
python3 - <<'PY'
import glob, json, os
for path in sorted(glob.glob('docs/analysis/evidence/multiround-round2/round*-arm?.json')):
    rows = json.load(open(path))['runs'][0]
    fa = [r['id'] for r in rows if r['buggy']['outcome'] == 'proven']
    br = sum(r['buggy']['outcome'] == 'refuted' and r['fixed']['outcome'] == 'proven' for r in rows)
    print(os.path.basename(path), len(fa), fa, 'both_right', br)
PY
```

## Aggregate recheck

Byte-level recount under the defect-acceptance definition used here
(`buggy.outcome == "proven"`, regardless of the fixed side) gives:

| arm | raw false acceptance per round | mean | both_right per round | mean |
| --- | --- | --- | --- | --- |
| A control | [1, 4, 3, 2, 2] | 2.4 | [50, 47, 51, 46, 44] | 47.6 |
| B refined | [2, 2, 0, 1, 2] | 1.4 | [49, 48, 51, 50, 50] | 49.6 |

This is deliberately not described as exact reproduction of the round-2
primary table: that table used the narrower bucket definition
`buggy proven + fixed proven` and reported arm A as [1, 3, 3, 2, 2] (mean
2.2). The difference is exactly one byte-pinned round2-armA row, SOL01-D08,
which is `buggy proven` / `fixed refuted`. Arm B is identical under both
definitions in these bytes. The correction-log definitional issue is
therefore still operative, and the round-3 pre-registration must pin the
definition rather than inherit it implicitly.

## Residual rows in arm B

| round | case | generated `requires` | generated positive correctness shape |
| --- | --- | --- | --- |
| 1 | PY03-D05 | `offset >= 0 && limit >= 0` | `result.ok && (offset <= n => result.start == offset) && (n < offset => result.start == n)` |
| 2 | PY03-D05 | `offset >= 0 && limit >= 0` | `result.ok && ((offset <= n && result.start == offset) || (n < offset && result.start == n))` |
| 5 | PY03-D05 | `true` | `((offset >= 0 && limit >= 0) => (result.ok && ((offset <= n && result.start == offset) || (offset > n && result.start == n))))` |
| 1 | PY04-D10 | `true` | `ttl_seconds > 0 => (result.ok && result.value > now)` |
| 2 | PY04-D10 | `true` | `(ttl_seconds > 0) => (result.ok && result.value > now)` |
| 5 | PY04-D10 | `true` | `(ttl_seconds > 0) => (result.ok && result.value > now)` |
| 4 | SOL03-D02 | `true` | `(rpt >= paid) => (result.ok && result.value == rewards + bal * (rpt - paid) / 1000000000000000000)` |

The population is small but consistent: PY03-D05 accounts for 3/7 residual
rows, PY04-D10 for 3/7, and SOL03-D02 for 1/7.

## Directly observed mechanism

The written requirements have a two-part shape:

1. a property of a successful returned result, stated without restricting it
   to valid inputs; and
2. an acceptance promise for a specified input region.

Examples, quoted from the pinned `contract.json` inputs:

- PY03-D05: "A returned window starts at the requested offset ..." plus
  "every request with a non-negative offset and a non-negative limit is
  accepted."
- PY04-D10: "A share's expiry is always later than its creation time." plus
  "every positive TTL is accepted."
- SOL03-D02: "Earned rewards are never below the rewards already credited."
  plus a computation promise whenever `rpt >= paid`.

The reference contracts encode those as separate logical roles. In
particular, successful-result output properties are not licensed to disappear
merely because an input lies outside the region that must be accepted:

- PY03-D05 reference: `result.ok => (... result.start == offset when offset <= n ...)`, separately from `(offset >= 0 && limit >= 0) => result.ok`.
- PY04-D10 reference: `result.ok => result.value > now`, separately from `ttl_seconds > 0 => result.ok`.
- SOL03-D02 reference: `result.ok => result.value >= rewards`, separately from `rpt >= paid => result.ok` and the exact formula.

The generated residual rows collapse those roles in one of two ways:

1. **acceptance-domain shrinking**: PY03-D05 rounds 1/2 put
   `offset >= 0 && limit >= 0` in `requires`, so invalid inputs are outside
   the contract entirely; or
2. **success-invariant conditionalization**: all three recurring cases put
   the output property inside the same input-region implication that merely
   states when acceptance is required (`ttl_seconds > 0 => ...`,
   `rpt >= paid => ...`, or `offset/limit valid => ...`). A buggy successful
   result outside that antecedent then has no output obligation.

The second form is the new mechanism not covered by the round-2 prompt. The
round-2 guidance correctly says not to conditionalize promises away "for
inputs the requirement covers", but the model can read the input region that
must be accepted as the whole region the requirement covers. That reading
misses requirements whose first sentence is a property of any returned
result, independent of input validity.

## Inference boundary

Direct evidence is the generated contract text and outcome bytes quoted
above. The causal synthesis — that the residual population persists because
acceptance promises are being reused as guards for successful-result
invariants — is inference from the repeated shape across three independent
defects. It is not a proof that editing the prompt will reduce false
acceptance; that is exactly what the next pre-registered round must measure.

## Implication for the next intervention

The next mechanism-targeted intervention should require explicit separation
of three contract roles:

- successful-result invariants: properties of any returned `result`,
  normally encoded `result.ok => ...` or equivalently without an input
  antecedent;
- acceptance guarantees: input regions where `result.ok` is required;
- rejection or unspecified regions: input regions where the requirement
  states rejection, or is honestly silent.

Silence about invalid inputs must not be used to erase a stated property of
successful results. At the same time, the intervention must not invent
rejection behavior where the requirement is silent: doing so would trade
false acceptance for fixed-side refutation, the failure mode the guardrail
exists to detect.

## Raw artifact digest pins

Vendored round-2 artifacts under `docs/analysis/evidence/multiround-round2/`:

| artifact | sha256 | bytes |
| --- | --- | --- |
| `round1-armA.json` | `3aa246285314a23e57b103796b013ca67b183aa0cad78bda1523493ec274acb3` | 183913 |
| `round1-armB.json` | `beee643d5ee1e9f6c0680632fff145df5c46596610deeaa8ea6aa76296e1781c` | 182790 |
| `round2-armA.json` | `2d96f729fe00eb1f8ca93c2ca6c4d0e792a1260c3b3cdbb6ec732f1499c4b924` | 176138 |
| `round2-armB.json` | `741e1ef9801b3fb3a51fdae957945f3f8d2ec95d7393649da8df50868ce34a9c` | 177271 |
| `round3-armA.json` | `8659cf67c74e3fe33bcbc852867d087c937f184d8ef428cbb5e3e8e135afc257` | 179224 |
| `round3-armB.json` | `ee1d12d81e02c2d7332edb54cd46395a972f4356ab598359f0d264c1c0decde5` | 177107 |
| `round4-armA.json` | `874e951ff9bc30d53aae8df1bb7eb7872510114e93503bce82f1b51b10d998cf` | 182674 |
| `round4-armB.json` | `905b70f4dc1b1c32214a559de0e92819755a57d74588e755b0368431b4a716cc` | 177893 |
| `round5-armA.json` | `8ca9fb67953f20bea93e0294010ffb6859df95e1ff03dc80f55e2332f93a6aa8` | 181544 |
| `round5-armB.json` | `8e78a84ce7a9077a195d405be4bb599796a4d8b5106edaf558a27099d27aafdf` | 175961 |

Reference input pins:

| input | sha256 |
| --- | --- |
| `proofs/python/py-03-ledger-api/PY03-D05/contract.json` | `91fbbde1737acd8ea2ddd718da1d51dbfbdc759655ee2af75528d18d02105c7b` |
| `proofs/python/py-03-ledger-api/PY03-D05/fixed.mm` | `30f8f7731e105f050410b04928d6bc45739c8a8a9b0d4ccda31869b5f987f094` |
| `proofs/python/py-04-doc-vault/PY04-D10/contract.json` | `2fa710c6c1a4983bdd28302effcc098b670551795cec6d1fc99b3868a3413908` |
| `proofs/python/py-04-doc-vault/PY04-D10/fixed.mm` | `1ee8b851d02b6b02c215335188c3064efb85fc585a2450d1e696e35a05433f65` |
| `proofs/solidity/sol-03-staking-rewards/SOL03-D02/contract.json` | `6366ea17748c068f6cd49d3800e98c404e8bb0238ece378b172cc397450cab7b` |
| `proofs/solidity/sol-03-staking-rewards/SOL03-D02/fixed.mm` | `434c6b96daf313e939132015fdd3b2b1b2dfbf15d1716f4deb56e47729b428b1` |

## Trust boundary

This document analyzes benchmark-generation mechanics only. It does not
claim that any generated contract is correct, adequate, semantically
equivalent to a requirement, or suitable for production approval. It also
does not move the exit target by reclassification: raw false acceptance
remains the primary metric.
