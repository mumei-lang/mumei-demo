# Canonical layout spec — `mumei-demo.sigsum-monitor/v1`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Sigsum log monitor scan report, written by `scripts/sigsum_monitor.py`.

## 2. Layout

Exact keys: `schema`, `log_url`, `key_hash`, `scan`, `leaves_scanned`,
`our_leaves`, `matched_expected`, `unexpected`, `integrity_problems`,
`tree_head_verified`, `inclusion_verified`, `status`.

- `schema` — exactly `mumei-demo.sigsum-monitor/v1`
- `scan` — exactly `start_index` + `tree_size` scan window
- `our_leaves` / `matched_expected` / `unexpected` — leaf classification:
  expected-registry matches vs unexpected entries bearing our key hash
  (unexpected presence is the monitor's core finding — never silent)
- `integrity_problems` — leaf integrity failures observed during scan
- `tree_head_verified` — `skipped-no-log-key` when no log key supplied, else
  the verification outcome; `inclusion_verified` count of inclusion proofs
  verified
- `status` — `ok` at construction; degraded on findings

## 3. Binding and versioning notes

Operational scan failure raises `SigsumMonitorError` — a monitor that cannot
scan reports nothing rather than reporting a vacuously clean log.

## 4. Changelog

- v1 (2026-12-06): initial binding — schema registry batch D.
