# `mumei-demo.oss-positive-control-target-manifest/v0`

Schema for a pre-registered real-OSS positive-control target manifest. The
manifest freezes target selection, immutable upstream commits, exact input file
pins, lane restrictions, toolchain pins, positive-control semantics, and the
permitted execution artifact set before any Mumei audit output is inspected.

This is producer-generated protocol metadata only. It is not measurement
evidence and not independent proof of correctness, defect presence, defect
absence, exploitability, analyzer performance, adequacy, approval, semantic
equivalence, or production acceptance.

## Closed-world shape

Exactly these top-level keys are required and no others are permitted:

- `schema` — exactly `mumei-demo.oss-positive-control-target-manifest/v0`
- `cohort_id` — non-empty cohort identifier
- `registration_status` — exactly `pre_registered`
- `preregistration` — repository-relative pre-registration document path
- `selection` — selection provenance object
- `lane` — lane restriction object
- `toolchain` — pinned verifier/toolchain object
- `positive_control` — known-defect semantic object
- `targets` — exactly the pre-registered target snapshots
- `license_file` — redistributed upstream license artifact pin
- `artifact_policy` — closed artifact-set policy object

`selection` has exactly:

- `selected_by` — non-empty selector identity class
- `selection_date` — ISO calendar date
- `selection_before_mumei_findings` — boolean
- `mumei_audit_run_before_selection` — boolean
- `candidate_screening_note` — non-empty boundary note

`lane` has exactly:

- `lane_id` — non-empty lane identifier
- `llm_calls_permitted` — boolean
- `target_code_executed` — boolean
- `network_exploit_or_server_execution_permitted` — boolean
- `required_unset_env` — array of environment variable names
- `required_empty_env` — array of environment variable names
- `required_env_assignments` — object of exact environment variable assignments
- `forbidden_flags` — array of CLI flags

`toolchain` has exactly:

- `mumei_commit_sha` — full lowercase hex commit
- `mumei_binary_sha256` — lowercase SHA-256 hex digest
- `mumei_version` — non-empty version string
- `mumei_agent_commit_sha` — full lowercase hex commit
- `mumei_agent_uv_lock_sha256` — lowercase SHA-256 hex digest of pinned `uv.lock`
- `mumei_agent_pyproject_sha256` — lowercase SHA-256 hex digest of pinned `pyproject.toml`
- `python_version` — exact Python version string

`positive_control` has exactly:

- `advisory` — object with exactly `cve`, `ghsa`, `pysec`, and `cwe`
- `counting_unit` — non-empty machine-stable counting unit
- `semantic_signature` — non-empty human-reviewable defect signature
- `candidate_match_terms` — array of non-empty strings
- `confirmation_requires_independent_human` — boolean

Each target entry has exactly:

- `run_id` — non-empty run identifier unique within the manifest
- `role` — one of `vulnerable_positive_control` or `patched_negative_control`
- `repo` — non-empty owner/repository name
- `url` — canonical HTTPS repository URL
- `tag` — non-empty upstream tag
- `commit_sha` — full lowercase hex commit
- `language` — non-empty source language
- `target_glob` — non-empty explicit target glob
- `files` — non-empty array of exact input file pins

Each input file pin has exactly:

- `path` — repository-relative POSIX path
- `bytes` — non-negative integer byte count
- `sha256` — lowercase SHA-256 hex digest of exact file bytes
- `git_blob_sha1` — full lowercase hex upstream git blob object id

`license_file` has exactly `path`, `bytes`, `sha256`, `git_blob_sha1`,
`source_commit`, and `source_path`. The pin fields use the same representation
rules as an input file pin; `source_commit` and `source_path` identify the
upstream object from which the redistributed license bytes were copied.

`artifact_policy` has exactly:

- `root` — repository-relative artifact root
- `input_snapshot_manifest` — input snapshot manifest filename
- `run_manifest` — run manifest filename
- `triage_verdicts` — adjudication artifact filename
- `runs` — array of per-run artifact names
- `exact_execution_files` — exact closed set of files permitted in the artifact
  root after execution

Each artifact-policy run has exactly `run_id`, `input_dir`, `audit_json`,
`sarif_json`, `stdout`, and `stderr`.

The Starlette producer-side evidence validator checks the lexical artifact
root, its ancestors, and the complete tree before opening evidence. Only the
pre-registered input directories and regular files are allowed; symlinks
(including dangling links) and non-regular entries are rejected. An optional
execution report must also be a regular file with no symlink component.
Execution JSON is strict UTF-8 and rejects duplicate object keys and
non-finite numbers. Containment, read, and parse failures do not establish
evidence. The preflight checks a stable tree; it does not guarantee
containment if another process modifies the tree concurrently.

## Measurement boundary

The manifest may freeze what may be measured and how outputs must be classified.
It does not itself establish that a measurement ran, that target bytes were
actually used, that the known defect is present or absent, or that any machine
finding is true or false. Those claims require the separately pinned execution
artifacts and the independent human adjudication required by the
pre-registration.
