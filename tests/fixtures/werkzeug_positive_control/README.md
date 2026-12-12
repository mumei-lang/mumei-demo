# Werkzeug positive-control validator fixtures

Read-only copies of the pinned public upstream Werkzeug files, used solely to
construct synthetic evidence bundles for validator tests. Never audited,
imported, or executed. Provenance: `git show` equivalents of the upstream
pallets/werkzeug commits pinned in
`proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json`
(3.0.5 `9caf72ac060181a3171d91fd12279e071df430ca`, 3.0.6
`5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624`). Byte counts and SHA-256 digests
are verified against the pre-registered pins by
`tests/test_werkzeug_positive_control_machinery.py`; the BSD-3-Clause license
text is vendored alongside as in the measured evidence bundle.
