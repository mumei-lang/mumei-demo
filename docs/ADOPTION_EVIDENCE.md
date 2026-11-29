# Real-source adoption evidence

This page records point-in-time deterministic audit measurements for five small, pure-Python open-source repositories. The measurements are adoption evidence for consumer triage: they show what a no-LLM audit currently surfaces on real source, how much of that output is actionable defect evidence, and where the evidence boundary remains. They are not a benchmark score, not a proof of correctness for the audited projects, and not a promise that the same numbers will hold at another commit or mumei-agent pin.

Measurement pin and conditions:

- mumei-agent commit: `9611ed96fe7c91460d654cfdab0441589ae1c127` (`#1419` index guard inference; includes `#1417` exact mumei translation of Python return expressions and `#1418` one-dimensional list params typed as mumei arrays)
- execution mode: local deterministic audit, no LLM/API calls; LLM credential environment variables were empty
- audit output mode for measurement rows: `--fail-on never`, so finding severity alone did not determine the process exit while the JSON/SARIF rows were still emitted; operational or extraction failures could still exit `2`
- consumer-policy comparison: a second run used `--fail-on high-confidence`
- migration execution rows used `--auto-migrate` and a fresh migration execution output path
- all measurements are time- and implementation-dependent snapshots, not stable product metrics

Representative measurement shape, after checking out the exact repository commit and mumei-agent pin:

```bash
env LLM_API_KEY= OPENAI_API_KEY= \
  python -m agent audit \
  --code-file /path/to/repo/src/<package> \
  --language python \
  --json \
  --output audit.json \
  --sarif-output audit.sarif \
  --fail-on never
```

The consumer-policy comparison replaces `--fail-on never` with `--fail-on high-confidence`. Migration execution measurement adds `--auto-migrate` and a fresh `--migration-execution-output` path.

## Current measurements

| Repository | Release / commit | Audit target | Size | File verification distribution | Findings | `--fail-on high-confidence` | Migration execution |
|---|---|---|---:|---|---|---|---|
| `pypa/packaging` | tag `26.4`; commit `19a13d0652ab358ac6be3f069a7fb2f1b304ac73` | `src/packaging` | 22 files / 13,658 lines | 3 `verified`, 1 `refuted`, 18 `unverifiable` | 5 total: 1 high code, 1 medium code, 2 medium spec, 1 encoding-gap diagnostic | exit `1` | 3 candidates, all `blocked` |
| `psf/requests` | tag `v2.34.2`; commit `6e83187b8feb273ed4c6cdab5efd8d54901dfab3` | `src/requests` | 19 files / 6,385 lines | 8 `verified`, 11 `unverifiable` | 1 total: 1 medium spec | exit `0` | 1 candidate, `blocked` |
| `pallets/click` | tag `8.5.1`; commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `src/click` | 17 files / 12,706 lines | 3 `verified`, 14 `unverifiable` | 1 total: 1 medium spec | exit `0` | 1 candidate, `blocked` |
| `urllib3/urllib3` | tag `2.8.0`; commit `b1d30ab61fe0db8f11092805e8c5ac43e091064a` | `src/urllib3` | 35 files / 12,275 lines | 11 `verified`, 24 `unverifiable` | 1 total: 1 high extraction/error row; 0 code findings | exit `2` | 0 candidates |
| `dateutil/dateutil` | tag `4.0.0`; commit `a78cbd81d5d03b5f126eb36edb92bca78972c804` | `src/dateutil` | 20 files / 8,544 lines | 5 `verified`, 2 `refuted`, 13 `unverifiable` | 9 total: 3 high code, 2 medium code, 4 medium spec | exit `1` | 8 candidates, all `blocked` |

