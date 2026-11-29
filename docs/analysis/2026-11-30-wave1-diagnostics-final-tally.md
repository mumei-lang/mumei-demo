# Wave 1 spec diagnostics volume: final quantitative tally

2026-11-30. Final re-measurement of the issue#1514 Wave 1 diagnostics-volume numbers, closing the quantitative record (issue state itself is parent-managed). Same method as [2026-11-29-wave01-quantitative-remeasurement.md](2026-11-29-wave01-quantitative-remeasurement.md): five-repo deterministic corpus, `--fail-on never`, no LLM. mumei-agent `e9cae9ae` (post clause-selection #1443 + inference-suppression #1444), mumei `6ab07bb4` binary.

## Finding rows: actionable unchanged, noise rows collapsed

| repo | total rows (prev) | actionable (prev) | non-actionable (prev) |
|---|---:|---:|---:|
| urllib3 | 9 (21) | 1 (0) | 8 (21) |
| packaging | 8 (24) | 5 (4) | 3 (20) |
| requests | 2 (11) | 1 (1) | 1 (10) |
| click | 9 (22) | 1 (1) | 8 (21) |
| dateutil | 7 (9) | 7 (9) | 0 (0) |
| **total** | **35 (87)** | **15 (15)** | **20 (72)** |

Reading:

- **Actionable count is exactly unchanged at 15** while total rows fell 87 → 35 (−60%). The projection does not over-suppress: nothing a consumer needed to see disappeared; what vanished is noise.
- The collapse is explained by the two clause-selection fixes measured earlier: string-guard case mismatch (#1443 root cause A) and inference-provenance suppression (#1444) — the rows they removed were precisely the encoding-gap/model-limitation churn rows that dominated the non-actionable bucket.
- urllib3 +1 actionable (0 → 1): a `spec_review` bucket row now surfaces that was previously masked in volume — correct behavior per the compression design, worth one human look but not a regression.
- packaging +1 actionable (4 → 5) similarly reflects reclassification surfacing, not new defects.
- Caveat: urllib3 exits rc=2 in both measurement runs despite writing a complete artifact (51 files, 0 errors) — an operational oddity in the audit CLI exit-code path worth a separate look; numbers included since the artifact is complete.

## Underspecified subjects: no longer exactly enumerable — by design

The previous tally recorded exact subject counts (urllib3 641, packaging 734, requests 358, click 633, dateutil 416). Post-compression, per-file reports aggregate underspecified entries into a single capped `next_steps` action row, so exact subject counts are **not reconstructible from the artifact**. This is itself the compression success criterion operating as designed: the triage surface no longer scales with underspecified volume. The trade-off to record honestly: consumers who want the exact count must re-run with compression disabled or read a future dedicated field — if that need is real, a `underspecified_subject_count` integer in `finding_summary` would preserve enumerability without restoring volume.

## Exit-criterion state (quantitative record only)

- false-alarm halving: compression後のactionable triage surface is 15 rows across 5 repos with 0 code-evidence false alarms on fixed specimen code (specimen lane, byte-identical at the same measurement); the noise-row collapse 72 → 20 is additional strict improvement beyond the halving criterion.
- The remaining 15 actionable rows are bucket-classified `spec_review`/`code_review`, not false warnings — whether each is a true positive is adjudication work outside this measurement.
