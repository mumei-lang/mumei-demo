# Prompt-round-2 antecedent-vacuity reconstruction manifest v0

Schema literal: `mumei-demo.prompt-round2-antecedent-vacuity-reconstruction-manifest/v0`

Canonical artifact:
`docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/reconstruction-manifest.json`.

The manifest records a post-hoc offline reconstruction of negative-domain
mutation reports from the ten vendored prompt-round-2 result artifacts. It is
provenance and evidence-binding metadata only. It is not the original round-2
measurement and never claims correctness, semantic equivalence, defect absence,
or production acceptance.

Required top-level fields:

- `schema`: the schema literal above
- `created_at`: UTC timestamp
- `post_hoc_reconstruction`: must be `true`
- `llm_invocations`: must be `0`
- `measurement_script`: path, SHA-256, and byte length of the deterministic
  mutation script used
- `mumei_demo_execution_commit` and `mumei_demo_tracked_dirty_at_start`
- `verifier`: verifier path, SHA-256, byte length, version output, source
  commit/dirty state, and dynamically linked Z3 path/SHA-256/byte length/version
- `reference_corpus`: count, aggregate SHA-256, and per-case case/source hashes
  for the reference ports/specimen corpus read by the mutation script in
  addition to each vendored outcome artifact
- `runs`: exactly ten entries, one for each round 1-5 and arm A/B

Each `runs` entry binds:

- input artifact path, SHA-256, and byte length
- output mutation-report path, SHA-256, and byte length
- command, return code, start/finish timestamps, and wall time
- stdout digest/byte length
- stderr digest/byte length and, only when stderr bytes exist, the path of a
  committed stderr artifact

A consumer must be able to recompute every pinned SHA-256 and byte length from
the committed bytes. Empty stderr is represented by the empty byte-string
digest with byte length 0 and `path: null`; it does not require a zero-byte
artifact.