With `--fail-on never`, finding severity alone does not determine the process exit; operational or extraction failures still exit `2`. Thus packaging, requests, click, and dateutil measurement runs exited `0`, while urllib3 exited `2` because one extraction/error row remained: `_base_connection.py` is a `TYPE_CHECKING`-only protocol module with no runtime functions from which atoms could be generated. That exit is an extraction/coverage failure classification, not defect evidence and not a finding-policy failure. In the consumer-style `--fail-on high-confidence` comparison, packaging and dateutil exited `1` because they still had active high-confidence code findings.

## Manual TP/FP classification

The classifications below are manual source-review classifications at the exact commits above. They classify the audit rows as defect evidence for the host source; they are not judgments about the upstream projects' overall quality.

| Repository | Row | Manual classification | Source-review reason |
|---|---|---|---|
| packaging | `_lookup_environment` can index `environment[key]` without a bounds contract | false positive as a defect report | `environment` is a `Mapping` keyed by `str`; the modeled `key=-1, len_environment=0` sequence counterexample does not represent that host lookup. The lookup is also inside `try`/`except KeyError`, which converts a missing key into `UndefinedEnvironmentName`. This is residual EAFP/Mapping noise, not an unhandled bounds violation. |
| packaging | `parse_wheel_filename` indexes a split result without a dominating length guard | false positive as a defect report | the function rejects filenames whose dash count is not 4 or 5 before calling `filename.split("-", dashes - 2)`. That count/maxsplit relation makes the indexed components present, but the current detector does not model it. This is residual maxsplit/count-relation noise. |
| packaging | `spec precondition assumed` rows for `DependencyGroupResolver._resolve` and `_lookup_environment` | accurate specification-information rows, but review noise if read as defects | the rows correctly say an extracted precondition is assumed rather than enforced. They are useful for specification review, but they are not proof of a host runtime defect. |
| packaging | encoding-gap diagnostic for `_glibc_version_string` (`spec_lowering_failed` on its ensures clause) | extraction/transparency diagnostic, not a defect report | exact translation (`#1417`) now emits the ensures clause shape for the confstr/platform boolop expression, and the honest diagnostic records that this shape still fails to lower. The row documents an extraction coverage boundary; it says nothing about host runtime behavior. |
| requests | `spec precondition assumed` for `LookupDict.__getattr__` | accurate specification-information row, not a defect proof | the row indicates a contract/specification gap. No code-level safety finding was produced for this repository in the measurement. |
| click | `spec precondition assumed` for `ProgressBar.format_progress_line` | accurate specification-information row, not a defect proof | the row indicates a contract/specification gap. No code-level safety finding was produced for this repository in the measurement. |
| urllib3 | `No Mumei atoms were generated` for `_base_connection.py` | extraction/coverage limitation, not a defect report | the file defines protocol structure inside `TYPE_CHECKING` and contains no runtime functions from which the extractor can generate atoms. It explains why urllib3 exits `2` despite zero code findings. |
| dateutil | `rrule.__getitem__` can index `self._cache[item]` without a bounds contract | false positive as a defect report | negative list indexes are valid Python sequence behavior, and positive out-of-range access raising `IndexError` is the intended sequence API rather than an unhandled violation. |
| dateutil | `_find_trans` can index `self._ttinfos[idx]` without a bounds contract | false positive as a defect report | the preceding branches return unless the transition list is non-empty and `lt[0] <= ts <= lt[-1]`; in that arm `bisect_right(lt, ts) - 1` is non-negative. The assertion documents the invariant. |
| dateutil | `get_abbr` uses a sentinel-returning `find` result as an index | potential true-positive malformed-input robustness gap, not confirmed defect proof | if a malformed TZif abbreviation table lacks the expected NUL terminator, `find` returns `-1` and the value is used as a slice end. Python slicing does not crash, but it can silently produce a truncated or empty abbreviation instead of rejecting the malformed table. This needs human confirmation against the intended malformed-input contract. |
| dateutil | `_CalendarOffset._ymd2ord` can index `_DAYS_BEFORE_MONTH[month]` without a bounds contract | false positive as a defect report for host use | `_CalendarOffset.__init__` validates `1 <= m <= 12` before the parsed value is used. Direct calls to the private classmethod with invalid months are outside the supported host path. |
| dateutil | `name_from_string` indexes a split result without a dominating length guard | false positive as a defect report | the access is inside a `try` whose failure is converted to `ValueError("Malformed timezone string.")`; this is residual EAFP noise. |
| dateutil | `spec precondition assumed` rows for `_resultbase._repr`, `tzrangebase.__repr__`, `_CalendarOffset._ymd2ord`, and `tzwinlocal.__str__` | accurate specification-information rows, but review noise if read as defects | the rows correctly say extracted preconditions are assumed rather than enforced. They are useful for specification review, but they are not proof of host runtime defects. |

