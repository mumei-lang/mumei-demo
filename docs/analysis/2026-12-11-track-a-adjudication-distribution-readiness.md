# Track A real-OSS adjudication distribution readiness

Date: 2026-12-11
Status: reviewer distribution package generated and validated; human adjudication remains **not-measurable**
Pre-registration: `docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md`
Cohort input: `proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json`

## 1. Result

The pre-registered Track A reviewer distribution package was generated from the
exact pinned real-OSS cohort and validated successfully. The generated package
contains **29 blinded file-review packets** plus one empty blinded-verdict
template, for **30 zip members**. The pinned machine positive-row population
used only to construct the coordinator answer key remains **19 rows**.

No human review has been performed. No verdict sheet exists from this package,
no machine finding has been human-confirmed or human-refuted, and T7 C2 remains
`not-measurable`. Package generation is operational readiness evidence only.

## 2. Exact operational actions

1. Four upstream source checkouts were prepared as clean git worktrees at the
   exact pinned commits:

   | repository | pinned commit |
   |---|---|
   | `hashicorp/go-retryablehttp` | `7e8e6f42169e7dc20bf5af008698a6a06997b6e4` |
   | `urllib3/urllib3` | `90afd7d87cb348c16094cc24493971324be928a0` |
   | `dtolnay/semver` | `280ebcb6edac3aa4cdc545dbff8a26c5ac4861fe` |
   | `OpenZeppelin/openzeppelin-contracts` | `22300bec6ae0c8d514f7728afb3fd3a0e381e668` |

2. `scripts/track_a_adjudication.py generate-packets` accepted the pristine
   checkouts and reported `status=generated`, `review_units=29`, and
   `machine_positive_rows=19`.
3. `scripts/package_blinded_reviewer_distribution.py package --workflow track-a`
   revalidated the generated tree and wrote a deterministic reviewer zip. Its
   output was `status=validated`, `file_count=30`, and `zip_bytes=532979`.
4. Real-cohort packets, the coordinator manifest, the answer key, the package
   report, the digest inventory, and the reviewer zip were written only to
   owner-only private storage. They are not committed to this repository.

## 3. Validation outcome

The packaging report records all of the following as `passed`:

| validation | result |
|---|---|
| strict JSON parse | `passed` |
| closed-world schema and key scan | `passed` |
| input tree closed-layout scan | `passed` |
| private-string leakage scan | `passed` |
| symlink, path-traversal, and absolute-path policy | `passed` |
| empty human-judgment template | `passed` |

The zip uses stored members with fixed metadata (`1980-01-01T00:00:00Z`,
`create_system=0`, mode `0444`, no comments or extra fields). Its reviewer
layout is `packets/*.json` plus `blinded-verdicts-template.json`; it contains no
coordinator directory, answer key, producer triage file, machine finding rows,
or machine outcome counts.

## 4. Human-evidence boundary

This report does **not** measure detector accuracy. It does not establish true
positives, false positives, false negatives, upstream correctness, absence of
defects, adequacy, approval, productivity, outcome quality, semantic
equivalence, production acceptance, reviewer independence, reviewer humanity,
or honest operational blinding. The zip digest allows a recipient or coordinator
to confirm that a distributed copy is byte-identical to the validated package;
it does not prove that the recipient actually followed the blinding protocol.

Because blinded packet ordering and identifiers use a private random salt, the
exact zip cannot be reconstructed from public inputs alone. The digest pins in
this report are integrity pins for this generated instance, not a public
reconstruction procedure. That limitation is intentional: publishing the salt or
coordinator materials would weaken the operational blinding protocol. Moreover,
the package report and other generated private materials are not public bytes.
The generation and validation facts in this report are therefore producer-side
operational evidence with digest pinning, not consumer-independent inspection of
the private package contents or independent re-execution of the generation step.
A recipient can verify that a received zip matches the pinned digest, but that
check alone does not verify how the zip was produced.

The next blocking prerequisite is real independent human review. The coordinator
must distribute only the reviewer-safe zip and fresh copies of the empty verdict
template, while keeping the coordinator manifest, answer key, private salt,
producer triage input, source-packet generation directory, completed sheets, and
score outputs private. Automation, producer triage, rehearsal verdicts,
synthetic identities, and this package-generation evidence never satisfy the
human-adjudication gate.

## 5. Digest Pins

### 5.1 Generated private materials (digest-only public pins)

The byte rows below pin generated measurement materials without publishing
private bytes. Labels are stable artifact labels, not local filesystem paths.

| artifact | bytes | sha256 |
|---|---:|---|
| reviewer distribution zip (track-a-reviewer-distribution.zip) | 532979 | `6a48b7b3a4321d52be4e67edd837afd66737219d751829c9a77946f2d001b5bf` |
| reviewer distribution package report | 8891 | `9fbf061a83d7f31c6c5d4d48b6dde79aea6c204da93c81d65dc4cc0150940bbf` |
| private digest inventory | 987 | `80da5477d189d1efa2978d1989670a87a1d236aeefde23ea254d29d14ba8bd21` |
| coordinator manifest | 14800 | `1c999d7c010e9194250f8e64c956be46faef0b7dd00def5bb15a7c1384eed8c9` |
| coordinator answer key | 23920 | `073354b6c144cf551b62c4b527688f13e3a0047123f4281c0d9541790a507486` |
| empty blinded-verdict template zip member | 5863 | `0c6fc8d7fff94a5c80c5ba00cfe0ee545f377dff935cae0f50c3155864965fd8` |

### 5.2 Public pinned cohort inputs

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

### 5.3 Tooling and protocol inputs

These rows pin the exact historical input versions used for this generated
instance. They are fixed historical context, not a requirement that future
script or documentation revisions keep the same bytes.

| artifact | bytes | sha256 |
|---|---:|---|
| `scripts/track_a_adjudication.py` | 55220 | `9f9c71e1fc6e2f9f4c394ebb8b64c077787b575350bf98b4547177a913f5d42d` |
| `scripts/package_blinded_reviewer_distribution.py` | 48499 | `03a31a90d8c650af2a2d44a39bd26bf21b4a4e745b75d14c6f6c1f1d3724cc6a` |
| `docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md` | 14665 | `6bf28ce5174a5fb2396dc85da7ae5cc227d317a94beaa1f41d7e1f7084c604c8` |
