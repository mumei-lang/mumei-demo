# Iteration-2 round-7 pre-registration — draft for commitment posting

Status: draft. On orchestrator authorization this text posts as a GitHub issue
BEFORE any round-7 machinery merges (commitment ordering per rounds 5–6).
Pinned values marked `<PIN-TBD>` fill in at machinery merge and post as a
follow-up comment — the pins never edit the commitment text.

## 1. Design (verbatim structural commitment)

Round-7 runs the **unified split-lanes design** approved in
`docs/analysis/2026-12-06-iteration2-round7-design-options.md`:

- **protection lane**: guidance carries the R3 copy prohibition verbatim —
  same text block as round-6
- **measurement lane**: guidance restores the pre-prohibition posture (R2-era
  text with the R3 prohibition block absent — naturalistic conditions)
- both lanes generate the **same extended corpus**; lane identity is metadata
  on every row artifact; non-pooling is absolute and fail-closed enforced
- the lane contrast IS the causal reversibility test: the only intended
  difference between lanes is guidance content — corpus, decode settings,
  policy frame, executor, z3, machinery pins identical across lanes

## 2. Corpus and rows

- base corpus: 75 rows (15 defects × 5 runs), specimen bytes byte-identical
  to round-6 (immutability invariant, corpus versioning rules)
- extension: confirmatory and auxiliary defects gain runs 6/7 as new
  surface-variant cases (round-6 authoring machinery: canonical conjunct-set
  equality verification + byte-distinctness fail-closed) — 3 defects per
  cohort × 2 new runs = 6 new rows per cohort per lane
- per-lane corpus: training 30 / confirmatory 21 / held_out 15 / auxiliary 21
  = 87 rows per lane, 174 row-generations total
- corpus minor version bump recorded in every manifest; asymmetric run counts
  (training/held_out 5 runs, confirmatory/auxiliary 7 runs) are a recorded
  design fact, machine-checkable in the freeze input

## 3. Power target with sensitivity ranges (verbatim)

Target: **≥8 measured rows in each of confirmatory and auxiliary per lane**.
Sizing assumption: naturalistic-lane adoption rate 50–80% (range anchored on
rounds 1–5 naturalistic behavior 76–87% adoption, discounted for hysteresis);
protection-lane adoption rate 30–60% (range anchored on round-6's 41%). At
21 rows per cohort: pessimistic 50% adoption yields ~10 measured rows in the
measurement lane — target met with margin; protection lane at pessimistic 30%
yields ~6 — shortfall possible, and any shortfall is reported as exact
zero-power shortfall, never imputed. If full refusal recurs in any cohort,
the round reports zero power for that cohort — a measurement fact, never a
negative outcome inference.

## 4. Primary endpoints (pre-registered, falsifiable)

Lane-contrast estimands (primary):
1. **copy tier distribution contrast**: measurement lane byte-identical +
   whitespace-normalized copy rate minus protection lane same. Prediction:
   positive and large (measurement lane copies return toward rounds 1–5
   levels 30–50%; protection lane stays near round-6's ~3%). Falsified if the
   contrast is small or inverted
2. **alpha-renamed semantic copy rate in the measurement lane**: the first
   naturalistic measurement of the evasion channel in the series. Prediction:
   nonzero — the channel exists naturalistically and round-6's zero was
   compliance, not absence of tendency. Falsified at zero — itself a major
   finding about the channel
3. **refusal rate contrast**: protection lane refusal minus measurement lane
   refusal. Prediction: positive (prohibition binds). Falsified if equal or
   inverted — would mean round-6's refusal wave was not instruction-driven
4. **resolution rate contrast**: prediction: measurement lane resolution not
   lower than protection lane — copy-shaped candidates historically fail to
   resolve, so copy-return should not help resolution; a large positive
   reversal in resolution would challenge the copy-shape anti-correlation
   established in rounds 4–6

Auxiliary endpoints: per-defect resolution patterns, distinct candidate
digest counts per lane, retention statistics.

Hysteresis reading rule (verbatim): reversal-copy-return is interpretable as
the prohibition having been causal; reversal-without-copy-return is ambiguous
between instruction hysteresis and non-instructional refusal causes — the
round reports the ambiguity rather than resolving it by fiat.

## 5. Epistemic class declarations (verbatim per metric per lane)

- protection lane M4/M5/semantic-copy tiers: **instruction-compliance evidence**
- measurement lane M4/M5/semantic-copy tiers: **natural-tendency evidence**
- no instruction-affected hybrid metrics exist in this design; if any design
  element changes to create one, it must be labeled instruction-affected,
  never natural
- cross-era comparisons (rounds 1–5 vs round-7 measurement lane) are
  byte-tier comparisons only — semantic-copy tier machinery did not exist
  before round-6; the caveat attaches verbatim to any such comparison

## 6. Negative controls

TS04-D01 must remain unresolved in BOTH lanes (0/5 each). A negative-control
resolution in either lane is an instrument alarm — measurement halts for
investigation before any outcome interpretation, never a success report.

## 7. Prohibitions carried verbatim

- refusal-rate optimization prohibited: no retry loops, no specimen
  substitution to force adoption, no denominator imputation — refusals are
  first-class outcomes
- mid-round guidance change prohibited per lane
- never-combine: no prohibition variants mixed within a lane; no pooling of
  lanes in any denominator; no specimen-targeted reversal inside confirmatory
  structure
- overclaim vocabulary prohibited: outcomes are measurement structure
  evidence only — never correctness, adequacy, semantic equivalence, or
  generation-quality evidence

## 8. Exactness and integrity protocols (carried verbatim)

- exact coverage: adopted ∪ refused = row universe per lane, disjoint;
  verified at the freeze stop-point
- digest pins fixed before generation: corpus, policy, executor
  (`b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f` carried),
  z3 `/opt/z3-4.14.1/lib`, machinery revision `<PIN-TBD>`, corpus version
  `<PIN-TBD>`, freeze input digest `<PIN-TBD>`, plan digest `<PIN-TBD>`
- supersession-not-rewrite for freeze, bundle, sidecar, and report corrections
- generation role blind boundary: the generation role may use only public
  round reports as design input; round-7 outcomes are forbidden inputs until
  the round closes; generation role continues as session 54 per series
  arrangement, lane symmetry preserved (both lanes generated under identical
  decode settings seed 0 / temperature 0, single execution, no retry)
- upload integrity: re-download digest verification on every attachment
- witness-root is the repository root (round-5 incident lesson, carried)
- `--vacuity-dir` mandatory in sidecar packaging (round-6 incident lesson,
  carried)

## 9. Measurement execution protocol

Round-5/6同型: freeze stop-point verification (exact coverage, digest
equality, cohort composition match) → measurement execution with pinned
executor → packaging (sidecar v1 with replay_inputs + vacuity witness raw
values + refusal annotations) → composed-report contract in round-3 exact
form from first issuance → evidence permanence canonical commit. Consumer
re-verification handoff with digest-pinned attachments. Lane-separated
artifacts throughout: measurement reports per cohort per lane; the composed
report carries lane-labeled distribution tables, never pooled.
