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

## Observed results

The preregistration was committed at `d14282ed05711901` before either run.
Both audits completed on the pinned input. The deterministic lane made no
SDK calls; the LLM lane made two OpenRouter calls with numeric temperature
0 and the SDK returned a response for each. No retries, lane pooling, or
input changes were made.

| Observation | Deterministic | LLM |
|---|---:|---:|
| JSON `verified_defect_evidence` | 1 | 0 |
| JSON `llm_hypothesis` | 0 | 1 |
| JSON `spec_refinement_candidate` | 1 | 1 |
| JSON `spec_quality` | 0 | 0 |
| JSON `unsupported_extraction` | 0 | 0 |
| JSON `environment` | 0 | 0 |
| SARIF error / `verified_defect_evidence` | 1 | 0 |
| SARIF error / `llm_hypothesis` | 0 | 1 |
| CLI exit, `--fail-on refuted` | 1 | 0 |
| Same-result `high-confidence` gate | 1 | 0 |
| Same-result `never` gate | 0 | 0 |
| `validate-audit-tiers` exit | 0 | 0 |
| Validator problems | 0 | 0 |

The JSON finding rows reconcile with `finding_summary.by_tier`. Both code
findings report a `z3` basis; the LLM-influenced finding is a hypothesis
and **no LLM-derived finding appears as verified**. The separate
refinement-candidate row is report-only in both lanes and is not projected
to SARIF in this observation. The single SARIF result is `error` in both
lanes, so a consumer must read `mumei:evidence_tier` rather than infer the
gate outcome or evidence class from severity. The standalone validator
establishes metadata consistency, not the truth of either finding.

**Human UX gap:** Agent's human-format output is byte-identical across
the lanes. Both show `verification_status: refuted`, and neither shows
the evidence tier. The legacy text report embedded in each JSON
artifact does show distinct `evidence_tiers:` lines, but the default
human formatter does not. The verified/hypothesis separation was
observed in JSON, SARIF and gate behavior, **not** in the default human
surface. Recommend a human formatter follow-up in the Agent lane; this
change does not edit Agent.

**Unreached / out of scope:** the hypothesis case was reached. This check
did not exercise a source-direct or replay-verified finding alongside an
LLM hypothesis, operational error exit 2, or GitHub code-scanning
presentation. It does not establish those paths or behavior on other
inputs/models. For publication only, the absolute scratch input directory
prefix in the JSON and human captures was replaced with `<workspace>/`.
The relative source filename, tiers, findings, and exits are unchanged.
No LLM requests or replies were recorded as transport artifacts, and the audit and validator
diagnostic streams were empty.

## Digest pins

Artifact paths are relative to the [capture directory](2026-12-06-verified-hypothesis-lane-ux/).
Only digest prefixes appear here; [`pins.json`](2026-12-06-verified-hypothesis-lane-ux/pins.json)
contains the full digests of the published capture bytes, after the
path-only redaction described above. All other captures are unchanged.

| Artifact | SHA-256 prefix | Bytes | Git blob SHA prefix |
|---|---|---:|---|
| `run_lane.py` | `877c3cc6cfb6afcc` | 2727 | `10388f09e398559f` |
| `tiny_ledger.py` | `4e274d49c74cb970` | 96 | `55991293204865ce` |
| `deterministic/audit.json` | `755348dba624267a` | 7501 | `d38199e73051129b` |
| `deterministic/audit.sarif` | `69e765a8ca2b14e6` | 3004 | `922f6cdc6e0c12e1` |
| `deterministic/audit.stderr` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
| `deterministic/audit.stdout` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
| `deterministic/exit.json` | `ca55b9fa26ea5f2c` | 27 | `9e9b144b2f728830` |
| `deterministic/harness.json` | `1658a0b7aca3966c` | 126 | `01a3ce40370680a0` |
| `deterministic/human.txt` | `7fbab0d59050c8b9` | 1235 | `5e9e1f345a3627db` |
| `deterministic/validation.json` | `8fbfbd7117d942c4` | 299 | `12b6995c08208251` |
| `deterministic/validation.stderr` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
| `llm/audit.json` | `27285935e8f67a6f` | 7580 | `b935393a49ce1150` |
| `llm/audit.sarif` | `ffe68d409e5b8df2` | 2984 | `34d2f1978749cb2c` |
| `llm/audit.stderr` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
| `llm/audit.stdout` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
| `llm/exit.json` | `9d41481e6b560a76` | 27 | `aa57efbda1ca0cae` |
| `llm/harness.json` | `15d8d2404ede7830` | 256 | `e7da5b43df5ef5ac` |
| `llm/human.txt` | `7fbab0d59050c8b9` | 1235 | `5e9e1f345a3627db` |
| `llm/validation.json` | `8fbfbd7117d942c4` | 299 | `12b6995c08208251` |
| `llm/validation.stderr` | `e3b0c44298fc1c14` | 0 | `e69de29bb2d1d643` |
