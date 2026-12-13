# Werkzeug positive-control closeout status (2026-12-13)

- **Status:** machine-surface measurement closed out as pinned; independent human adjudication pending
- **Cohort:** `werkzeug-multipart-limit-positive-control-2026-12-12`
- **Pre-registration:** `docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md` (adjudication-artifact migration transparently amended before adjudication: `docs/analysis/2026-12-13-werkzeug-positive-control-adjudication-amendment.md`)
- **Execution report:** `docs/analysis/2026-12-12-werkzeug-positive-control-execution.md`
- **Evidence boundary:** closeout status recomputation over pinned bytes only; detection state remains a machine-surface endpoint and human adjudication remains the only path to any confirmed classification; nothing here is correctness, adequacy, exploitability, or production acceptance evidence

## 1. Endpoints

| endpoint | state |
|---|---|
| positive-control detection state | `inconclusive_environment_or_extraction` |
| adjudication state | `pending_independent_human` |

No valid adjudication artifact with non-pending decisions was supplied; the pre-registered independent human adjudication has not been performed.

The detection endpoint is read from the pinned machine evidence. Because this
cohort contains zero pre-registered machine candidates and the vulnerable-run
per-function verification surface carries `unverifiable` statuses with 12
`unsupported_or_inconclusive` vulnerable-run rows, no adjudication outcome can
convert the endpoint to `confirmed_detected` or to
`missed_no_machine_candidate`: `inconclusive_environment_or_extraction` is the
final machine-surface state for this pinned control. It is not a
machine-surface miss and not a detection. Human adjudication can still advance
only the per-finding classifications and the patched-run noise endpoint within
the pre-registered taxonomy. No confirmed detection, no confirmed miss, no
defect truth, no exploitability, and no production acceptance is established
or claimed here.

## 2. Adjudication packet machinery

The reviewer packet and empty adjudication template are deterministic products
of the pinned evidence, generated outside the closed pre-registered artifact
root, which is never modified. Because pre-registration section 7 named
`triage_verdicts.json` the adjudication artifact while section 8 void rule 7
forbids overwriting any pinned artifact after inspection, the adjudication
record is migrated to the separate post-adjudication schema by transparent
pre-adjudication amendment
(`docs/analysis/2026-12-13-werkzeug-positive-control-adjudication-amendment.md`); the row-shape differences and the rationale-vacuity rule
change are documented there exactly:

```bash
python3 scripts/build_werkzeug_positive_control_adjudication_packet.py
python3 scripts/validate_werkzeug_positive_control_adjudication.py proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json
python3 scripts/build_werkzeug_positive_control_closeout_report.py --check
```

| surface | count |
|---|---:|
| machine finding rows total | 28 |
| pre-registered positive-control candidates | 0 |
| required adjudication scope rows | 4 (vulnerable 2, patched 2) |
| optional adjudication scope rows | 24 |

Required scope covers the rows the endpoints cannot advance without:
unadjudicated machine findings and any positive-control candidates. Optional
scope rows are deterministic operational classifications
(`unsupported_or_inconclusive`, `environment_or_budget_failure`); reviewing
them is permitted but never required, and their bucket is not a truth claim.
The packet does not present every finding as requiring human judgment.

The empty template carries `adjudicator: null`, every decision `pending`, and
empty rationale/source lines. It manufactures no verdict. The validator is
strict fail-closed: duplicate-key and non-finite JSON rejection, exact key
sets, the pre-registered decision vocabulary, per-row fingerprint binding to
the pinned audit findings, automated-identity adjudicator rejection,
independence declarations, timestamps, source-line-tied rationale for decided
rows, and machine/human artifact separation. An invalid or incomplete verdict
sheet is not scored, matching the pre-registration as transparently amended
before adjudication (the adjudication record lives in a separate
post-adjudication artifact; the closed execution root is never modified).

## 3. Provenance binding state

This report was built in default mode: **no provenance binding check was
performed**. The adjudication artifact, when supplied, is validated for
schema/binding shape only; whether its bytes are the terminal artifact of a
sealed I1 human-intake session is `not_established` in this mode. Strict mode
(`--sheet-provenance`) binds the exact sheet bytes against a sealed session
verify-first and writes no report when unbound.


## 4. Digest pins

Every generated artifact and every pinned input this report derives from:

| artifact | bytes | sha256 |
|---|---:|---|
| `proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json` | 7287 | `c76390579ba1e1bbadb97382d020f8a669b6f6991b3912f4b0b3724e4191696c` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/run_manifest.json` | 14038 | `5039580b1d6c70fe6309d2c81f222b2d3f41ff144b15ab34f938bc819dbbfd9d` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/triage_verdicts.json` | 15688 | `f424cbc70c07c67c55caf618fb58500dc4852241a7cd825adc3adca6316ca18c` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_vulnerable.audit.json` | 68811 | `433767dab066d09da265ac695049f84ccb9a42cbdda0fd580cfb0ea223f9a0a6` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_patched.audit.json` | 68691 | `93bbded1266e2a921a55f913826ee9ea725b11f07264b7feec843ed34a2ca58e` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/inputs/vulnerable/werkzeug/sansio/multipart.py` | 11490 | `bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/inputs/vulnerable/werkzeug/formparser.py` | 15305 | `f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/inputs/patched/werkzeug/sansio/multipart.py` | 11637 | `7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb` |
| `proofs/oss_positive_control_werkzeug_multipart_limit/inputs/patched/werkzeug/formparser.py` | 15849 | `9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba` |
| `proofs/werkzeug_positive_control_adjudication/adjudication-packet.v0.json` | 103811 | `c817c663dc0ca948de1b3223fea668cb8bad1cc27f6e56745389dcb5c18260f5` |
| `proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json` | 9508 | `0f02ed15e7375d608c100c664bbdf6f0358e15eb4256d97c6b8933be722f9771` |

## 5. Non-establishment boundaries

This closeout does not establish or claim:

- confirmed detection or confirmed miss of the positive-control signature;
- defect truth or falsity of any machine finding;
- exploitability of any deployment, CVSS severity correctness, or universal
  Werkzeug security;
- correctness, adequacy, semantic equivalence, or production acceptance;
- a complete noise surface (the patched-run operational surface is incomplete
  because per-function verification carries `unverifiable` statuses);
- any change to the historical execution record or its pins, which are immutable.
