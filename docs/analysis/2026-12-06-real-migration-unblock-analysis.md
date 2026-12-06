# Real migration candidate unblock analysis — 5-repo blocking classification and selection

Date: 2026-12-06. Analysis only — no implementation in this document.
Orchestrator task: classify blocking reasons across the pinned five-repo
small pure-Python migration candidate set, select the single candidate
closest to unblock, and enumerate its exact remaining gaps against the
golden-path vertical slice list. v0.7.4 readiness framing. Nothing here is
correctness, adequacy, approval, or semantic-equivalence evidence.

## 1. Blocking classification across the candidate set

Source of candidate inventory: `docs/analysis/2026-12-03-real-migration-candidate.md`
(pinned five-repository measurements in `docs/ADOPTION_EVIDENCE.md` —
packaging, requests, click, urllib3, dateutil; every machinery-generated
migration execution candidate was `blocked`).

Blocking reasons decompose into three classes (per orchestrator framing):

| class | meaning | candidates affected |
|---|---|---|
| **host type fidelity** | host types (unannotated params, tuples, frozensets, mappings, generics) have no faithful contract-language representation | `_ymd2ord` (unannotated year/month/day/return — RESOLVED by domain analysis), `parse_wheel_filename` (tuple/newtype/frozenset return), `LookupDict.__getattr__` (type variable), `_lookup_environment` (Mapping/union) |
| **semantic correspondence** | host semantics involve constructs outside the contract language: recursion, state/cache, object graphs, exception taxonomy, string/regex semantics, datetime tables | `DependencyGroupResolver._resolve` (recursion+cache), `ProgressBar.format_progress_line` (formatter state), `_find_trans` (transition tables, fold), `get_abbr` (closure/cache, byte slicing) |
| **extraction gap** | the generation machinery produces weak `true/true` skeletons regardless of how tractable the function is — the blocker is in extraction, not in the function | all candidates uniformly (machinery-level blocker) |

Key structural observation: the extraction gap is the *uniform* blocker, but
it is not the *binding* one for `_ymd2ord` — the vertical slice showed a
non-vacuous contract exists and is writable. For the other candidates the
host-type-fidelity and semantic-correspondence classes bind first: even a
perfect extraction machinery could not produce a faithful contract today.

## 2. Selection: `dateutil.tz._tzfile._CalendarOffset._ymd2ord`

Closest to unblock by a wide margin, because it is the only candidate whose
host-type-fidelity blocker has already been resolved by domain analysis
(integer-only proleptic Gregorian arithmetic, no objects, no exceptions, no
recursion) and whose vertical-slice assets substantially exist:
`scenarios/real_migration_ymd2ord/` carries a verified non-vacuous contract
(exact ordinal formula in `ensures`, not a skeleton), R1-R11 requirement
classification, seven pinned mutation controls (six rejecting, one recorded
accepted fidelity gap), deterministic host-observation fixtures, a consumer
re-check script, an evidence pack, and a `ready_for_human_review`-labeled
readiness report.

Why the roadmap still counts real-OSS readiness as 0: the existing slice
predates the full nine-part vertical definition, and several required
evidence elements are absent or partial (section 3). The readiness label in
the repository today is packaging-level readiness (inputs resolve, items
classified), not the slice-complete readiness the orchestrator's condition
requires.

## 3. Gap enumeration against the vertical slice list

| slice element | state | evidence |
|---|---|---|
| 1. critical function selection | DONE | `2026-12-03-real-migration-candidate.md` |
| 2. requirement discovery | DONE | `requirements.json` R1-R11, every requirement classified |
| 3. non-vacuous contract | DONE | `mumei/ymd2ord.mm` — exact ordinal formula, bounded domain 1970..9999 |
| 4. mutation/vacuity/counterexample attachment | PARTIAL | mutations: 7 pinned controls exist. **vacuity: no vacuity-control witness evidence exists** — the contract's non-vacuity is true by inspection but never machine-witnessed. counterexamples: mutation rejection evidence exists, but no counterexample extraction/per-requirement attachment |
| 5. failure classification | PARTIAL | decision packets exist only for R7/R10; the other requirements have no recorded failure/decision classification packets |
| 6. verify | DONE | scenario harness COMPLIANT (documented), consumer re-check reruns verify |
| 7. certificate | **MISSING** | no proof-certificate artifact (`mumei verify --proof-cert`) anywhere in the scenario or evidence pack |
| 8. consumer re-checkable evidence pack | PARTIAL | pack.json + verify_ymd2ord_evidence.py exist; pack does not include certificate/vacuity elements (they do not exist to include) |
| 9. readiness packaging | PARTIAL | readiness_report exists but reflects pre-certificate/pre-vacuity state; traceability linkage partial (2/7 formalized unlinked, 1 assumed unlinked, 1 rejected unlinked per readiness_report.coverage_by_status) |

## 4. Execution plan (slice-closure order)

1. **vacuity witness evidence** — vacuity-control artifacts for the contract
   (requires-satisfiability and ensures-non-vacuity witnesses), matching the
   iteration-2 vacuity semantics: raw values present when extraction
   succeeds, honest absence reasons otherwise.
2. **proof certificate** — `mumei verify --proof-cert` artifact pinned into
   the scenario and evidence pack, with the certificate-verification edge
   re-checked consumer-side.
3. **traceability linkage completion** — link or explicitly classify the
   unlinked requirements; never upgrade classification silently.
4. **failure/decision classification coverage** — decision packets or an
   equivalent closed-vocabulary classification for the requirements lacking
   one; vacuous classifications prohibited.
5. **readiness repackaging** — regenerate the readiness report so
   `ready_for_human_review` reflects the completed slice state, with every
   boundary unchanged (never approval, correctness, adequacy, or
   semantic-equivalence evidence).

## 5. Explicit prohibitions honored

No weak true/true skeleton anywhere in the closure path; no specification
weakening to pass proofs — any spec change is versioned evidence with
diff/reason/justification/approval state (the epoch-ordinal refinement
chain is the existing exemplar); no mutation-kill fabrication — insensitive
controls are recorded as accepted fidelity gaps, never hidden.
