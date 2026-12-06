# Canonical layout spec — `machine-tv-instruction-stream/v0`

Status: canonical. Not registry-discoverable: the literal carries no
`mumei-demo.` prefix (it is the consumer-contract schema of
`mumei-audit-consumer-pilot`'s interface manifest, #276), so the producer
registry's scan cannot inventory it — recorded here declaratively.

## 1. Artifact identity

Producer-side Machine-TV instruction-stream pilot artifact, written by
`scripts/generate_machine_tv_instruction_stream_pilot.py` as
`evidence/machine-tv/producer-instruction-stream.json`. Byte-level objdump
transcription of a real object compiled from a verified .mm source through
the pinned toolchain (.mm → llvm-ir → object → objdump decode).

## 2. Layout (consumer interface contract exact)

Required top-level keys: `schema`, `version`, `object_digest`, `byte_window`,
`isa_profile`, `instructions`, `outside_profile_reasons`, `boundary`.
Optional: `symbol_identity` — carries `function`, `toolchain`, and (from
pilot-2) `object_artifact`, the repository-relative path of the
content-addressed object bytes whose sha256 is exactly `object_digest`.

- `schema` — exactly `machine-tv-instruction-stream/v0`
- `object_digest` — sha256 of the object file bytes
- `byte_window` — `section`, `start_offset`, `byte_count`, `encoding`;
  `byte_count` must equal the sum of per-instruction `byte_count` values
  (reconstruction check)
- `instructions` — entries with `offset`, `byte_count`, `bytes_hex` (exactly
  2× byte_count hex chars), `mnemonic`, `operands_text`; undecodable bytes
  are recorded with mnemonic `decode_failure` and a verbatim entry in
  `outside_profile_reasons` — never silently dropped
- `outside_profile_reasons` — closed-vocabulary-adjacent reasons; empty
  array declares zero outside-profile observations
- closed comparison outcomes (consumer-side vocabulary): `agree`,
  `diverge`, `unknown`, `outside_profile`, `decode_failure`; semantics
  comparison is outside initial scope and producer code execution is
  prohibited consumer-side

## 3. Binding and versioning notes

Boundary verbatim: byte-level transcription only — never translation
correctness, hardware equivalence, semantic equivalence, ISA correctness,
adequacy, approval, defect absence, build provenance beyond the recorded
toolchain identity, or outcome-quality evidence.

## 4. Changelog

- v0 pilot-1 (2026-12-06): initial producer supply — consumer validation
  moves off not_established.
- v0 pilot-2 (2026-12-06): consumer blocking closure — compiled object bytes
  committed content-addressed at `evidence/machine-tv/objects/<digest>.o`;
  `symbol_identity.object_artifact` references the path. Consumer recomputes
  `object_digest` from committed bytes independently — no producer
  cooperation or re-execution required. Object bytes are byte-evidence, not
  correctness/provenance evidence beyond the recorded toolchain identity.

- v0 pilot-3 (2026-12-06): multi-specimen expansion — `producer-instruction-stream.json`
  (pilot_add, canonical consumer path) plus `producer-instruction-stream-mul.json`
  (arithmetic family: imul) and `producer-instruction-stream-max.json` (branch
  family: cmp + conditional jump). Each artifact keeps the same v0 schema and
  its own content-addressed object bytes. Memory-access family honestly
  deferred: the pilot-scope language surface lacks simple vec/array indexing,
  and no specimen is faked to claim coverage.
- v0 pilot-4 (2026-12-06): memory-access family resolved — the pilot-3 deferral
  was wrong about the language surface: `[i64]` array parameters with `arr[i]`
  indexing exist (std/list.mm) and compile to real memory operands.
  `producer-instruction-stream-load.json` records `pilot_load` (`arr[0]` read):
  8 instructions/17 bytes including a genuine memory dereference
  `mov (%rsi),%rax` plus the compiler-inserted bounds-check branch machinery
  (xor/test/jcc pairs). The deferral record above is kept verbatim — honest
  history, never rewritten.
