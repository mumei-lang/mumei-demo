# Native coverage in the demo evidence completeness matrix

Without native inputs the demo still emits the [v0 layout](evidence-completeness-matrix-v0.md). Pass an
existing Mumei `mumei.chain-coverage/v1` matrix and independently obtained
SHA-256 pins to add a native per-atom section:

```sh
python3 scripts/evidence_completeness_matrix.py \
  --chain-coverage coverage.json <matrix-sha256> \
  --native-bundle bundle --source app.mm --expected-build-id <build-id> \
  --llvm-evidence llvm.json <llvm-report-sha256> \
  --json-out inventory.json
```

Supply `--machine-evidence PATH SHA256` and `--acceptance-evidence PATH SHA256`
only when those reports were inputs to the matrix. For a multifile bundle,
stage the original source input tree beside the root file using the member
paths pinned in the build record. The demo checks every working-tree and
archived member against that independently pinned record; it does not
resolve imports or rebuild the merged source. It recomputes
rows from the pinned certificate, identities and reports, and rejects missing
referenced reports, mismatches and unexpected coverage layouts.

The output uses `mumei-demo.evidence-completeness-matrix/v1`, retains all v0
fields with their original meanings, and adds the
top-level `native_chain_coverage` object, with `sha256` and the independently
cross-checked `matrix`. No lane cell is upgraded. This checks artifact binding
and classification, not producer authenticity or a fresh solver verdict.
`unknown` means the saved check actually returned inconclusive; `unchecked`
is not proof. The W5-2 bounded-sum machine stage remains `unchecked`: the
probe was not liftable, so no solver result exists. No Machine-TV check is
started by the consumer.
