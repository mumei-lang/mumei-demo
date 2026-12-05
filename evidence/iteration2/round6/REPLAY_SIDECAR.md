# Round-6 replay sidecar

Sidecar tarball (schema `mumei-demo.iteration2-replay-sidecar/v1`) is distributed
out-of-band due to size (104,075,136 bytes — replay_inputs closure), sha256
`540cd8463b22d2ed7265b8d43f2cae22530e67233014303e4de460789c15b7f4`.
`replay_sidecar_manifest.json` in this directory is the verbatim manifest copy.
Packaging machinery: `scripts/package_iteration2_sidecar.py` at producer
revision `42a9a74cd9c41bd5d4ec69953c6a1b656a5ac5bb` plus the conditional vacuity
witness semantics patch (consumer-confirmed canonical intent — see ROUND_MANIFEST
supersession record; merge commit pin updated on merge).

Supersession: first issuance sha256 `ae1c07a11afe63388877483c64a143ef5258882c3c73ead559890be2ce216510`
omitted vacuity witness raw values and refusal annotations (invocation missed
`--vacuity-dir`); superseded per supersession-not-rewrite, both digests recorded.
