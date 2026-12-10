# Canonical layout spec — blinded reviewer distribution packaging v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document binds:

- `mumei-demo.reviewer-distribution-package-report/v0`
- `mumei-demo.reviewer-distribution-private-inventory/v0`

Producer/validator: `scripts/package_blinded_reviewer_distribution.py`.

## 1. Trust boundary

This family packages already generated blinded reviewer artifacts. It does not
generate human review, fill verdicts, infer reviewer independence, or treat
machine findings or producer triage as truth. Validation is a packaging gate:
it checks closed workflow layouts, strict JSON, schema shape, digest pins,
empty human-judgment templates, and known private-string leakage. Passing the
gate does not prove that operational blinding was honestly maintained.

The reviewer zip contains only blinded review packets and the empty verdict
template for the selected workflow. Coordinator manifests, answer keys, seeds,
salts, cohorts, producer triage, machine-positive rows, unblinded adjudication
material, completed verdicts, and private artifact bytes are never zip members.

## 2. Reviewer zip canonical form

The zip is deterministic and byte-reproducible for unchanged input bytes and
unchanged packager implementation:

- member paths are normalized relative POSIX paths; absolute paths, `.`/`..`
  components, empty components, and backslashes are forbidden;
- members are written exactly once in lexicographic path order;
- Track A members are `packets/<packet-id>.json` plus
  `blinded-verdicts-template.json`;
- T7 C2 members are `packets/<packet-id>.json` plus
  `verdict_sheet_template.json`;
- compression is `ZIP_STORED` so packet bytes are embedded without a
  compressor-version dependency;
- every member uses fixed timestamp `1980-01-01T00:00:00Z`, `create_system=0`,
  fixed mode `0444`, and no member comment or extra field;
- the archive comment is empty.

The packager rejects symlink inputs, missing files, unexpected files in the
workflow output tree, oversized artifacts, non-UTF-8 JSON, duplicate JSON keys,
non-standard JSON numeric constants, lone Unicode surrogates, non-object artifacts, digest mismatch,
unexpected schema keys, sensitive-looking keys, pre-filled human judgment, and
workflow private strings copied into reviewer-visible values.

T7 C2 rehearsal fixtures may be packaged only with explicit `--allow-rehearsal`
for tooling validation. That flag is never evidence that T7 C2 is measurable;
measurement distribution requires the generated bundle to be non-rehearsal and
backed by verified Z3 strength reports.

For T7 C2, category labels are forbidden structurally (no `category` key or
answer-key entry shape) rather than as exact strings. The canonical blinded
packet schema intentionally exposes `failure_classification`, whose domain
vocabulary can overlap a category label. Exact-string scanning therefore covers
case keys, reference rationales, and salts, while category hiding is enforced by
closed-world keys and the existing reviewer-visible spoiler scan.

## 3. Package report layout

`mumei-demo.reviewer-distribution-package-report/v0` is canonical JSON (UTF-8,
keys sorted, two-space indentation, one trailing newline) with exactly these
top-level keys:

- `schema`
- `workflow`
- `status`
- `packager_script_sha256`
- `boundary`
- `workflow_details`
- `zip`
- `files`
- `validation`
- `private_inventory`

`zip` contains the output file name, exact byte length, SHA-256 digest, file
count, compression mode, and fixed-member-metadata description. `files` is
lexicographically ordered and pins every member path, role, byte length, and
SHA-256 digest. `validation` records which fail-closed checks passed. The
report contains no timestamps and no private artifact bytes.

## 4. Private digest inventory layout

`mumei-demo.reviewer-distribution-private-inventory/v0` is canonical JSON with
exactly these top-level keys:

- `schema`
- `workflow`
- `boundary`
- `excluded_private_artifacts`

Each entry contains an artifact label, file name, byte length, SHA-256 digest,
and, when applicable, its relative path inside the workflow input tree. Entries
never embed artifact content. The inventory is written with owner-only local
file permissions. It is a digest inventory for coordinator reconciliation, not
a reviewer distribution artifact and not a substitute for private-byte custody.
