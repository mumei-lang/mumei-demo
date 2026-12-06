# Canonical layout spec — `mumei-demo.reference-verification/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Reference verification metadata inside the CI evidence pack, written by
`scripts/build_ci_evidence_pack.py` as `verification.json`.

## 2. Layout

Top-level keys: `schema`, `reference_contract`, `proof_certificate`,
`verify_exit_code`, `verify_cert_exit_code`, `all_verified`, `atoms`.

- `schema` — exactly `mumei-demo.reference-verification/v1`
- `reference_contract` — exactly `reference/safe_divide.mm`
- `proof_certificate` — exactly `reference.proof.json` (pack-relative path)
- `verify_exit_code` / `verify_cert_exit_code` — verbatim exit codes of the
  verify and verify-cert recheck runs; a nonzero recheck exit aborts the
  pack build before this artifact is written
- `all_verified` — exactly boolean, `certificate.get("all_verified") is True`
  — never truthiness coercion
- `atoms` — per-atom entries with exactly `name`, `status`,
  `z3_check_result`, transcribed verbatim from the proof certificate

## 3. Binding and versioning notes

The consumer verifier (`scripts/verify_ci_evidence_pack.py`) requires
`all_verified` exactly true on both this metadata and the certificate, and
the pack manifest boundary must verbatim exclude host semantic equivalence
("not host-code semantic equivalence proof") and Python/.mm semantic
equivalence — a pack without those exclusions is not valid evidence.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch C.
