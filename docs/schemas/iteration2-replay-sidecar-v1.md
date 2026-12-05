# Canonical layout spec — `mumei-demo.iteration2-replay-sidecar/v1`

Status: canonical. Registry-bound in `schemas/registry.json`. Versioning rules
per `docs/analysis/2026-12-06-schema-registry-design.md` — a schema string is
permanently bound to one layout; incompatible changes bump the version, they
never mutate this document's layout meaning (supersession-not-rewrite).

## 1. Artifact identity

The replay sidecar tarball emitted by `scripts/package_iteration2_sidecar.py` —
one-issuance packaging of everything an independent consumer needs to exactly
replay every measured row of an iteration-2 round: executor binary bytes+pin,
pinned z3 runtime shared-library bytes+pin, per-row port bytes+digests, vacuity
control witness raw values, invocation contract, file inventory, reconciliation
helper, smoke-replay script.

## 2. Tarball layout

Flat root (no leading directory nesting beyond `./`): `executor/`, `z3-runtime/`,
`ports/`, `vacuity-witnesses/`, `replay_inputs/`, `sidecar_manifest.json`,
`inventory.json`, `smoke_replay.sh`. Executable bits preserved on executor and
scripts.

## 3. `sidecar_manifest.json` — per-row port entries

`ports` is an object keyed by `<defect_id>/run<n>`. Each entry carries:

- port file bytes references and sha256 digests (`sidecar_files`)
- **vacuity witness triple-state** — exactly one of:
  1. `vacuity_control_witness_raw_values` + `vacuity_control_witness_sha256` —
     present when witness extraction succeeded
  2. `vacuity_witness_absent_reason` with prefix `generation_refused` — the row
     was never measured; refusal is a first-class generation outcome
  3. `vacuity_witness_absent_reason` with prefix `extraction_not_established` —
     witness extraction was honestly impossible (e.g. `ensures_unsat` without
     `requires_witness` surface); the verbatim artifact extraction-failure
     reason follows the prefix

### Conditional witness semantics (canonical — round-6 consumer finding)

`witness_raw_values` is **required-when-extracted**, never unconditional:
witness extraction can be honestly impossible because of the input-space
structure itself, and in that case absence annotated with the verbatim
extraction-failure reason is first-class evidence. Absence of raw values
*without* either annotation is a packaging defect and consumer validators must
fail closed on it. An empty witness object is never emitted — presence means
extraction succeeded, absence plus annotation means it did not.

## 4. Invocation contract

argv `verify --json case.mm`, loader environment pinning `LD_LIBRARY_PATH` to
the bundled z3 runtime, timeout, clean temporary working directory. The
executor is dynamically linked — the z3 runtime bytes are part of the closure;
without them replay is open.

## 5. Binding and versioning notes

- bound to the final evidence bundle tarball digest at packaging time
- v1 was created because v0 covered two incompatible layouts (round-3 ad-hoc vs
  round-4 one-shot) — the motivating schema-versioning defect. v0 is frozen,
  never emitted again
- compatible additions (new optional entry fields) may keep v1 but must be
  recorded in this section's changelog:

### Changelog

- 2026-12-06: initial canonical spec, incorporating the round-6 conditional
  witness semantics as the definitive triple-state formulation
