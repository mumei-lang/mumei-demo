# Canonical layout spec — `mumei-demo.sigsum-policy/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Verifier-side sigsum trust policy, consumed by
`scripts/verify_chain_evidence.py` (`_load_sigsum_policy`). Verifier input,
never producer output.

## 2. Layout

Keys: `schema`, `log`, `witnesses`, `quorum`.

- `schema` — exactly `mumei-demo.sigsum-policy/v1`
- `log` — exactly `name`, `url`, `public_key` — the log identity
- `witnesses` — trusted witness entries, each named AND public-keyed: the
  names are not used for verification but make the trust decision auditable
  (T2-named-trust)
- `quorum` — required witness cosignature quorum

## 3. Binding and versioning notes

Unknown fields, wrong types, and an inconsistent quorum reject the policy
fail-closed: the verifier never silently falls back to a weaker trust
configuration. Absence of a policy means cryptographic verification is
skipped explicitly — never implicitly trusted.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch D.
