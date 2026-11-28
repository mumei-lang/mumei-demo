# Real-source adoption evidence

This page records point-in-time deterministic audit measurements for three small, pure-Python open-source repositories. The measurements are adoption evidence for consumer triage: they show what a no-LLM audit currently surfaces on real source, how much of that output is actionable defect evidence, and where the evidence boundary remains. They are not a benchmark score, not a proof of correctness for the audited projects, and not a promise that the same numbers will hold at another commit or mumei-agent pin.

Measurement pin and conditions:

- mumei-agent commit: `79fe69fd1bde0e693ba72fdceab25dee414d314f` (`#1410`, boolop operand dominance)
- execution mode: local deterministic audit, no LLM/API calls; LLM credential environment variables were empty
- audit output mode for measurement rows: `--fail-on never`, so the process exit remained `0` independently of finding severity while the JSON/SARIF rows were still emitted
- consumer-policy comparison: a second run used `--fail-on high-confidence`
- migration execution rows used `--auto-migrate` and a fresh migration execution output path
- all measurements are time- and implementation-dependent snapshots, not stable product metrics

Representative measurement shape, after checking out the exact repository commit and mumei-agent pin:

```bash
env LLM_API_KEY= OPENAI_API_KEY= \
  python -m agent audit \
  --code-file /path/to/repo/src/<package> \
  --language python \
  --format json \
  --output audit.json \
  --sarif-output audit.sarif \
  --fail-on never
```

The consumer-policy comparison replaces `--fail-on never` with `--fail-on high-confidence`. Migration execution measurement adds `--auto-migrate` and a fresh `--migration-execution-output` path.

## Current measurements

| Repository | Release / commit | Audit target | Size | File verification distribution | Findings | `--fail-on high-confidence` | Migration execution |
|---|---|---|---:|---|---|---|---|
| `pypa/packaging` | tag `26.4`; commit `19a13d0652ab358ac6be3f069a7fb2f1b304ac73` | `src/packaging` | 22 files / 13,658 lines | 3 `verified`, 1 `refuted`, 18 `unverifiable` | 4 total: 1 high code, 1 medium code, 2 medium spec | exit `1` | 3 candidates, all `blocked` |
| `psf/requests` | tag `v2.34.2`; commit `6e83187b8feb273ed4c6cdab5efd8d54901dfab3` | `src/requests` | 19 files / 6,385 lines | 6 `verified`, 13 `unverifiable` | 1 total: 1 medium spec | exit `0` | 1 candidate, `blocked` |
| `pallets/click` | tag `8.5.1`; commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `src/click` | 17 files / 12,706 lines | 2 `verified`, 15 `unverifiable` | 1 total: 1 medium spec | exit `0` | 1 candidate, `blocked` |

The measurement-mode runs themselves exited `0` because `--fail-on never` is measurement configuration, not because the repositories were verified. In particular, packaging still had an active high-confidence code finding, which produced exit `1` under the consumer-style `--fail-on high-confidence` comparison.

## Manual TP/FP classification

The classifications below are manual source-review classifications at the exact commits above. They classify the audit rows as defect evidence for the host source; they are not judgments about the upstream projects' overall quality.

| Repository | Row | Manual classification | Source-review reason |
|---|---|---|---|
| packaging | `_lookup_environment` can index `environment[key]` without a bounds contract | false positive as a defect report | `environment` is a `Mapping` keyed by `str`; the modeled `key=-1, len_environment=0` sequence counterexample does not represent that host lookup. The lookup is also inside `try`/`except KeyError`, which converts a missing key into `UndefinedEnvironmentName`. This is residual EAFP/Mapping noise, not an unhandled bounds violation. |
| packaging | `parse_wheel_filename` indexes a split result without a dominating length guard | false positive as a defect report | the function rejects filenames whose dash count is not 4 or 5 before calling `filename.split("-", dashes - 2)`. That count/maxsplit relation makes the indexed components present, but the current detector does not model it. This is residual maxsplit/count-relation noise. |
| packaging | `spec precondition assumed` rows for `DependencyGroupResolver._resolve` and `_lookup_environment` | accurate specification-information rows, but review noise if read as defects | the rows correctly say an extracted precondition is assumed rather than enforced. They are useful for specification review, but they are not proof of a host runtime defect. |
| requests | `spec precondition assumed` for `LookupDict.__getattr__` | accurate specification-information row, not a defect proof | the row indicates a contract/specification gap. No code-level safety finding was produced for this repository in the measurement. |
| click | `spec precondition assumed` for `ProgressBar.format_progress_line` | accurate specification-information row, not a defect proof | the row indicates a contract/specification gap. No code-level safety finding was produced for this repository in the measurement. |

In defect-row terms, the current measurements produced zero confirmed true-positive source defects across the three repositories, two likely false-positive packaging defect rows, and four accurate specification-information rows. This does not mean the projects have no defects; it means this deterministic audit configuration did not produce confirmed actionable defect evidence for them at these commits.

## Precision improvement history visible in packaging

