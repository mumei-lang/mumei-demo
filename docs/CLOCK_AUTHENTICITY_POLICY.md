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
  different history was published elsewhere. The sigsum transparency
  witness (section 5c) closes this when configured; the TSA witness
  remains the always-available time anchor that needs no operator key
  management.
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

## 5c. The sigsum transparency witness: fork resistance, exactly

When the operator configures `MUMEI_DEMO_SIGSUM_KEY` /
`MUMEI_DEMO_SIGSUM_LOG_KEY` (and optionally `MUMEI_DEMO_SIGSUM_LOG_URL`,
default `https://seasalp.glasklar.is`), the evidence carries
`sigsum-witness.json` + `sigsum-proof.txt`: a sigsum proof of public
logging binding the chain head to a witness-cosigned append-only
transparency log. Its strength and its limits are exactly these:

- **What it proves beyond the TSA witness — fork resistance**: the chain
  head is a leaf in a public append-only Merkle tree whose tree head is
  cosigned by a quorum of independent witnesses. A producer maintaining
  two divergent evidence chains must either log both publicly (visible
  to monitors — detection) or leave one fork without quorum backing
  (rejected by verifiers). This is the closer for the "no fork
  resistance" limit documented for W3, within the stated trust
  assumptions.
- **Trust is T2 named and verifier-owned**: the trusted log and witness
  keys, and the quorum, are verifier input supplied via `--sigsum-policy`
  (schema `mumei-demo.sigsum-policy/v1`) — never producer output, never
  an embedded default. Without a policy the checker runs structural
  checks only and says so explicitly; the trusted key set is never
  silently assumed. The producer-side log key is pinned by the operator,
  never discovered online.
- **Verification is fully offline**: the proof document (inclusion proof
  + cosigned tree head) travels with the evidence. No outbound
  connections, no log availability, no witness availability are needed
  at verify time — stronger in this respect than W2 and identical in
  shape to W3.
- **Limit — witness quorum compromise**: fork resistance holds only if
  fewer than the quorum threshold of trusted witnesses are compromised
  or colluding. Witnesses verify freshness and append-only-ness before
  cosigning; their failure modes are documented in the sigsum design,
  not reinvented here.
- **Monitoring completes the lane (S3, live)**: transparency detects
  rather than prevents, and detection requires watching the log for
  unexpected submissions under the submitter key.
  `scripts/sigsum_monitor.py` implements exactly that scan — any leaf
  carrying our key hash whose digest is absent from the expected
  registry is cryptographic evidence of key misuse — and
  `.github/workflows/sigsum-monitor.yml` runs it weekly against the
  live log with the noise design shared with other cron lanes
  (infrastructure failure warns and skips; genuine alerts fail the job
  and open a tracking issue). The log URL, submitter public key and
  log public key are public constants built into the lane; the
  `SIGSUM_MONITOR_*` repository variables remain as overrides (e.g.
  for a log migration). The producer registers every accepted
  submission into the committed `sigsum-expected-digests.txt`
  (registry custody, #463), so the monitor never false-alarms on our
  own legitimate submissions.
- **Limit — acquisition requires a DNS-registered rate-limit identity
  (measured, 2026-12-02)**: public sigsum logs rate-limit `add-leaf` by
  *domain*, where the domain is proven by a `Sigsum-Token` header — an
  Ed25519 signature over the log public key whose verification key is
  looked up in DNS (`_sigsum_v1.<domain>` TXT). Submissions without a
  DNS-registered key are rejected (`429 rate-limit for unknown domain
  exceeded`, measured against live seasalp). The token machinery is
  implemented offline: `scripts/sigsum_token.py` constructs and
  verifies tokens locally (pinned against the upstream documented test
  keypair, and emitting the zone-relative `_sigsum_v1 IN TXT "<hex>"`
  record line exactly as upstream `sigsum-token record` does) and
  `scripts/sigsum_witness.py` attaches the optional
  `MUMEI_DEMO_SIGSUM_TOKEN` value as the header on the add-leaf POST.
  When the token is configured, the operator also sets
  `MUMEI_DEMO_SIGSUM_TOKEN_PUBLIC_KEY` (the rate-limit *public* key —
  non-secret), and the token is cryptographically verified against it
  and the pinned log key before any network use: malformed,
  noncanonical, wrong-key and wrong-log-key tokens are rejected with
  zero requests emitted. Live acquisition remains dormant until the
  operator registers a domain, generates the rate-limit keypair
  (distinct from the leaf-signing key, per the upstream
  recommendation) and publishes the DNS record (mumei-demo#468);
  whether the wired header is accepted by the live log is unverified
  until that prerequisite is met. The token is a static, non-secret
  string, so no additional secret custody is needed beyond the
  rate-limit private key itself. All offline verification paths are
  unaffected.
- **Limit — availability at acquisition time**: submission and
  cosignature collection are online operations with a bounded budget
  (5 minutes). Log downtime, network failure or budget expiry degrades
  to `submission-only` or no witness at all — the grade degrades,
  never fails, exactly as in section 5.
- **Limit — submitter key custody**: the signing key proves the operator
  submitted this chain head; it does not prove the operator is honest.
  Key compromise lets an attacker submit fabricated chain heads
  publicly — visible to monitors, but valid to verifiers. Custody is an
  operator decision (S0), outside the evidence format.
- **What it never affects**: verdicts, grades of correctness, cache
  keys — same as every witness grade.

## 6. Non-goals

- No trusted-clock dependency in any verification path. Verification must
  complete and mean the same thing regardless of what any clock says.
- No prevention of consistent forgery by policy text. The only closers for
  R9 are external witnesses (W2/W3); this policy governs everything short
  of them, honestly.
