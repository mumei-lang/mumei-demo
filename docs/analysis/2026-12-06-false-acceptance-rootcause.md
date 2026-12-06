# False-acceptance root-cause analysis: five dominant bench defects

Date: 2026-12-06
Scope: root-cause classification of the defects that dominate false
acceptance in the `llm-contract` arm (pinned outcomes sha256
`4a1ab7f39ea0e8632dc61d8da00d24af6eb6296dca34f6be2d1b8654355fbd50`; case
facts derive from the specimen DEFECTS.json catalogs, which are frozen
measurement inputs). Classification vocabulary: **weak contract** /
**verifier gap** / **spec ambiguity**. This is a static evidence analysis —
no re-measurement, no LLM cost.

## The systematic pattern: domain-shrinking preconditions

Every recurring false-acceptance case shares one mechanism. The generated
contract's `requires` clause excludes exactly the input region where the
planted defect manifests. Verification then passes on BOTH variants —
correctly, given the contract — because the buggy behavior lives outside the
contracted input domain. The verifier is not wrong; the contract is blind in
the one place that matters.

| case | defect (catalog) | generated `requires` | defect input region |
| --- | --- | --- | --- |
| TS03-D09 | percent unbound → negative totals | `percent >= 0 && percent <= 100` | percent > 100 — excluded |
| TS03-D05 | partial last page reads out of bounds | `(page + 1) * per_page <= n` | partial last page — excluded |
| PY03-D05 | negative offset returns tail | `offset >= 0` | offset < 0 — excluded |
| PY04-D10 | negative ttl mints dead share | `true`, ensures only `(ttl_seconds > 0) => …` | ttl ≤ 0 — unconstrained |
| SOL03-D02 | unchecked subtraction wraps on epoch reset | `rpt >= paid` | paid > rpt — excluded |
| RS01-D12 | negative fee credits account | `cents > 0` | cents ≤ 0 — excluded |

## Classification

**All six cases: weak contract.** Not verifier gaps, not spec ambiguity in
the harness sense — the bench's blind uniform-input generation gives the LLM
the function signature and categories, and the LLM independently chooses to
assume away the hostile input region. Three of the six defects are literally
catalogued as `missing-precondition`: the correct contract must say what
happens OUTSIDE the valid domain (`!result.ok` / error), not merely assume
the domain away. The generated contracts do the second.

Why the same identities persist across verifier versions: strengthening the
verifier cannot change the outcome, because verification of a true statement
(buggy code satisfies the contract on the contracted domain) is correct.
Only contract quality decides these cases — which is exactly what the
mutation-survival slice corroborates: defect-adjacent mutations inside the
contracted domain are killed (score 1.0), while the actual planted defect is
outside it.

## What is verifier-side fixable, and what is not

Not verifier-fixable: the proof outcomes themselves. Rejecting a correct
proof would be unsound.

Harness/verifier-adjacent mitigations, in order of leverage:

1. **Precondition-domain evidence (recommended first)** — the bench already
   lints contracts for vacuity; extend the lint family with a
   domain-shrinking report: for each `requires` conjunct that bounds a
   parameter, surface the excluded region explicitly in the outcome artifact
   (never as a pass/fail gate — as evidence). This converts silent
   domain-blindness into measured, consumer-visible evidence without any
   generation change. Verifier-side support needed: none beyond existing
   lint infrastructure; the harness owns the report.
2. **Total-behavior contract lint** — flag contracts where an input
   parameter is bounded in `requires` but the ensures never specifies
   rejection behavior for the complement (`(p invalid) => !result.ok`).
   A lint hit is weak-contract evidence, not a verdict: some domains are
   legitimately partial. Honest classification, consumer-visible.
3. **Generation-side strengthening (out of verifier scope, noted for
   completeness)** — the blind uniform prompt could require full-domain
   specification. This changes `prompt_hash` and must be its own
   pre-registered measurement, never a silent edit.
4. **Negative-domain mutation operators** — the defect-directed mutation
   slice measures within-domain sensitivity only. A complementary operator
   family mutating boundary validation (dropping a range check) would
   measure exactly the blind spot these six cases expose. Pre-registration
   required, same as the original slice.

## Honest limits

- Classification is by inspection of the pinned contract bytes and the
  frozen defect catalogs; no re-verification was needed or run. Confidence
  is high for the mechanism (the domain exclusion is textual) and lower for
  the generality claim — six cases are the recurring majority, not the
  universe of possible false acceptance.
- Whether these contracts are what a careful human would write is out of
  scope; the bench measures LLM contract generation, and the result is
  honestly a generation-quality finding, reported here because it decides
  the roadmap exit criterion.
- No exit-target tuning is proposed or implied: the target ≤1/71 stands or
  falls on re-measurement after mitigation, never on reclassification.

## Raw artifact digest pins

sha256 of the inputs this analysis derives from, exactly as committed:

- `proofs/results/llm-contract-openai__gpt-6-luna.json`:
  `4a1ab7f39ea0e8632dc61d8da00d24af6eb6296dca34f6be2d1b8654355fbd50`
- `specimens/typescript/ts-03-invoice-cli/DEFECTS.json`:
  `096fa3ed4f9fdcfd826e211adabc4de998924c4eed380bee3d893aa55da290ee`
- `specimens/python/py-03-ledger-api/DEFECTS.json`:
  `e0989276b4200142ea1ad270dca13fb31b5f4ca08d44271a1c5ff15911b153a0`
- `specimens/python/py-04-doc-vault/DEFECTS.json`:
  `0e156d50173e8ee2f45250ef57ca60fe34b564a975785f20a870c0e2721d2c04`
- `specimens/solidity/sol-03-staking-rewards/DEFECTS.json`:
  `11ac3ecf841712b41c50356c0df747d7d91808edd11935c7ffc954124f94afb2`
- `specimens/rust/rs-01-bank-core/DEFECTS.json`:
  `bdd4a46dd3f43f2408683aacb1f59efc6f896e31e39933cf18697b6b069871e6`
