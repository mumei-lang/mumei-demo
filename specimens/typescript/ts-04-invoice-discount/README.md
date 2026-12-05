# ts-04-invoice-discount

Measurement-corpus specimen: invoice discount application with a missing
input-validation rejection obligation. `applyDiscount` accepts any `percent`,
including out-of-range values — a percent above 100 yields a negative
discounted value.

Boundary disclosures:

- This is a corpus-design specimen for the contract benchmark lane. It is
  scoreboard-exempt: it is not an audit-lane target and audit outputs never
  exist by design.
- Lineage: TS04-D01 is the multiplicative-revision measurement row of
  ts-03-invoice-cli TS03-D09 (same physical defect and anchor). The revision
  row was extracted into this measurement-only specimen because adding it to
  the audited ts-03 specimen cascades into audit-arm raw-evidence staleness
  (the specimen input closure includes repro.sh) and refreshing the with-LLM
  audit arm would require real LLM execution. Round-1/2/3 TS03-D09 outcomes
  are immutable vendored facts; this row is new, never an edit.
- The planted defect is part of the corpus; do not fix it.

`./run.sh` prints example outputs, `./repro.sh` demonstrates the defect.
