# Verified and hypothesis audit lanes — v0.7.4 readiness

## Preregistered input and procedure

Use exactly [`tiny_ledger.py`](2026-12-06-verified-hypothesis-lane-ux/tiny_ledger.py)
in both lanes (SHA-256 prefix `4e274d49c74cb970`, Git blob prefix
`55991293204865ce`). It is a small Python floor-division function with no
asserted nonzero-recipient condition. Do not change the input or invoke
alternate extraction options based on findings.

Use the clean Agent `develop` checkout at commit prefix `3aae5c059e071ebd`,
OpenAI SDK `2.41.0`, and the same trusted local Mumei verifier in both
lanes (reported `mumei 0.7.1`, binary SHA-256 prefix `61c61d097d0bd516`).
This is an audit UX observation, not a test of a different release binary.
Copy the pinned input into a fresh work directory and use the relative
`tiny_ledger.py` in both invocations. Set `PYTHONPATH` to the pinned Agent
checkout and use its virtualenv Python with an absolute `MUMEI_BIN`. Set
`PYTHON_DOTENV_DISABLED=1`, empty `MUMEI_SPEC_CACHE_DIR` and
`OPENAI_API_KEY`, and set `LLM_MAX_RETRIES=0`.

1. **Deterministic:** also set `LLM_API_KEY=""` explicitly.
2. **LLM:** bind `LLM_API_KEY` from the provisioned secret out of band
   (no command line, files, or logs contain its value). Set
   `LLM_MODEL=openai/gpt-6-luna` and
   `LLM_BASE_URL=https://openrouter.ai/api/v1`.

In each environment, invoke
`<agent-python> <absolute-path-to-run_lane.py> <deterministic|llm> <new-lane-output-dir>`
from the fresh input directory. [The harness](2026-12-06-verified-hypothesis-lane-ux/run_lane.py)
runs the unmodified `python -m agent audit` entry point through `runpy`
with `--code-file tiny_ledger.py --language python --format json`,
separate JSON/SARIF output paths, and `--fail-on refuted`. It does not
enable a baseline, migration, or body port. The pinned Agent has no
temperature knob on this path: the harness intercepts the synchronous
`openai.resources.chat.completions.Completions.create` call, requires the
declared model and endpoint, and sets **numeric `temperature=0`** before
calling the SDK. It records only call completion or error and, when
available, the HTTP status. It blocks calls from the deterministic lane.
This is a measurement harness injection, not an Agent feature. No call
payloads, replies, or credential values are retained as network logs.

The harness captures Agent's human formatter from the same result used
for JSON/SARIF, and records Agent's `high-confidence` and `never` gate
evaluations on that result alongside the actual `refuted` CLI exit, so
presentation and gating comparisons do not require a second model run.
Capture audit stdout/stderr separately. After each audit, run the
unmodified `<agent-python> -m agent validate-audit-tiers --input <lane-output-dir>/audit.json`;
capture JSON/stdout, stderr, and its exit independently. Use separate
output directories and do not pool results.

Compare finding `evidence_tier`, `finding_summary.by_tier`, SARIF row
`mumei:evidence_tier` and `level`, human presentation, and gate exits.
SARIF severity is not evidence provenance. In the LLM lane, any verified
finding must have a source-direct or native-replay basis, never an
LLM-derived model basis. If no hypothesis finding arises or the provider
does not complete, mark that observation unreached. Missing output is
not a zero-count artifact or a successful gate. Do not rerun or replace
the model/input to turn an unreached case into a positive result.
