# Reference flow: debit authorization ([#997](https://github.com/mumei-lang/mumei-demo/issues/997))

[Scenario and review inputs](../../scenarios/reference_flow/README.md).
The Go function authorizes a positive debit up to and including the available
balance. It does not modify a balance or call another system. This is one
in-profile decision, not a production gate, corpus evaluation, or external
backend adoption.

## Reproduce from a fresh checkout

From the Demo repository root, with Git, Python 3.11+, uv, a Rust toolchain
supported by Core, LLVM 17, and Z3 4.14.1 installed:

```bash
git clone https://github.com/mumei-lang/mumei.git ../mumei
git -C ../mumei fetch origin refs/pull/3241/head
git -C ../mumei checkout --detach 94f5e91a87826fc71bf0c898f068a67ac9a341d6
git clone https://github.com/mumei-lang/mumei-agent.git ../mumei-agent
git -C ../mumei-agent fetch origin refs/pull/1796/head
git -C ../mumei-agent checkout --detach 155105e7215442793643f75cbabd227ca245e9fd

# Adjust these Linux library paths to your installation.
export LLVM_SYS_170_PREFIX=/usr/lib/llvm-17
export LIBCLANG_PATH=/usr/lib/x86_64-linux-gnu
export Z3_SYS_Z3_HEADER=/opt/z3-4.14.1/z3-4.14.1-x64-glibc-2.35/include/z3.h
export Z3_SYS_Z3_LIB_DIR=/opt/z3-4.14.1/lib
export LD_LIBRARY_PATH="/opt/z3-4.14.1/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
(cd ../mumei && cargo build --locked)
(cd ../mumei-agent && uv sync --locked)

work=$(mktemp -d)
python3 scripts/run_reference_flow.py produce \
  --mumei-bin ../mumei/target/debug/mumei \
  --agent-bin ../mumei-agent/.venv/bin/mumei-agent \
  --output "$work/producer"
(cd "$work/producer" && sha256sum -c SHA256SUMS)

# For this local reproduction, capture the pin before handing off the bundle.
# In a separate consumer checkout use the pin from a trusted channel.
pin=$(sha256sum "$work/producer/SHA256SUMS")
python3 scripts/run_reference_flow.py consume \
  --mumei-bin ../mumei/target/debug/mumei \
  --bundle "$work/producer" --manifest-sha256 "${pin%% *}" \
  --output "$work/consumer.json"
```

No Go toolchain, LLM key, or Lean backend is needed. The producer uses the
Agent's deterministic Go extraction. A small local generator combines the
extracted weak contract with a **hand-written** body projection; it is not a
Go translator. Compare `spec.json`, `generated.mm`, and `review.diff` before
using `reviewed.mm`. The one-line postcondition change comes from
[`intent.md`](../../scenarios/reference_flow/intent.md), not from accepting a
solver-success label. Pin new runs separately; certificate timestamps and
command timings change bytes.

To replay the checked-in bundle as a consumer without running the producer, use
`docs/analysis/evidence/reference-flow-997/producer` as `--bundle` and the
`producer/SHA256SUMS` pin listed below.

## Recorded result and limits

| Evidence state | What the recorded run shows |
| --- | --- |
| `proven` | The reviewed `.mm` authorization decision satisfies the reviewed postcondition under the mathematical-integer profile. Z3 4.14.1 discharged the obligation; the consumer reran the same obligation in a separate workspace. |
| `assumed` | The reviewed policy is the intended requirement. Both runs rely on Mumei and Z3. |
| `bounded` | No bounded execution, native validation, or finite coverage claim is made. |
| `unknown` | The same reviewed projection under `--verifier-resource-limit 1` exhausted the solver budget. |
| `unsupported` | The intentionally unrecognized `semantics: bogus` mode was rejected, not proved or refuted. |
| `unchecked` | Correspondence from Go signed 64-bit source to the mathematical-integer projection, native artifacts, and runtime behavior. |
| `vacuous_or_weak` | The generated `ensures: true` candidate passes verification but does not specify the authorization policy. |
| `overstrict` | Requiring the approved amount to be strictly less than the balance refutes the correct projection at equality. |
| `refuted` | The buggy projection rejects equality and fails the **unchanged reviewed** policy. |
| `stale` | The unchanged certificate is rejected when the consumer rechecks it against the changed body. |

Certificate ID: `5b71c28430dd595b5efc98eb6333828a384d5eb72f6990cf16248455453c8042`
(the Core certificate hash, not the raw file digest). The consumer verifies the
bundle's hash pins, then invokes `verify-cert --strict --require-z3-match` with
only the certificate and projection in a fresh workspace. The strict command
checks integrity and binding; the separate `verify` invocation reruns the proof
obligation. This is independent of the producer process, not an independent
solver or a check of producer identity.

See [Agent #1790](https://github.com/mumei-lang/mumei-agent/issues/1790)
and the [field-effectiveness gate guide](https://github.com/mumei-lang/mumei-agent/blob/155105e7215442793643f75cbabd227ca245e9fd/docs/FIELD_EFFECTIVENESS.md)
for measuring discrimination on fixed pairs rather than treating verification
success alone as evidence of contract quality.

## Raw artifact SHA-256 digest pins

Paths are relative to [`evidence/reference-flow-997/`](evidence/reference-flow-997/).

| Path | SHA-256 |
| --- | --- |
| `producer/debit.go` | `b1f9c7e9793a809848f5e4111930eb7d49c45219fd4a65054f6ae6465ea9f74f` |
| `producer/intent.md` | `edc31e013bb65af97aaedec70697bb70633c6cfea6956536820d708d3c28648f` |
| `producer/spec.json` | `33e17ebc6a3f84622ab66e716214bc7ef7a537713fb650bc01fc2ccaf99e99a5` |
| `producer/generated.mm` | `9d58be18db08567c56f6776fb26bbd593c60fb4e83ad4b7882989e78cee56cee` |
| `producer/reviewed.mm` | `4761a02b0eaa8bd90271e8bde4e761b8c124b59f2324bd3a7f572689f85efdeb` |
| `producer/review.diff` | `13c162a30f303025791da551bffd59bef8a6679196ff7ec50ccd9c31247934f2` |
| `producer/certificate.json` | `aad4f006051c699584e2bf8c6e8116225e807e75aa74af90990c1c5d5d77a8b7` |
| `producer/producer.json` | `8eadae3f6d9843d8484a41100d8b642c749e64c91b15c6059b477f52add79f87` |
| `producer/SHA256SUMS` | `c84c8a90a31d87e90389a1c9af7068be73b9a2171b11d54e401d0270197463b1` |
| `consumer.json` | `fde6f9f26109dc515b3f7069d44a592d4fdd09932d43c90d74602f0ffc3b7add` |