In defect-row terms, the current measurements produced zero confirmed true-positive source defects across the five repositories, six likely false-positive defect rows in packaging/dateutil, one potential dateutil malformed-input robustness gap requiring human confirmation, eight accurate specification-information rows, and one extraction/transparency diagnostic (the packaging encoding-gap row). urllib3 additionally had one extraction/coverage error row despite zero code findings. This does not mean the projects have no defects; it means this deterministic audit configuration did not produce confirmed actionable defect evidence for them at these commits.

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
| `bf8452229194fca92e44b9ffe60e34f653e64aed` | `#1411` nested-function scan isolation | 4 | no additional packaging row change |
| `6503b11e8114ec23c3ff2d42b59432b493861909` | `#1412` membership-guarded split-index suppression | 4 | no additional packaging row change |
| `f5a9c865b2b1e7b9c89f912b7feec5859a711020` | `#1413` divisor nonzero-requires inference | 4 | no additional packaging row change |
| `aefb1f8cc5a09e2112e082c46ec54d5f1db200b2` | `#1414` string-literal-call ensures extraction fix; includes `#1415` audit-lane contract-provenance separation | 4 | no packaging finding-row change |
| `9611ed96fe7c91460d654cfdab0441589ae1c127` | `#1417` exact translation, `#1418` list typing, `#1419` index guard inference | 4 defect rows unchanged; +1 encoding-gap diagnostic | the 4 defect/spec rows are identical; `#1417` exact translation unmasked one encoding-gap diagnostic for `_glibc_version_string` (an ensures clause that still fails to lower), which is a specification-extraction diagnostic rather than a defect finding |

The remaining packaging code rows are the EAFP/Mapping `_lookup_environment` row and the count/maxsplit `parse_wheel_filename` row. Thus the precision work removed several structural guard false positives, but it did not solve all host-language semantics. A controlled dateutil comparison at `bf8452229194fca92e44b9ffe60e34f653e64aed` versus `6503b11e8114ec23c3ff2d42b59432b493861909` reduced findings from 10 to 9: the `_handle_BYWEEKDAY` row was suppressed because the positive `'(' in wday` membership guard guarantees that `wday.split('(')` has a second component. That is the intended `#1412` precision improvement. The five-repository measurement set was rerun at `aefb1f8cc5a09e2112e082c46ec54d5f1db200b2`. Finding arrays, finding counts, SARIF bytes, verification-status distributions, and measurement/consumer-policy/migration exit codes were unchanged from the `f5a9c865` measurement set; migration execution candidate summaries, blocker lists, and generated skeleton hashes were also unchanged. The audit JSON bytes are not identical because `#1414` intentionally stops emitting incorrectly encoded ensures clauses for calls with string literal arguments; those clauses are instead represented as underspecified-intention detail. The top-level underspecified aggregate counts changed as follows: packaging `645 -> 663`, requests `313 -> 334`, click `561 -> 577`, urllib3 `584 -> 591`, and dateutil `351 -> 358`. That is a reporting reclassification inside specification extraction, not new defect evidence and not a findings increase. The five-repository measurement set was rerun at `9611ed96fe7c91460d654cfdab0441589ae1c127`, which includes `#1417` (exact mumei translation of Python return expressions in ensures emission), `#1418` (one-dimensional list params typed as mumei arrays), and `#1419` (index guard inference). Measured changes against the `aefb1f8` set:

