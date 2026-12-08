# Pre-Registration: Real-OSS Audit Measurement & T7 C2 Independent Human Review Protocol (v0.7.5 P2)

- **Status:** Pre-registered (`not_yet_executed` — no measurement numbers are claimed in this document)
- **Roadmap reference:** [mumei#1713](https://github.com/mumei-lang/mumei/issues/1713) (P2: Real-OSS audit measurement & T7 C2 human review), [mumei#1712](https://github.com/mumei-lang/mumei/issues/1712) (v0.7.4 residual T7 C2 `not-measurable`)
- **Date:** 2026-12-08

> **Evidence boundary:** This document fixes the experimental design, inclusion
> criteria, outcome taxonomy, and independent re-verification requirements
> **before** running any new OSS corpus audit or human review session. No
> measured rates or verdicts are reported here. When execution reports are later
> published under `docs/analysis/`, each report must pin the SHA-256 of every
> raw artifact it derives numbers from.

---

## 1. Track A — Real-OSS Reproducible Audit Measurement

### 1.1 Objective

Extend evaluation beyond the planted-defect specimen corpus (50/171) to pinned
real-world open-source repositories, measuring:

1. **Confirmed defect rate** (`verified_defect_evidence` and human-triaged true positives)
2. **False positive rate** (triaged false alarms, reported separately per lane)
3. **Unsupported / inconclusive / environment-failure rates** (never folded into clean passes)
4. **Evidence-tier separation fidelity** (`verified_defect_evidence` vs `static_warning` vs `llm_hypothesis` vs `unverified_analysis_error`, aligned with `mumei-agent#1722` and `mumei-agent#1725`)

### 1.2 Pre-Registered Corpus Selection Rules

Before running any audit, the execution manifest (`corpus_manifest.json`) must
pin all of the following for every target repository:

- Canonical repository URL and **40-character commit SHA** (immutable snapshot; never floating `main`/`HEAD`)
- Target language (`rust`, `go`, `python`, `typescript`, `solidity`) and explicit file glob / exclusion list
- Exact `mumei` binary commit SHA and `mumei-agent` commit SHA
- Lane configuration:
  - **Static / deterministic lane** (mandatory baseline; zero LLM calls; fully reproducible offline)
  - **LLM-assisted lane** (optional, reported in a separate table with model ID, prompt template hash, and temperature; `llm_hypothesis` findings are never merged into `verified_defect_evidence` counts)

Target corpus size for the initial v0.7.5 cohort: **3–5 repositories** spanning
at least two languages supported by deterministic static audit rules (e.g., Go
resource/error handling and Rust/Python/TypeScript contract-extraction targets),
selected prior to inspecting Mumei's findings on those commits.

### 1.3 Outcome Taxonomy & Aggregation Rules

Every audited file/finding must be classified into exactly one mutually
exclusive bucket (matching C13 assurance taxonomy):

| Bucket | Definition |
|---|---|
| `true_positive_verified` | Finding backed by `verified_defect_evidence` and confirmed as a real defect on the pinned commit |
| `true_positive_static_warning` | Deterministic `static_warning` confirmed as a real defect or genuine hardening issue |
| `false_positive` | Finding refuted upon inspection of the pinned commit |
| `llm_hypothesis_unconfirmed` | LLM-lane finding without solver/static proof or human confirmation (never counted as a confirmed defect) |
| `unsupported_or_inconclusive` | Unsupported language construct, solver timeout/unknown, or parser limitation |
| `environment_or_budget_failure` | Toolchain error, missing dependency, or timeout budget exhaustion |

### 1.4 Independent Re-Verification Requirements

Every execution report produced under this protocol must include:

1. A dedicated **Digest-Pin Section** listing the exact `sha256` of:
   - `corpus_manifest.json`
   - Raw `mumei-agent audit --json` / SARIF outputs per repository
   - Triage adjudication table (`triage_verdicts.json`) with per-finding rationale and source line references
2. A deterministic recomputation command that derives every reported table count
   solely from the pinned raw artifacts without network access.

---

## 2. Track B — T7 C2 Independent Human Review Measurement

### 2.1 Objective

Resolve the `not-measurable` status of T7 C2 in
[mumei#1712](https://github.com/mumei-lang/mumei/issues/1712) by measuring real
human reviewer performance on Mumei specification-refinement and audit decision
packets (including outputs of `python -m agent refine-spec`,
`mumei.spec-refinement-decision/v0`, and `mumei-demo` decision packets).

### 2.2 Reviewer Independence & Blinding Rules

- **No synthetic or self-authored verdicts:** LLM-simulated reviews and author
  self-approvals do not satisfy T7 C2. Each packet must be reviewed by at least
  one human reviewer who did not author the candidate specification change.
- **Blinding:** Reviewers receive a standardized blinded packet containing:
  - Target source snippet and before/after `.mm` contracts
  - Failure classification and counterexample / static evidence
  - Z3 strength-comparison report (`mumei-agent.spec-strength/v1`)
  - Blinded packet ID (stripping ground-truth labels and stripping whether a
    candidate would have qualified for `auto_provisional`)
- **Explicit non-promotion check:** Any packet originating from an
  `auto_provisional` iteration must still go through the exact same human
  review protocol before being counted as `human_attested` / production-promotable.

### 2.3 Standardized Human Verdict Taxonomy

For each packet, the reviewer records:

1. **Verdict** (one of):
   - `approve_spec_change` — specification change is business-adequate and sound
   - `reject_spec_change` — specification change is wrong, overly restrictive, or masks a bug
   - `fix_implementation` — specification is right; implementation must change
   - `needs_more_context` — insufficient context in packet to decide safely
2. **Review duration** (wall-clock seconds from packet open to verdict submission)
3. **One-line rationale** and optional external reference (issue/PR URL)

### 2.4 Minimum Sample & Reporting Metrics

To move T7 C2 from `not-measurable` to `measured`:

- **Minimum cohort:** at least **10 blinded decision packets** covering at least
  3 distinct categories (`missing_assumption`, `weakening` negative control, and
  `implementation_bug` negative control)
- **Primary metrics** (recomputable from raw pinned verdict sheets):
  - Decision agreement with reference adjudication (reported separately for
    true guard additions vs. weakening/implementation-bug negative controls)
  - Median and p90 review time per packet
  - Rate of `needs_more_context` (measures decision-packet sufficiency)
  - Inter-rater agreement (Cohen's kappa / raw agreement) whenever >= 2
    independent reviewers evaluate the same packet subset

### 2.5 Digest-Pinning & Non-Fabrication Gate

- Raw blinded packet manifest (`packets_manifest.json`) and anonymized raw
  reviewer verdict files (`reviewer_verdicts_*.json`) must be archived with
  pinned SHA-256 digests in the resulting execution report.
- Until real human review sessions are conducted and archived under these rules,
  T7 C2 remains explicitly reported as `not-measurable`.
