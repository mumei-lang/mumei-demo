# Clock Authenticity Policy

Status: normative for every artifact in the chain-evidence ecosystem
(mumei proof certificates and execution logs, mumei-agent evidence packs,
mumei-demo chain evidence). Witnessing design context:
`docs/analysis/2026-11-30-chain-evidence-seam-inventory.md` seam R9.

Conventions: "must" is a hard requirement. "Producer" is whoever runs the
verification pipeline and writes the artifacts. "Consumer" is whoever
reads them later and decides what to trust.

## 1. What every timestamp in this ecosystem is

Every timestamp the chain carries — certificate `timestamp`, execution-log
`declared_at`, evidence-pack `produced_at`, witness records — is
**producer-declared wall-clock time**. It is written by the producer's own
machinery, on the producer's own machines, with no external time source
involved. Nothing in the generation path consults a trusted clock.

Consequences a consumer must internalize:

1. A timestamp is a **claim**, not evidence. It says what the producer
   asserts, never when anything actually happened.
2. An honest producer's timestamps are useful: they order artifacts within
   one pipeline, support freshness envelopes, and make sloppy forgery
   expensive. None of that elevates them to evidence of time.
3. A consistent adversarial producer can declare any timestamps whatsoever.
   No recomputation, replay, or digest check inside the producer-controlled
   world can detect a consistently re-clocked history. This is seam R9 and
   it is **structural**: producer-controlled computation alone cannot close
   it, and this policy does not pretend otherwise.

## 2. What consumers may and may not rely on

Consumers **may** rely on:

- **Internal consistency checks** as forgery-cost raisers: monotonicity of
  execution-log declared times against chain order, cross-artifact ordering
  (a certificate not postdating the last execution that could have produced it), key
  validity windows (`not_before`/`not_after` in the key registry),
  freshness envelopes. A violation is positive evidence of manipulation or
  corruption and must be surfaced, never silently tolerated.
- **Hash-chain ordering** in the execution log: entry N commits to entries
  0..N-1. Removal, rollback, insertion and reordering of entries are
  detected regardless of what the timestamps say — the chain order, not
  the declared times, is the ordering evidence.

Consumers **must not** rely on:

- Any timestamp as evidence that an artifact existed before a claimed time.
- Timestamp agreement across artifacts as evidence of honesty — consistency
  is necessary for honesty, never sufficient.
- Monotonicity as integrity evidence: it is a separate, weaker dimension
  reported beside — never merged into — hash-chain validity.

## 3. Producer requirements

Producers **must**:

1. Write strict RFC 3339 timestamps, UTC-normalized (`Z`) wherever the
   schema does not say otherwise.
2. Never backdate, never copy a timestamp forward into a regenerated
   artifact: regeneration writes a new honest timestamp, and the evidence
   chain carries the regeneration as new entries rather than replacement.
3. Treat clock consistency as a producer-side operational duty (single
   clock source per pipeline run, NTP-disciplined hosts). An honest
   producer whose clocks skimp may produce an apparent monotonicity
   inversion; the correct response is fixing the clock and re-running with
   new entries, not editing the log.

## 4. Verification requirements (implemented and planned)

| Check | Where | Status |
|---|---|---|
| Execution-log declared-time monotonicity vs chain order | `mumei execution-log verify-chain` (`time_inversions`, `time_unparseable`, `time_monotonicity_valid` in the chain report) | implemented (W1) |
| Cross-artifact time consistency (certificate within key validity window, pack/certificate ordering) | `scripts/verify_chain_evidence.py` time-consistency links | implemented (W1) |
| External witnessing of chain heads (weak, CI-anchored) | `witness.json` (schema `mumei-demo.chain-witness/v1`) binding the chain head to the producing GitHub Actions run; checker links `witness_record` (offline consistency, always) and `witness_external` (online run confirmation, `--online` only); the binding is printed into the CI run log, which GitHub keeps server-side | implemented (W2) |
| Trusted timestamping / transparency-log witnessing | separate trust decision | out of scope (W3) |