A controlled repeat of the same packaging audit across the relevant mumei-agent pins shows why the current row count is lower than the first real-source probe. These counts are packaging-specific and should not be generalized to every Python repository.

| mumei-agent pin | Change | Packaging findings | Visible effect |
|---|---|---|---:|---|
| `b56405ca08dd34af2c5359f2ad4b50ca771fd7f0` | `#1398` standalone counterexample suppression baseline | 7 | initial post-deduplication real-source measurement |
| `8c20f1a2967f3cf7344d27b4214420a8d5379d02` | `#1401` exact Python index guards | 7 | no packaging reduction; the relevant packaging shapes were not the exact simple forms recognized by this first guard |
| `b51cecd0e7d9a540f715df770a900f43187bd388` | `#1405` attribute membership guard | 6 | `_parse_group` membership-guarded dictionary access was suppressed |
| `2bd3ca3b94d8105f3f037ada365526ece2175562` | `#1406` populate-on-miss suppression | 5 | `_resolve` cache populate-then-read shape was suppressed |
| `016a5e85e2569af2823d281f0d6f7790b025e5b9` | `#1407` count-guard dominance | 5 | no additional packaging row change |
| `8102609e5c803c247ae16f90e25c7c64b02cdc00` | `#1408` string literal masking | 5 | no additional packaging row change |
| `2bf510b200ec9d039893286d33995227771b417a` | `#1409` boolop `and` positive membership | 5 | no additional packaging row change |
| `79fe69fd1bde0e693ba72fdceab25dee414d314f` | `#1410` boolop operand dominance | 4 | `_generic_abi` length-guarded split access was suppressed |

The remaining packaging code rows are the EAFP/Mapping `_lookup_environment` row and the count/maxsplit `parse_wheel_filename` row. Thus the precision work removed several structural guard false positives, but it did not solve all host-language semantics.

## Verification coverage is not the audit verdict

The file distributions above are verification coverage states. The process exit code is a finding-policy verdict. They are related inputs to triage, but they are not the same measurement.

For example, packaging has 3 `verified`, 1 `refuted`, and 18 `unverifiable` files. If a consumer reviewed and baselined every active finding until the audit exited `0`, those file counts would not change: baseline adoption suppresses policy-failing rows; it does not increase verified coverage. Conversely, requests and click exited `0` under `--fail-on high-confidence` while still having 13 and 15 `unverifiable` files respectively. That exit means no active high-confidence code row failed policy; it does not mean those files were proved correct.

Record these facts separately before baseline review:

```bash
jq '[.file_results[].verification_status] | group_by(.) | map({status: .[0], count: length})' audit.json
jq '[.findings[] | select((.baseline // "new") != "suppressed")] | length' audit.json
```

The baseline is repository CI policy. It is not evidence, not coverage, and not proof.

## Migration execution evidence boundary

The migration measurements were negative adoption evidence, not migration approval:

- packaging: 3 candidates (`DependencyGroupResolver._resolve`, `_lookup_environment`, `parse_wheel_filename`), all `blocked`
- requests: 1 candidate (`LookupDict.__getattr__`), `blocked`
- click: 1 candidate (`ProgressBar.format_progress_line`), `blocked`
- no candidate was `ready_for_human_review`; no candidate-level `operational_error` occurred
- every candidate's generated skeleton still had weak `requires: true` / `ensures: true` contracts

A weak `true/true` skeleton can pass generated-artifact certificate correspondence or Z3 re-verification while saying almost nothing about the host function. Such a result is only evidence that the generated contract artifact is internally checkable. It is not host semantic-equivalence proof and does not assess whether the contract is vacuous.

Most candidates also carried a blocker beginning `generated skeleton types do not faithfully represent host types:`. That means at least one host parameter or return annotation could not be represented faithfully in the generated skeleton. In these measurements, examples included `Mapping`/union/structured return types such as the packaging `environment` parameter and tuple-like return types. The blocker is a manual design signal: inspect the host type and write the contract/type mapping deliberately. It is not an operational CI failure, and it must not be hidden merely to make migration evidence look cleaner.

## Remaining adoption noise and review guidance

The current residual noise falls into three distinct buckets:

1. EAFP/Mapping noise: source can handle a lookup failure with `try`/`except KeyError`, while the model reports a sequence-style bounds counterexample that may not type-correctly represent the host key.
2. count/maxsplit noise: source validates a delimiter count and then uses `split(..., maxsplit)` in a way that guarantees component presence, but the detector does not model that arithmetic relation.
3. accurate specification-information rows: `spec precondition assumed` rows correctly identify missing or unenforced contracts, but they are not defect proofs and become noise if a consumer treats every row as a bug.

The correct response is not blanket baseline adoption. Review whether each active row is a true source issue, accepted repository policy, or a modeling limitation. A generated baseline entry should represent a deliberate policy decision for a specific fingerprint. Broadly suppressing rows because they are high-confidence or because CI should turn green would preserve detector noise as repository policy and could hide similar future true positives.
