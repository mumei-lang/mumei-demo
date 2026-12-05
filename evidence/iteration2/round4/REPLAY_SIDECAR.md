# Replay sidecar persistence note — iteration2 round-4

`replay_sidecar_manifest.json` is the verbatim sidecar v1 manifest (all pins,
refused-row annotations, binding to bundle `5b7c5ab0…`).

## Why the bytes are not in git

The sidecar payload is ~104 MB: the executor binary plus the pinned z3
runtime `libz3.so` plus per-row port bytes plus baseline witness replay
inputs. Committing binary payloads of this size to the repository is
inappropriate; the bytes are therefore referenced externally by sha256 pin:

- final sidecar (v1): sha256 `d52b6d7a71d0a39ae741b691c26aa8e015312065b32704b1b17e90d2035b1552`, 104075145 bytes, 199 inventory files
- supersedes the first-issuance sidecar sha256 `58e1db97487109a96373b074c5983376284a9d7dc326dab253e09f043c25bd55` (coverage regression — baseline witness replay inputs absent; see the round-4 measurement report packaging correction record)

## Honest limitations (verbatim from the round-3 record, still applicable)

- the long-term archival location of the bytes is attachment storage; the
  persistence guarantee of attachment URLs is unverified
- the executor binary is reproducible from source commit
  `edc25008959581e34374a82fdf92a053106488ad` + mumei-0.7.3, but byte-identical
  reproduction is not guaranteed
