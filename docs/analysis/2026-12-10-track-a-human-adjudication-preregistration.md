# Track A real-OSS blinded human adjudication pre-registration

Date: 2026-12-10
Status: pre-registered measurement protocol; implementation/evidence workflow only, not executed human review
Related pre-registration: `docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md`
Cohort measurement input: `docs/analysis/2026-12-09-track-a-real-oss-static-audit-post1728.md`
Canonical artifact layouts: `docs/schemas/track-a-adjudication-family-v0.md`

## 1. Purpose

This pre-registration fixes how independent human reviewers adjudicate the
already pinned Track A real-OSS deterministic static-audit cohort. It exists to
replace producer triage as the source of human-attested true-positive and
false-positive labels.

This document does not execute review, does not recruit reviewers, and does not
make the cohort measured. The cohort becomes human-adjudication measured only
when real independent reviewers complete the protocol and their byte-pinned
verdict sheets score successfully. Automation output, rehearsal verdicts,
producer triage, self-review, or synthetic reviewer identities never satisfy
that gate.

## 2. Fixed cohort and units

The cohort is exactly the post-`mumei-agent#1728` pinned Track A corpus in
`proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json`:

| repository | commit | files |
|---|---:|---:|
| `hashicorp/go-retryablehttp` | `7e8e6f42169e7dc20bf5af008698a6a06997b6e4` | 4 |
| `urllib3/urllib3` | `90afd7d87cb348c16094cc24493971324be928a0` | 13 |
| `dtolnay/semver` | `280ebcb6edac3aa4cdc545dbff8a26c5ac4861fe` | 8 |
| `OpenZeppelin/openzeppelin-contracts` | `22300bec6ae0c8d514f7728afb3fd3a0e381e668` | 4 across 2 runs |

The review-unit population is all 29 manifest files. There is no sampling,
selection, removal, replacement, or expansion after machine outcomes, producer
triage, or reviewer outcomes are visible. The unit of blinded review is one
complete pinned source file. The positive-row population is every row in the
pinned deterministic audit artifacts whose `evidence_tier` is
`verified_defect_evidence` or `static_warning`; in this pinned input there are
19 such rows, all `verified_defect_evidence`.

## 3. Reviewer independence and blinding

A reviewer must be a human independent of the Mumei implementation, producer
triage, and other reviewers for this measurement. Reviewer identities are
recorded only as stable human pseudonyms. Automation rejects obvious synthetic
or automated identity tokens, but passing that lexical guardrail is not proof of
humanity.

Before completing the blinded stage, reviewers must not inspect:

- machine finding rows, machine outcome counts, evidence tiers or fingerprints;
- producer triage verdicts, categories, or rationales;
- the answer key or coordinator directory;
- another reviewer's verdicts or adjudications; or
- Mumei measurement artifacts or public discussion of the pinned findings,
  regardless of when those artifacts or discussions were created.

Reviewer packets contain only complete pinned file text, repo/commit/path
context, license notice, instructions, and boundary text. They intentionally do
contain repository identity; they do not contain machine-output content.
Blinding is therefore blindness to machine output and producer judgment, not
blindness to upstream project identity. Because the upstream projects and the
prior Mumei measurement artifacts are public, this blinding is procedural and
depends on reviewer independence and honesty; it is not cryptographic or
physically enforceable isolation. That limitation is part of the measurement
boundary and must be carried into any public report.

## 4. Exact review scope

Reviewers receive these instructions verbatim from each packet:

> Review this complete pinned source file independently, without using Mumei
> output, producer triage, or another reviewer's verdict. Report defects in the
> deterministic audit scope: arithmetic/bounds/overflow, unchecked arithmetic
> relying on unstated invariants, discarded errors, bounds/null dereference,
> resource lifecycle, reentrancy, CEI/access-control, and other concrete
> correctness or security defects you can justify from the pinned code.
> Style-only concerns and speculative hardening without a concrete failure
> condition are out of scope. Record a line or function whenever possible.

The reviewer may report zero or more defects per file. Each report has a
description, in-scope boolean, confidence (`certain` or `uncertain`), optional
line range/function/severity, and optional packet-level notes. Review duration
is recorded in seconds per file. The reviewer declares completion only after
all 29 file rows are complete.

## 5. Two-stage protocol

### Stage 1 — blinded file review

1. The coordinator generates private packets and an empty blinded verdict
   template with `scripts/track_a_adjudication.py generate-packets`. Generation
   must fail closed unless each supplied source checkout is a pristine git
   worktree at the exact pinned commit, with no uncommitted or untracked
   content.
