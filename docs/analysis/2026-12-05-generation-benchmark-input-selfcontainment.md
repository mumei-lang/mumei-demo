# Generation benchmark input byte self-containment

Date: 2026-12-05. Scope: input byte self-containment ONLY — no real LLM execution,
no real candidates, no freeze, no measurement. Consumer-pilot untouched.

## Problem

The generation evidence access log referenced the original benchmark input by external
filesystem path (`proofs/replacement_recheck/vendored/llm_contract_benchmark.json`).
Bundle bytes never contained the input, so a consumer verifying a bundle could not
recompute the uniform-blind input digest — the byte identity of the generation input,
a core uniform-blind claim, was producer-declared only (`benchmark input bytes not
supplied`).

## Mechanism

Same mechanism for synthetic rehearsal and real-shaped generation — no branching:

1. `run_generation` now takes the benchmark input as **bytes** (`benchmark_bytes`),
   never as an external path reference. The digest is computed from those bytes.
2. Before any row generation, the bytes are copied byte-exact to
   `<workspace>/inputs/benchmark.json`. A read-back machine-check compares the copy
   digest against the input digest; divergence is fail-closed write corruption.
3. The access log entry references `artifact://inputs/benchmark.json` — the
   bundle-relative artifact location — never the original external path.
4. The workspace manifest covers `inputs/benchmark.json` automatically (the existing
   rglob scan), so the packager's verbatim workspace-copy mechanism carries it into
   the bundle with no packager change.
5. Consumer verification needs no consumer change: existing strict artifact-reference
   resolution plus digest recomputation over bundle bytes verifies input identity.

## Synthetic-fixture composition boundary (recorded honestly)

Packaging tests use measurement fixtures whose candidates are independent of the
generation runner's candidates, so a real-runner workspace cannot be combined with
them in one bundle — `candidates/manifest.json` collides with differing bytes and the
packager fails closed exactly as designed. In the real pipeline the measurement
candidates ARE the generation output, so no collision exists. End-to-end
generation→measurement consistency proof is real-execution future work; this lane
pins the runner-side byte-exact copy/access-log/workspace-manifest properties and
the packager-side verbatim-copy-into-bundle property separately.

## Boundary

The digest chain proves byte identity of the generation input — nothing more. It does
not prove the input bytes are the *correct* benchmark (that binding is the freeze-time
pin's job), never proves uniform blindness of the generation process itself (honesty of
the access log remains a producer-declared trust assumption), and says nothing about
candidate quality. Producer pin update required after merge: the evidence-bundle
packaging of any real-shaped generation run must come from a runner version carrying
this mechanism.
