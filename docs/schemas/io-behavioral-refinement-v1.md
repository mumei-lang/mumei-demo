# IO behavioral refinement v1

## Abstract specification fixture

`mumei-demo.io-behavioral-refinement-spec/v1` is a closed JSON object with `schema`, `profile` (exactly `serial_in_memory_line_read/v1`), and `cases`. The case map has exactly `empty`, `normal`, `abort_first`, `abort_after_line`, and `abort_before_eof`. Each case contains `lines` (at most 16 strings, each at most 128 characters, printable or empty) and `fail_after` (null or an integer, not a boolean). Normal cases have null `fail_after`: `empty` has no lines, and `normal` has at least two. Failure cases require one or more lines for `abort_first` (fault point 0) and `abort_before_eof` (fault point equal to line count), or at least two for `abort_after_line` (fault point 1). The CLI accepts at most 65536 bytes of UTF-8 JSON; duplicate keys, non-integer numbers, and unknown fields are invalid.

## Abstract IO protocol

Begin with no pending request, no delivered lines, and no EOF. Each request has the next sequential, one-based identifier and null value. With no concurrent requests, the next response must match the pending identifier; a line response must carry the next exact source line. EOF is a distinct response with null value and requires all lines delivered. No observable event is allowed after EOF.

Normal termination requires EOF, no outstanding request, and no configured fault. At the configured fault point (number of lines already delivered), the next request must end in `modeled_read_failure` without a response, leaving that request outstanding. This is allowed abnormal termination, not a successful normal read. Other termination modes and incomplete capture are rejected. The only projected-out concrete event is `buffer_update` with null identifier and value; unknown event kinds are not hidden.

## File boundary

The caller selects the input and report paths; the fixture cannot refer to other files. Parent traversal, symlink paths or ancestors, and non-regular input files are rejected. Report output cannot replace the supplied or committed spec. Atomic output replacement assumes a controlled directory; concurrent filesystem modification is outside the supported profile.

## Report

`mumei-demo.io-behavioral-refinement-report/v1` contains `schema`, `profile`, `evidence_kind` (exactly `finite_execution_observation`), `spec_sha256` (digest of the raw fixture bytes), `boundary` (lists for `checked`, `assumed`, `unchecked`, and `unsupported`), `observations`, `controls`, and `summary`.

Each row includes an `id`, `status` (`PASS` or `REJECTED`), nullable `diagnostic`, its `evidence_kind`, ordered `input_events` before projection and `observable_events` after projection (entries with `kind`, `request_id`, `value`), `termination`, `capture_complete`, and nullable `pending_request_at_checked_prefix`. The state field reflects the valid prefix up to the first event violation, not a claim about the unvalidated suffix. The positive rows are `finite_execution_observation`; the control rows are `synthetic_trace_mutation` and additionally specify `base_case` and `expected_diagnostic`. Capture completeness is a producer declaration, not independently established. The summary counts `observation_passes`, `controls_matched`, and `deductive_proofs` (always zero).

New reports also include `transformation_edge`, a finite observation in the [transformation-edge vocabulary](https://github.com/mumei-lang/mumei/blob/develop/docs/TRANSFORMATION_EDGE_VOCABULARY.md), and `immediate_failure_control`. The latter uses the concrete `abort_first` row, which may pass the protocol check but must be rejected as a success witness. Its first request is recorded as an event occurrence independently of the `normal` row's successful completion and EOF occurrence. The edge refers by exact ID to [the scenario's premise ledger](../../scenarios/io_behavioral_refinement/environment-premise-ledger.json). Each observation reference uses the row ID as `entry` and pins the SHA-256 of that row encoded as ASCII JSON with sorted keys, `(",", ":")` separators, and no trailing newline. The references bind the reported rows, not the instrumentation or runtime-loaded code. Earlier v1 reports have neither field.

Exit 0 means all positive executions conformed, the normal witness completed, and the concrete immediate-failure control was rejected as a witness (positive mode). Exit 1 is reserved for negative-control mode when those gates pass and all synthetic controls yield their expected rejection diagnostic. Exit 2 indicates a failed gate or input/output error. The report is finite evidence only: neither the fixture digest nor a passing check is deductive proof or an assertion about all concrete executions.
