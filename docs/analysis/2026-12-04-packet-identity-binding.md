# Packet content identity binding in decision-packet pack integration (#550)

## Problem

Digest pinning establishes *which bytes* an edge carries, but nothing about
*which row/lane those bytes concern*. A packet copied from another row or lane,
with the edge digest mechanically re-aligned, previously validated as exact-once
review-preparation coverage — the same laundering shape the consumer-side lane
(mumei-audit-consumer-pilot#94) was hardened against.

## Change

`validate_packet_bytes` in `scripts/integrate_decision_packet_edges.py` now
fail-closed binds packet content identity to edge identity:

- `packet.requirement_id` must be exactly the row id in the edge/file name;
- `packet.lane` must be exactly the owning lane directory name
  (`real_migration_*`), passed explicitly from the lane context — the short lane
  key (`easter3`) is never a valid packet lane value;
- missing or non-string identity fields are validation failures, never silently
  ignored.

## Evidence properties, kept distinct

| property | established by | defeated by |
|---|---|---|
| byte identity | edge sha256 digest vs committed bytes | digest re-alignment after copy |
| content identity | requirement_id/lane exact match | cross-row/cross-lane copies |
| review-preparation role | schema/state/decision-key scan | fabricated decision content |

Digest consistency alone is never evidence of coverage.

## Negative tests

cross-lane copy with consistent digest (the consumer-side reproduction),
same-lane cross-row copy, missing `requirement_id`, missing `lane`, non-string
identity fields, mismatched identity with consistent digest. Positive controls:
all committed packets in all three lanes validate clean; `--check` passes.