2. Reviewer packet order is the lexicographic order of salted packet ids, not
   repository or machine-finding order. Reviewers receive only
   `reviewer/packets/*.json` and the empty blinded template.
3. A human reviewer independently completes every row and signs the completion
   declaration. No coordinator, agent, script, or model fills defect reports,
   durations, notes, or the declaration.
4. The completed sheet is copied byte-for-byte into coordinator-private
   storage and SHA-256 pinned before any machine finding is shown.

### Stage 2 — unblinded machine-finding adjudication

1. Only after a complete valid blinded sheet exists, the coordinator runs
   `generate-adjudication-template` for that reviewer.
2. The reviewer labels every machine positive row as exactly one of
   `confirmed_defect`, `not_a_defect`, or `uncertain`, with a non-empty human
   rationale.
3. For each of that reviewer's in-scope blinded defect reports, the reviewer
   labels machine visibility as `machine_detected` (a cited machine positive
   row represents the defect), `machine_missed` (no machine positive row
   represents it although it remains in the declared review scope),
   `out_of_scope` (on adjudication the report is outside the declared review
   scope), or `uncertain`; `machine_detected` must cite a machine positive
   fingerprint from the same packet.
4. The completed adjudication sheet is copied byte-for-byte and SHA-256 pinned.

## 6. Primary reviewer, replication, and disagreement

The minimum measured configuration is one independent primary reviewer. A
second or further independent reviewer is recommended and may be scored when
the same complete two-stage protocol is available. The primary reviewer is
declared at scoring time with `--primary-reviewer`; that choice must be made
before inspecting outcome rates. Primary metrics come only from the primary
reviewer.

No consensus arbitration is performed. Additional reviewers do not overwrite
the primary labels. Machine-finding raw agreement is reported across all
unordered reviewer pairs over overlapping adjudicated fingerprints as a
descriptive statistic only; it is not agreement about all true defects and does
not resolve disagreement.

## 7. Metric definitions fixed in advance

Let positive rows be the 19 machine positive rows.

- `decisive_positive_adjudications` = count labelled `confirmed_defect` plus
  count labelled `not_a_defect` by the primary reviewer.
- `human_attested_false_positive_rate` =
  `not_a_defect / decisive_positive_adjudications`, or null when the denominator
  is zero.
- `human_attested_positive_precision` =
  `confirmed_defect / decisive_positive_adjudications`, or null when the
  denominator is zero.
- `uncertain` rows are counted and reported, never silently converted to true
  or false positives.
- `machine_detection_rate_of_primary_human_defect_reports` =
  `machine_detected / (machine_detected + machine_missed)` over the primary
  reviewer's in-scope blinded defect reports, or null when the denominator is
  zero. `out_of_scope` and `uncertain` are excluded and reported.
- This detection rate is not recall over all defects in the universe. It is
  only representation of defects the primary blinded reviewer chose to report
  within the declared review scope.
- Review-time metrics are median, nearest-rank p90 (`ceil(0.9*n)`-th ascending
  duration), and total seconds across all 29 primary blinded rows.

## 8. Validity, invalidation, and operational failure

A sheet is invalid if coverage/order is incomplete, machine rows do not exactly
match the private answer key, durations are missing or non-positive, completion
is not declared, rationales are missing, references are invalid, or identity
fails the automated/synthetic guardrail. Invalid sheets are not scored as
measurement evidence.

If a reviewer reports exposure to machine output or producer triage before
completing the blinded stage, that reviewer's sheet is invalid. A replacement
independent reviewer may complete the protocol. The public report records the
count and reason class of invalidation without publishing private verdict bytes.

Before packets are distributed to any reviewer, generation defects may be fixed
and packets regenerated. After distribution, no cohort, instruction, metric,
schema, or outcome-definition change is permitted as part of this measurement.
A narrowly scoped implementation correction is permissible only if it does not
change already distributed packet bytes, answer-key rows, or metric semantics;
otherwise the measurement is invalidated and must be re-pre-registered.

## 9. Privacy and artifact handling

Generated real-cohort packets, answer keys, completed verdict sheets,
adjudication sheets, and score outputs are private measurement materials and
must not be committed to this public repository. Public reports may pin SHA-256
and byte lengths of those artifacts and may quote aggregate counts. They must
not publish reviewer-identifying information or answer-revealing private bytes.

The synthetic tests in `tests/test_track_a_adjudication.py` use invented
repositories and reviewer pseudonyms. They validate machinery only and are not
human evidence.

## 10. Operational command shape