Monotonicity and consistency results are reported as **separate evidence
dimensions**, never folded into `chain_valid` or verdicts: hash-chain
integrity and declared-time consistency are independent claims, and
collapsing them would let a re-clocked honest history look tampered or a
consistently re-clocked forgery look clean.

## 5. Witness absence and grades

Witnessed time evidence may be absent (offline pipelines, air-gapped
runs). Absence is **never a verification failure**: it degrades the
time-authenticity grade of the evidence pack, and the degradation is
surfaced in the checker output. Consumers that need witnessed time must
treat its absence as a reason to discount time claims, not as a reason to
reject verdicts — verdicts never depend on time.

## 5a. The W2 weak witness: exact strength and limits

The witness record binds a chain head to the GitHub Actions run that
produced it. Its strength and its limits are exactly these:

- **What it proves when externally confirmed**: the witnessed run existed
  with the named commit, and the chain head was computed no later than
  the run's server-recorded lifetime — because the binding is printed
  into the run log during the run itself, and GitHub keeps run logs
  server-side. A producer regenerating history after the fact cannot
  backdate the binding into an already-finished run's log.
- **Limit — retention**: run logs and artifacts expire (GitHub retention
  policy). An expired witness degrades back to producer-declared; the
  degradation is honest and automatic.
- **Limit — deletion and force-push**: a producer with repository admin
  rights can delete runs or rewrite branches. The external anchor is
  only as strong as the platform's append-only-ness, which is weak.
  This is the accepted residual recorded in the chain checker's fixed
  `links_not_established` entry
  `witnessing_weak_ci_anchored_retention_and_force_push_limited`.
- **What it never affects**: verdicts, grades of correctness, cache
  keys. Witness absence or expiry degrades only the time-authenticity
  grade, per section 5.

## 5b. The W3 strong witness (RFC 3161 TSA): exact strength and limits

When `MUMEI_DEMO_TSA_URL` acquisition succeeds (default
`http://timestamp.digicert.com`), the evidence carries
`tsa-witness.json` + `tsa-witness.tsr`: an RFC 3161 timestamp token whose
message imprint is the chain head digest. Its strength and its limits are
exactly these:

- **What it proves**: the chain head existed no later than the token's
  `genTime` — assuming the named TSA's signing key and clock. This is a
  T2 named trust: the authority is identified by `tsa_url` in the witness
  metadata and its certificate chain is validated offline against a CA
  bundle (`--tsa-ca-bundle`, default the host system bundle). The token is
  self-contained evidence: verification needs no network, no TSA
  availability, no platform state.
- **Limit — no fork resistance**: the token says nothing about whether a
  different history was published elsewhere. A transparency-log witness
  (sigsum-style) would close this and is the documented upgrade path; the
  schema is extensible (`tsa_url` names the authority, further witness
  kinds can be added alongside).
- **Limit — transport is unauthenticated**: the request may travel over
  plain HTTP. This affects only availability and privacy of the request,
  never integrity — the token itself is signed, and a forged or
  MITM-substituted token fails offline verification.
- **Limit — TSA key compromise or mis-issuance**: if the authority signs
  backdated tokens, the time claim is worthless. The trust is named,
  bounded, and documented; nothing else in the verification depends on it.
- **Acquisition is best-effort**: network failure, TSA downtime or a
  missing openssl binary means no witness — the grade degrades exactly as
  in section 5, never fails. The checker treats absence as degradation and
  a present token that fails cryptographic verification as hard failure
  (positive evidence of forgery or corruption).
- **What it never affects**: verdicts, grades of correctness, cache keys —
  same as every witness grade.

## 6. Non-goals

- No trusted-clock dependency in any verification path. Verification must
  complete and mean the same thing regardless of what any clock says.
- No prevention of consistent forgery by policy text. The only closers for
  R9 are external witnesses (W2/W3); this policy governs everything short
  of them, honestly.
