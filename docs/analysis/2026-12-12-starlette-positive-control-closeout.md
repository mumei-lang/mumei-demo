# Starlette positive-control closeout status (2026-12-12)

- **Status:** machine-surface measurement closed out as pinned; independent human adjudication pending
- **Cohort:** `starlette-form-limit-positive-control-2026-12-11`
- **Pre-registration:** `docs/analysis/2026-12-11-starlette-positive-control-preregistration.md` (adjudication-artifact migration transparently amended before adjudication: `docs/analysis/2026-12-12-starlette-positive-control-adjudication-amendment.md`)
- **Execution report:** `docs/analysis/2026-12-11-starlette-positive-control-execution.md`
- **Evidence boundary:** closeout status recomputation over pinned bytes only; detection state remains a machine-surface endpoint and human adjudication remains the only path to any confirmed classification; nothing here is correctness, adequacy, exploitability, or production acceptance evidence

## 1. Endpoints

| endpoint | state |
|---|---|
| positive-control detection state | `inconclusive_environment_or_extraction` |
| adjudication state | `pending_independent_human` |

No valid adjudication artifact with non-pending decisions was supplied; the pre-registered independent human adjudication has not been performed.

The detection endpoint is read from the pinned machine evidence. Because this
cohort contains zero pre-registered machine candidates and the vulnerable-run
extraction/verification surface is frozen as incomplete, no adjudication
outcome can convert the endpoint to `confirmed_detected` or to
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
(`docs/analysis/2026-12-12-starlette-positive-control-adjudication-amendment.md`); the row-shape differences and the rationale-vacuity rule
change are documented there exactly:

```bash
python3 scripts/build_starlette_positive_control_adjudication_packet.py
python3 scripts/validate_starlette_positive_control_adjudication.py proofs/starlette_positive_control_adjudication/adjudication-template.v0.json
python3 scripts/build_starlette_positive_control_closeout_report.py --check
```

| surface | count |
|---|---:|
| machine finding rows total | 37 |
| pre-registered positive-control candidates | 0 |
| required adjudication scope rows | 4 (vulnerable 2, patched 2) |
| optional adjudication scope rows | 33 |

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

No provenance binding check was performed. Whether the supplied adjudication
artifact, if any, is the terminal artifact of a sealed I1 human-intake session
is `not_established`. Opt in with `--sheet-provenance DIR` and `--adjudication`.

## 4. Digest pins

Every generated artifact and every pinned input this report derives from:

| artifact | bytes | sha256 |
|---|---:|---|
| `proofs/oss_positive_control_starlette_form_limit/target_manifest.json` | 6225 | `346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f` |
| `proofs/oss_positive_control_starlette_form_limit/run_manifest.json` | 4406 | `29628c1d83e14288d1ca26b2fc51e5c12cecea86fc8dcbce8f47e98e106add4d` |
| `proofs/oss_positive_control_starlette_form_limit/triage_verdicts.json` | 21513 | `59c534c5e4ecd08656a034af72eba622786ebce788ae788343e00c77520fd391` |
| `proofs/oss_positive_control_starlette_form_limit/starlette_form_vulnerable.audit.json` | 106268 | `5792491dec32dbacb7f37c74aeeccfcf9d22ea2a52185875855133979b1b1e16` |
| `proofs/oss_positive_control_starlette_form_limit/starlette_form_patched.audit.json` | 108339 | `cf0c34c23bf2476c450bef77933acfa72033829cfd96e6c195c577074f097a24` |
| `proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette/formparsers.py` | 11143 | `02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc` |
| `proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette/requests.py` | 12303 | `8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6` |
| `proofs/oss_positive_control_starlette_form_limit/inputs/patched/starlette/formparsers.py` | 12079 | `748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6` |
| `proofs/oss_positive_control_starlette_form_limit/inputs/patched/starlette/requests.py` | 12708 | `8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44` |
| `proofs/starlette_positive_control_adjudication/adjudication-packet.v0.json` | 112252 | `b8d0f747c52569a64fabab9cc7acb363f32e11fcc791e3424324f00b386e0cae` |
| `proofs/starlette_positive_control_adjudication/adjudication-template.v0.json` | 12039 | `02e8b71fba3dc72a55e3964f3f4e98eb2ba78bc2c87944d378dd548e0280784b` |

## 5. Non-establishment boundaries

This closeout does not establish or claim:

- confirmed detection or confirmed miss of the positive-control signature;
- defect truth or falsity of any machine finding;
- exploitability of any deployment, CVSS severity correctness, or universal
  Starlette security;
- correctness, adequacy, semantic equivalence, or production acceptance;
- a complete noise surface (the patched-run operational surface is incomplete
  because `requests.py` carries `unverifiable` per-function statuses);
- any change to the historical execution record or its pins, which are immutable.