These commands define the operational interfaces. Angle-bracketed values are
private local paths or freshly generated private salt, never repository secrets.

```bash
python3 scripts/track_a_adjudication.py generate-packets \
  --proof-dir proofs/oss_audit_track_a_v075_post1728 \
  --repo-source hashicorp/go-retryablehttp=<pristine-checkout> \
  --repo-source urllib3/urllib3=<pristine-checkout> \
  --repo-source dtolnay/semver=<pristine-checkout> \
  --repo-source OpenZeppelin/openzeppelin-contracts=<pristine-checkout> \
  --output-dir <private-output-dir> \
  --salt <fresh-private-lowercase-hex-at-least-32-chars>

python3 scripts/package_blinded_reviewer_distribution.py package \
  --workflow track-a \
  --input-dir <private-output-dir> \
  --output-zip <private-reviewer-distribution.zip> \
  --report-out <private-reviewer-distribution-report.json> \
  --private-inventory-out <private-coordinator-digest-inventory.json>

python3 scripts/track_a_adjudication.py generate-adjudication-template \
  --coordinator-dir <private-output-dir>/coordinator \
  --blinded-verdicts <completed-blinded-sheet.json> \
  --output <private-unblinded-adjudication-template.json>

python3 scripts/track_a_adjudication.py score \
  --coordinator-dir <private-output-dir>/coordinator \
  --primary-reviewer <primary-pseudonym> \
  --blinded-verdicts <completed-blinded-sheet.json> \
  --adjudications <completed-adjudication-sheet.json> \
  --output <private-score.json>
```

The packaging step rechecks the pinned producer-triage input as a private
leakage oracle. Keep `<proof-dir>/triage_verdicts.json` available at the exact
path recorded in the coordinator manifest until packaging has completed; it is
still never distributed to reviewers.

## 11. Evidence boundary

A successful score means only that this finite pre-registered protocol was
completed for this finite pinned cohort and that the resulting labels satisfy
the schema. It does not establish universal detector accuracy, upstream
correctness, semantic equivalence, absence of defects, adequacy, approval,
productivity, outcome quality, production acceptance, or correctness of the
Mumei verifier.

## 12. Digest pins of measurement inputs

These are the raw input artifacts from which cohort membership and positive-row
counts are derived. SHA-256 was computed over exact committed bytes.

| artifact | bytes | sha256 |
|---|---:|---|
| `proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json` | 4724 | `0c5e42041ccac776ccf555c8134de5fd48a94b84da0e558a82a97db5f974ff1d` |
| `proofs/oss_audit_track_a_v075_post1728/triage_verdicts.json` | 11908 | `1dac0ea2ef3aeb59f7334dea503e9dd9b97550ef20a55c79a3c3fd100b439b21` |
| `proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.audit.json` | 58316 | `da8e60081dd30011ea1ebe6ece2178ebf8b4d2b0ace6e0d22489aedb5039a602` |
| `proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.sarif.json` | 3036 | `691b20b5fb76eaa8624dab03f1809ae95b9f9794a2e697fbd7f517e4f0947128` |
| `proofs/oss_audit_track_a_v075_post1728/urllib3_util.audit.json` | 270853 | `acc1cdbf1830baaad391aff720b676c36959f60449755eaf6c7c8e085f5224ef` |
| `proofs/oss_audit_track_a_v075_post1728/urllib3_util.sarif.json` | 2198 | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075_post1728/semver_src.audit.json` | 102580 | `afbf65d19400bbe9e165ab0f5b476be9f201ca4a5e10e85ba90c28c95484cfd3` |
| `proofs/oss_audit_track_a_v075_post1728/semver_src.sarif.json` | 2198 | `9b6d4e2578953601c6c35fef8fec43fd3377eb328120cef94d075245523472a6` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.audit.json` | 153526 | `f1121baccb5762b5d882f4e3c7a3c3423012aef71d85b9d3b7b2e3aac6e1290b` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.sarif.json` | 17089 | `887c39710e450a8728f37c703a1ea0a17e37a30f7003086c40540bc209ff3354` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.audit.json` | 17578 | `ea453e7491e46bea15a2dd5033fd09c0769ff8de46256937c32d0c6f1dd191b3` |
| `proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.sarif.json` | 3027 | `2a2625852f8dd2e571c77a10fb1281aa72afc24a9c43eb4c318b89dba3c0a826` |

`triage_verdicts.json` is pinned only as a byte-exact excluded/provenance input
used to verify the private generation context. Producer triage remains forbidden
as human truth and is not shown to reviewers.