- **Defect/spec finding rows unchanged in composition**: dateutil's 9 rows are the identical row set; requests, click, and urllib3 keep their single rows. packaging keeps its 4 defect/spec rows and gains one new encoding-gap diagnostic for `_glibc_version_string` (`failed to lower ensures clause` for a confstr/platform boolop expression). This is the same unmasking class observed in the py-01 specimen at `#1417`: exact translation surfaces previously hidden lowering gaps as honest diagnostics rather than dropping them. It is not a new defect finding and not a precision regression.
- **Verification distributions shifted toward more verified files** without any finding-row loss: requests `6 verified -> 8`, click `2 -> 3`, urllib3 `8 -> 11`, dateutil `2 -> 5` (of unchanged file counts); packaging's distribution is unchanged. This is consistent with exact translation, list typing, and index guard inference making more extracted contracts actually verifiable.
- **Exit codes unchanged** in both modes: measurement exits (packaging/requests/click/dateutil `0`, urllib3 `2`) and consumer-policy exits (packaging/dateutil `1`, requests/click `0`, urllib3 `2`) match the `aefb1f8` set.
- **Migration execution unchanged**: candidate counts and `blocked` states match (packaging 3, requests 1, click 1, urllib3 0, dateutil 8).
- **Underspecified aggregate counts increased again** as extraction detail reclassification continues: packaging `663 -> 734`, requests `334 -> 358`, click `577 -> 633`, urllib3 `591 -> 641`, dateutil `358 -> 416`. As with the `#1414` shift, this is reporting reclassification inside specification extraction, not new defect evidence.

The current counts above are the `9611ed96` measurements.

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
- urllib3: 0 candidates
- dateutil: 8 candidates, all `blocked`
- no candidate was `ready_for_human_review`; no candidate-level `operational_error` occurred
- every generated candidate's skeleton still had weak `requires: true` / `ensures: true` contracts

A weak `true/true` skeleton can pass generated-artifact certificate correspondence or Z3 re-verification while saying almost nothing about the host function. Such a result is only evidence that the generated contract artifact is internally checkable. It is not host semantic-equivalence proof and does not assess whether the contract is vacuous.

Most candidates also carried a blocker beginning `generated skeleton types do not faithfully represent host types:`; all eight dateutil candidates carried this blocker because their parameters or return types were unannotated. That means at least one host parameter or return annotation could not be represented faithfully in the generated skeleton. In these measurements, examples included `Mapping`/union/structured return types such as the packaging `environment` parameter and tuple-like return types. The blocker is a manual design signal: inspect the host type and write the contract/type mapping deliberately. It is not an operational CI failure, and it must not be hidden merely to make migration evidence look cleaner.

## Remaining adoption noise and review guidance

The current residual noise falls into four distinct buckets:

1. EAFP/Mapping noise: source can handle a lookup failure with `try`/`except KeyError`, while the model reports a sequence-style bounds counterexample that may not type-correctly represent the host key.
2. count/maxsplit noise: source validates a delimiter count and then uses `split(..., maxsplit)` in a way that guarantees component presence, but the detector does not model that arithmetic relation.
3. accurate specification-information rows: `spec precondition assumed` rows correctly identify missing or unenforced contracts, but they are not defect proofs and become noise if a consumer treats every row as a bug.
4. extraction/coverage rows: a `TYPE_CHECKING`-only or otherwise runtime-empty module can produce a no-atoms extraction row and exit `2` even when there are zero code findings. Treat that as an audit coverage limitation to triage, not as a source defect.

The correct response is not blanket baseline adoption. Review whether each active row is a true source issue, accepted repository policy, or a modeling limitation. A generated baseline entry should represent a deliberate policy decision for a specific fingerprint. Broadly suppressing rows because they are high-confidence or because CI should turn green would preserve detector noise as repository policy and could hide similar future true positives.
