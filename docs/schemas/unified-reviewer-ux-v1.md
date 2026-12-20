# Unified reviewer UX — `mumei-demo.unified-reviewer-ux/v1`

This is a consumer's read-only projection of recorded JSON evidence. It
does not run a verifier, execute artifacts, follow paths named in artifacts,
check today's source or dependency tree, or contact a network service. The
runtime and workflow adapters use the digest-pinned option taxonomy distributed
with this repository as local guidance, not as run evidence.

## Review scope and inputs

Repeat `--artifact KIND=PATH` and pair the file with an independently
obtained raw-byte SHA-256 via `--expected-sha256 KIND=HEX`. By default the first
eight kinds below are required. Repeat `--require KIND` to narrow that scope;
every kind named by an artifact or digest is also required. No artifact is
loaded by convention or inferred from another artifact. Unselected kinds stay
visible.

| Kind | Recorded input |
| --- | --- |
| `proof_certificate` | Core proof certificate 1.0/1.1; canonical contract hash and termination metadata if recorded |
| `runtime_config` | Core runtime effective configuration v1, separately or in a certificate |
| `scenario_result` | Unversioned demo runner envelope (its `version` is a scenario revision), with layers, density, harness, intent and Claim Book summary |
| `evidence_matrix` | Evidence completeness matrix v0/v1; lane cells retain status, contemporaneity and independence |
| `io_behavioral_refinement` | IO behavioral refinement report v1; bounded observations and optional negative controls. If present, the failure mapping, witness/event references, and immediate-failure control must match the recorded traces; the consumer does not rerun them. |
| `verified_kernel_benchmarks` | Verified kernel benchmarks v1; fixture and live observations remain distinct |
| `machine_tv` | Native Machine-TV recheck report v1; discharges, omissions and ABI assumptions |
| `human_intake` | Human intake provenance v0 or unversioned JSON from `human_intake.py status`; no private text is projected |
| `claim_book` | Core Claim Book v1; grades, freshness, trust inventory and recorded trust gate |
| `workflow_lane_binding` | Workflow-lane binding v1; static mapping, not evidence that a job ran |
| `verify_cert_policy` | Unversioned Core `verify-cert --json` pin/policy report; a recorded evaluation, not replayed or inferred from the certificate |
| `coverage_honesty` | Intent traceability v0; machine classification and open remainder, not adequacy |

For a fixture-only review:

```sh
python3 scripts/unified_reviewer_ux.py \
  --require verified_kernel_benchmarks \
  --artifact verified_kernel_benchmarks=proofs/high-performance-verified-benchmarks/fixture.json \
  --expected-sha256 verified_kernel_benchmarks="$EXPECTED_BENCHMARK_SHA256" \
  --format markdown
```

Supply the expected digest from a separately trusted record; taking it from
the untrusted file under review does not establish authenticity. The dashboard
accepts the same JSON bytes and pins through its read-only reviewer view.

## Output and trust boundaries

- `status` is `rejected` if any required artifact is rejected, otherwise
  `incomplete` if one is missing or lacks a consumer pin, otherwise
  `review_ready`. Exit codes are 1, 1, and 0 respectively (2 for argument syntax).
  Readiness means the selected recorded bytes passed this review policy, not
  that all assurance questions are established or that evidence is composable.
- `artifacts` has a fixed key for each kind. Rows carry input schema (null for
  unversioned inputs), observed digest when read, decision/reasons, and four
  separate layers. `checked` includes distinguishable recorded check results
  and consumer byte checks; `assumed` is declared trust; `unchecked` is outside
  the recorded check; `not_established` covers absent, unknown or rejected
  claims. A failed gate does not contribute checked assertions. Aggregate
  layer arrays index artifact kinds, not proof counts.
- `producer_runtime_provenance` contains only projected producer data.
  `recorded_consumer_policy_evaluation` is a separate input observation,
  not the view's `consumer_policy_evaluation` (per-file pin check and aggregate
  decision). `curated_guidance` is static
  explanation. Nothing transfers freshness or trust from one file to another
  merely because both appear together. A recorded drift or rejection blocks
  readiness, as does a recorded noncompliant scenario harness. IO reports
  are checked for internal trace consistency, not against separately stored
  abstract spec bytes. An otherwise valid file may inherently be unable to establish
  a stronger claim (e.g. fixture timings or live freshness).
- Bytes are strictly parsed (bounded regular files, UTF-8, no duplicate keys
  or nonfinite JSON). The output consists of typed allowlisted fields, fixed
  identifiers and fixed diagnostic codes; raw paths, payload text, credentials,
  producer messages and parser errors are not copied. Producer self-certifying
  override fields are rejected, even in nested objects.
- Canonical JSON uses sorted keys and no invocation time. Markdown presents
  the same policy decision and distinctions. Optional report files are
  created without replacing an existing path, including any input. The two
  output paths must be distinct and cannot contain parent-directory traversal.

Machine-readable output schema: [unified-reviewer-ux-v1.schema.json](../../schemas/unified-reviewer-ux-v1.schema.json).
