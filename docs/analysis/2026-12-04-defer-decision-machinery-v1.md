# defer decision machinery v1 — design and implementation

Date: 2026-12-04. Design + machinery-only implementation for `defer` decisions
(rehearsal fixture + negative-heavy tests). **Never applied to real P6 or any
real lane row** — the fixture is explicitly synthetic.

## The problem

Pre-v1, `defer` in `apply_ingested_decision.py` was a bare no-op with an
unconditional `refinement_actions` entry written **before** re-validation —
violating the unified pass gate (no decision effect without measured+success
verification). Packet disposition was undocumented: nothing said whether a
defer consumes the packet (making future decisions impossible) or retains it.

## Design decisions (with alternatives considered)

1. **Row bytes unchanged — no hidden mutation, proven independently.**
   Alternative considered: recording the deferral in the row's
   `business_decision` field (byte-exact machinery). Rejected: a deferral is
   the *absence* of a status decision — writing it into readiness inputs would
   both mutate open-row evidence for a non-event and flirt with the
   decision-provenance laundering guard. The defer record lives in the
   application artifact (evidence chain), and the no-op is checked by a
   producer-local byte-diff (`copy_mutation_proof`) — see the round-2 correction
   below for why the first byproduct-excluding design was replaced.
2. **Unified pass gate extended to defer.** The defer effect
   (`defer.established: true`) is recorded only when re-validation is measured
   AND verifier success. On failure/unparseable/absent verification the
   artifact honestly records `established: false` with the reason in
   `refinement_actions` — the row stays open regardless (it never closed).
   Rationale: a deferral recorded on top of a broken spec state would be
   decision evidence divorced from the measured state it defers *about*.
3. **Packet retained open** (`packet_disposition: "retained_open"`). A defer
   never consumes, retires, or supersedes the packet — the exact same packet
   bytes remain live for a future accept/reject/narrow_domain/reformulate.
   Alternative considered: packet supersession (re-issuing a defer-marked
   packet). Rejected: it adds cascade churn for zero state change and creates
   a re-issuance trust question. Repeated defers are harmless — no lane state
   changes, so idempotent re-deferral carries no laundering risk. Future-compat
   is pinned by `test_future_accept_still_possible_after_defer`.
4. **Openness stays honest**: `readiness_diff.before_open_rows == after_open_rows`,
   the deferred row present in both — readiness surfaces never drop the row.
5. **Boundary**: the defer is a business/domain decision record only — never
   correctness/approval/adequacy/semantic-equivalence evidence; pinned by
   vocabulary scan and exact `semantics` text.

## Negative-heavy coverage (16 tests)

Verifier-failure and unparseable-output gate probes; smuggled `affected_rows`
non-reclassification; byte-identical after-state; independent mutation proof;
real-lane-untouched digest equality; future-accept compatibility; fixture
honesty (explicitly synthetic, digest self-verification, real lane untouched
by rehearsal — P6 stays open, packet live).

## What this does NOT do

- No real-lane application: rehearsal fixture only (`rehearsal/payment-ledger-p6-defer/`).
- No packet regeneration, no cascade interaction: defer changes zero lane
  bytes, so no cascade exists to regenerate — stated explicitly rather than
  implied.
- consumer-pilot untouched; no human decision posted anywhere.

## Review-driven correction (round 2 — blocking)

The first revision excluded `mumei/cross_spec.json`/`mumei/report.json` from
mutation classification **by name**. That was not fail-closed: the machinery is
generic, and a future lane tracking same-named files as real inputs could hide
tampering or deletion behind the "verifier byproduct" label. Corrected design:

1. **Name-blind classification.** `_classify_copy_mutations` is a pure function:
   every pre-existing input file modified or deleted is a mutation with zero
   exceptions, whatever its name. Additions are reported under the
   provenance-neutral key `copy_additions` — bytes alone cannot establish what
   generated a file, so the machinery never asserts a provenance it cannot prove
   (the `verifier_generated_*` naming was removed for the same reason).
2. **Measurement isolation instead of classification loopholes.** A defer never
   edits specs, so re-validation now runs in a throwaway copy of `mumei/`.
   Verifier build artifacts land there and never enter the state copy — the
   proof needs no byproduct carve-out at all: any `files_changed`/`copy_additions`
   entry is a real pipeline anomaly, never measurement noise. This also makes
   `files_changed == []` and `copy_additions == []` universally assertable,
   independent of worktree dirtiness.
3. **Honest evidence nature.** The proof is a *producer-local pipeline
   self-check*, never independent consumer verification — stated verbatim in the
   artifact (`nature`). Both full digest manifests (`input_manifest`/
   `after_manifest`) are pinned so a consumer can recompute the same diff and
   check internal consistency, or re-run the pipeline from the fixture.
4. **Negative + structural pins**: byproduct-named input mutation and deletion
   must classify as mutations (pure-function tests); the classifier body is
   scanned for filename literals/exemption logic; artifact keys must not assert
   unprovable provenance.

Defect lesson: an exclusion introduced to reduce noise became a hiding place —
the correct fix was eliminating the noise at its source (measurement isolation),
not carving exceptions into the checker.
