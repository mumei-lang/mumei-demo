# Canonical layout spec — `mumei-demo.layout-spec-manifest/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity and boundary

`schemas/layout-spec-manifest.json` enumerates the layout-spec bytes for
every schema ID in the committed registry. It is a handoff inventory, not
a JSON Schema, an artifact validator, or a compatibility verdict. The
digest of a file is its SHA-256 over the raw bytes, with no normalization.

## 2. Layout

| Key | Value |
| --- | --- |
| `schema` | Exactly `mumei-demo.layout-spec-manifest/v0`. |
| `registry` | The registry descriptor below. |
| `entries` | A nonempty array with exactly one row per registry ID, ordered lexicographically by `schema_id`. |

Registry descriptor:

| Key | Value |
| --- | --- |
| `path` | Exactly `schemas/registry.json`. |
| `sha256` | The registry file SHA-256, as 64 lowercase hex characters. |
| `bytes` | The registry file byte count, a nonnegative integer. |

Each entry has exactly these keys:

| Key | Value |
| --- | --- |
| `schema_id` | The versioned `mumei-demo.*` schema ID in the registry. |
| `layout_spec` | The same normalized repo-relative POSIX Markdown path under `docs/` as in that registry row. |
| `layout_spec_sha256` | The spec SHA-256, as 64 lowercase hex characters, equal to the registry row's pin. |
| `layout_spec_bytes` | The spec byte count, a nonnegative integer. |

The top-level and registry descriptor key sets are also exact. A shared
spec is repeated for each associated ID, with the same path, digest and
byte count. Active, deprecated and frozen entries are all included. The
manifest's own row pins this document, not the manifest JSON itself.

## 3. Generation and verification

`scripts/build_layout_spec_manifest.py` reads the registry as strict UTF-8
JSON. Duplicate object keys, floating-point and non-finite numbers, invalid
schema IDs, unexpected or missing keys, invalid metadata and duplicate IDs
are rejected. The registry must
pin every row, including the manifest schema itself. The script reads each
distinct spec once and verifies every registry pin against those bytes.
Contained paths, regular files and absence of symlinks are checked before
reading. Registry owner paths and registration commits are checked for
shape, not existence or Git history. The containment checks reject
pre-existing unsafe paths; they do not promise protection against concurrent
filesystem replacement.

Output is JSON with sorted keys and two-space indentation, encoded as
UTF-8 with a final LF and no timestamps or checkout-dependent fields.
Generation atomically replaces the fixed output only after validation.
`--check` performs the same derivation, does not write, and exits
nonzero if the committed output is missing, unreadable or byte-different.
The registry drift gate separately checks that the registry matches its
generator; the manifest generator does not rediscover schema IDs.

The consumer must pin the producer commit and the manifest bytes
independently, compare the manifest to the registry and actual spec bytes,
and match any claimed validator binding against its own expected digest.
Neither this manifest nor a successful drift check authenticates a producer
commit, establishes validator compatibility, or constitutes correctness,
adequacy, human approval, or production acceptance evidence.

## 4. Changelog

- v0: initial schema registry layout-spec handoff.
