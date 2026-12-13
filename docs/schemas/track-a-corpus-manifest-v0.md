# Canonical layout spec — Track A real-OSS corpus manifest v0

Status: canonical. Registry-bound in `schemas/registry.json`. This document
binds exactly one schema:

- `mumei-demo.track-a-oss-corpus-manifest/v0`

Sole in-repo consumer: `scripts/track_a_adjudication.py` (`generate-packets`).
Digest-pin cross-verification: `tests/test_track_a_oss_audit_evidence.py`.

## 1. Trust boundary

The corpus manifest is producer-generated measurement metadata describing the
pinned Track A real-OSS static-audit corpus: which repositories, commits,
files, audit artifacts and lane restrictions the measurement ran over. It is
not measurement evidence of defect truth by itself, and it never establishes
detector accuracy, upstream correctness, absence of defects, exploitability,
adequacy, approval, semantic equivalence, or production acceptance. The lane
declarations (`llm_calls_permitted`, `target_code_executed`) are producer
attestations bounded by the pinned execution reports, not independent proof.

## 2. Producer and write semantics

No in-repo script generates this artifact. The corpus manifest is authored by
the Track A real-OSS static-audit measurement workflow and committed as pinned
historical evidence under `proofs/oss_audit_track_a_v075*/`. Historical
manifest bytes are immutable: a re-measurement authors a new manifest in a new
proof directory and pins its predecessor (`baseline_manifest_sha256`) rather
than editing the earlier bytes. `scripts/track_a_adjudication.py` is a pure
consumer and never writes, rewrites, or normalizes the corpus manifest. The
canonical encoding of the pinned artifacts is UTF-8 JSON with sorted keys,
two-space indentation and exactly one trailing newline.

## 3. Closed-world top-level layout

A canonical corpus manifest carries exactly these top-level keys, with
`baseline_manifest_sha256` present exactly in re-measurement generations:

- `schema` — exactly `mumei-demo.track-a-oss-corpus-manifest/v0`
- `lane` — exactly the string `deterministic_static_lane_no_llm`
- `llm_calls_permitted` — exactly `false`
- `target_code_executed` — exactly `false`
- `preregistration` — repository-relative pre-registration document path
- `toolchain` — object with exactly `mumei_commit_sha` and
  `mumei_agent_commit_sha`, each lowercase 40-hex
- `total_repositories` — positive integer count of distinct repositories
- `total_files` — positive integer count of corpus files across all runs
- `runs` — non-empty list of run objects, below
- `baseline_manifest_sha256` — lowercase 64-hex digest of the superseded
  baseline manifest bytes; present in re-measurement generations
  (`proofs/oss_audit_track_a_v075_post1728`), absent in the baseline
  generation (`proofs/oss_audit_track_a_v075`)

## 4. Closed-world run-object layout

Every `runs` entry in a canonical manifest has exactly these keys:

- `run_id` — non-empty machine-stable run identifier
- `repo` — `owner/repo` slug
- `url` — non-empty upstream repository URL
- `commit_sha` — lowercase 40-hex pinned commit
- `language` — non-empty language identifier
- `target_glob` — non-empty file-selection glob description
- `files` — list of repository-relative POSIX-style file paths (strings);
  no absolute path and no `..` component is admissible for consumption
- `file_count` — positive integer equal to `len(files)`
- `audit_json` — proof-dir-relative audit artifact filename
- `audit_json_sha256` — lowercase 64-hex digest of the audit artifact bytes
- `sarif_json` — proof-dir-relative SARIF artifact filename
- `sarif_json_sha256` — lowercase 64-hex digest of the SARIF artifact bytes

## 5. Consumer runtime validation (post-#890 hardening, exact)

`generate-packets` consumes the corpus manifest fail-closed:

1. **Strict JSON closure.** Every consumed input — the corpus manifest, each
   per-run audit artifact, the triage verdicts and each SARIF artifact — is
   parsed by `strict_json_loads_bytes`: UTF-8 decoding required, duplicate
   object keys rejected, `NaN`/`Infinity` literals rejected, and numeric
   literals that overflow to non-finite (for example `1e999`) rejected.
   Finite floats such as `1e308` are unaffected. Generated artifacts are
   verified to round-trip through the same strict parser before any write.
2. **Schema gate.** The top-level `schema` value must equal the schema
   literal exactly; anything else exits with a controlled error before any
   field is consumed.
3. **Structural validation before consumption**
   (`validate_corpus_structure`): the root must be an object; the `runs` key
   must be present and a list; every run must be an object carrying
   non-empty-string `run_id`/`repo`/`commit_sha`/`language`/`audit_json`/
   `sarif_json`, lowercase hex sha256 text in `audit_json_sha256`/
   `sarif_json_sha256`, and a string-list `files`. Violations are controlled
   validation problems — never uncaught `KeyError`/`AttributeError`
   tracebacks — and no artifacts are written.
4. **Digest binding.** Each run's audit and SARIF artifact bytes must exist
   in the proof directory and hash exactly to the pinned digests.
5. **Path and mapping closure.** Corpus file paths that are absolute or
   escape the pristine source checkout via `..` are rejected; every positive
   audit finding must map to exactly one corpus file.
6. **Validate-before-write, without cross-file atomicity.** Packets, answer
   key, adjudication manifest and verdict template are buffered in memory
   and written only after every validation gate passes: a **validation**
   failure writes nothing. This is **not** a transactional guarantee — the
   closure does not extend to write failures or cross-file atomicity. If a
   write itself fails or the process is interrupted partway through output
   emission, partial output may remain on disk. Output writes use
   write-once-or-identical semantics: a pre-existing file with differing
   bytes is a fail-closed conflict, but resolving one file's conflict does
   not roll back outputs already written for other files.

The consumer's structural validation is **consumption-driven, not
closed-world**: keys beyond the consumed subset (for example undocumented
top-level or run-level additions) are tolerated at runtime rather than
rejected. The closed-world layout of sections 3–4 is therefore enforced as a
documentation-plus-test cross-check over the canonical pinned artifacts, not
by consumer runtime rejection. This asymmetry is deliberate: the consumer
must keep reading historical pinned artifacts exactly as committed, while the
canonical layout pins what a conforming producer may emit.

## 6. Undocumented-key cross-check

The canonical pinned artifacts carry no keys outside the documented sets:
both `proofs/oss_audit_track_a_v075/corpus_manifest.json` and
`proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json` are
byte-pinned by digest in the execution reports, and the registry test suite
rejects any top-level or run-level key in those artifacts that this document
does not name. A producer change that adds a key must extend this document
and re-pin the registry in the same commit.
