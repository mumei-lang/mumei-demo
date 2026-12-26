# Dual-checker release in the demo evidence completeness matrix

Pass a Claim Book emitted by
`mumei claims ... --require-dual-checker LEAN_CERT SHA256 --format json`
to display Core's declared report:

```sh
python3 scripts/evidence_completeness_matrix.py \
  --dual-checker-report claimbook.json \
  --json-out inventory.json --markdown-out inventory.md
```

With this option the matrix uses `mumei-demo.evidence-completeness-matrix/v2`.
It retains the [v0 layout](evidence-completeness-matrix-v0.md) and may include
the unchanged [v1 native chain coverage](evidence-completeness-matrix-v1.md)
object when native coverage is supplied. It adds the top-level
`dual_checker_release` field and a separate Markdown section. Without the
option the original v0/v1 layouts are unchanged.

For `mumei.claimbook/v1` with profile `closed-integer-contracts/v1`, the
section copies Core's `profile`, `accepted`, `agreement`, `comparable`,
`incomparable`, `blockers`, `atoms`, and `stages` verbatim in JSON. Missing,
unreadable, malformed, or unrecognized input gives `"unavailable"` in both
formats, not a rejection. A report Core rejected is still displayed. Stage
guarantees apply only on acceptance.

The section is a declaration, not an independent check. It is not bound to
any lane or native artifact, changes no lane cells, and does not rerun
either checker or the release gate.
