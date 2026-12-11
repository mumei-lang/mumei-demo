# Starlette Form-Limit Positive-Control Audit Execution

- **Status:** machine-surface measurement complete; independent human adjudication pending
- **Cohort:** `starlette-form-limit-positive-control-2026-12-11`
- **Pre-registration:** `docs/analysis/2026-12-11-starlette-positive-control-preregistration.md`
- **Artifact root:** `proofs/oss_positive_control_starlette_form_limit`

> **Evidence boundary:** Machine findings are not confirmed true positives.
> Advisory metadata was used only for target selection/context. No automated
> reviewer or producer self-review is treated as independent human adjudication.
> Zero patched-run findings would not be proof of correctness and would not be
> proof of defect absence. Results are limited to this one pinned control pair.

## 1. Execution facts

- pre-registration merge commit: `d3ad01510538d1042823528b1f9943d5eccd577d`
- pre-registration document SHA-256 in the execution checkout: `13d027a3a7d6a92c99168741d41690434d7e20abcd91917958de27c4b1b1b788`
- pre-registered target manifest SHA-256: `346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f`
- mumei-demo execution commit: `9c083e5eb5a400025cc8d026536917a323959197`
- started: `2026-12-11T22:58:29.640Z`
- completed: `2026-12-11T22:58:36.190Z`
- attempts: exactly one audit invocation per run; vulnerable first, patched second
- external timeout: 600 seconds per audit process
- nonzero process exit is operational failure surface; on the vulnerable run it prevents a machine-surface miss, and on the patched run it means the finding count is not a complete noise-surface count
- `.mumei/execution-log.jsonl` was not vendored; it remained only in the ephemeral working directories and is not measurement evidence

| run | order | exit | duration seconds | input dir |
|---|---:|---:|---:|---|
| `starlette_form_vulnerable` | 1 | 0 | 2.17 | `inputs/vulnerable/starlette` |
| `starlette_form_patched` | 2 | 0 | 2.07 | `inputs/patched/starlette` |

Exact command invocations:

`starlette_form_vulnerable`:

```bash
env -u LLM_API_KEY -u OPENAI_API_KEY MUMEI_SPEC_CACHE_DIR= PYTHON_DOTENV_DISABLED=1 MUMEI_BIN=/home/ubuntu/repos/mumei/target/debug/mumei PYTHONPATH=/home/ubuntu/worktrees/mumei-agent-schema-v2-live /home/ubuntu/worktrees/mumei-agent-schema-v2-live/.venv/bin/python -m agent audit --code-file /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/inputs/vulnerable/starlette --language python --format json --output /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_vulnerable.audit.json --sarif-output /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_vulnerable.sarif.json --fail-on never > /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_vulnerable.stdout.txt 2> /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_vulnerable.stderr.txt
```

`starlette_form_patched`:

```bash
env -u LLM_API_KEY -u OPENAI_API_KEY MUMEI_SPEC_CACHE_DIR= PYTHON_DOTENV_DISABLED=1 MUMEI_BIN=/home/ubuntu/repos/mumei/target/debug/mumei PYTHONPATH=/home/ubuntu/worktrees/mumei-agent-schema-v2-live /home/ubuntu/worktrees/mumei-agent-schema-v2-live/.venv/bin/python -m agent audit --code-file /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/inputs/patched/starlette --language python --format json --output /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_patched.audit.json --sarif-output /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_patched.sarif.json --fail-on never > /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_patched.stdout.txt 2> /home/ubuntu/worktrees/mumei-demo-starlette-positive-evidence/proofs/oss_positive_control_starlette_form_limit/starlette_form_patched.stderr.txt
```

## 2. Environment and toolchain checks

| check | value |
|---|---|
| `llm_api_key_absent` | `true` |
| `openai_api_key_absent` | `true` |
| `mumei_spec_cache_dir_empty` | `true` |
| `python_dotenv_disabled` | `true` |
| `dotenv_absent_in_mumei_agent_checkout` | `true` |
| `mumei_binary_sha256_match` | `true` |
| `uv_lock_sha256_match` | `true` |
| `pyproject_sha256_match` | `true` |
| `python_version_match` | `true` |

Toolchain object in `run_manifest.json` is an exact echo of the pre-registered
`target_manifest.json` toolchain object.

## 3. Machine-surface counts recomputed from raw audit bytes

| run | findings | evidence tier counts | verification basis counts | severity counts |
|---|---:|---|---|---|
| `starlette_form_vulnerable` | 18 | `{spec_refinement_candidate: 1, unsupported_extraction: 16, verified_defect_evidence: 1}` | `{finite-static-observation: 16, refinement-counterexample: 1, z3: 1}` | `{error: 1, info: 17}` |
| `starlette_form_patched` | 19 | `{spec_refinement_candidate: 1, unsupported_extraction: 17, verified_defect_evidence: 1}` | `{finite-static-observation: 17, refinement-counterexample: 1, z3: 1}` | `{error: 1, info: 18}` |

### 3.1 Canonical pre-adjudication bucket counts

| run | positive-control candidates unconfirmed | unadjudicated machine findings | unsupported or inconclusive | environment or budget failure |
|---|---:|---:|---:|---:|
| `starlette_form_vulnerable` | 0 | 2 | 16 | 0 |
| `starlette_form_patched` | 0 | 2 | 17 | 0 |

## 4. Positive-control endpoint

- positive-control detection state: `inconclusive_environment_or_extraction`
- adjudication state: `pending_independent_human`
- vulnerable-run pre-registered machine candidates: 0
- patched-run machine findings before human adjudication: 19 (incomplete operational surface; not a complete noise-surface count)
- patched-run final true/false-positive split after human adjudication: not established because independent human adjudication is pending
- detection-state explanation: vulnerable-run machine-surface miss classification is blocked by unsupported-or-inconclusive rows; incomplete per-function verification surface

`candidate_unadjudicated` means at least one machine finding matched the pre-registered
candidate-selection surface. It does not mean the semantic signature was confirmed.
`missed_no_machine_candidate` would be a machine-surface miss for this pinned control,
not proof that no defect exists. `inconclusive_environment_or_extraction` means
environment/extraction/process/verification failure surfaces prevented a machine-surface
miss classification.

## 5. Extraction, verification, and failure surface

| run | extraction status | extraction full/partial/failed | top-level errors | verification status | file verification statuses |
|---|---|---:|---:|---|---|
| `starlette_form_vulnerable` | `full_success` | 2/0/0 | 0 | `refuted` | `{refuted: 1, verified: 1}` |
| `starlette_form_patched` | `full_success` | 2/0/0 | 0 | `refuted` | `{refuted: 1, verified: 1}` |

### 5.1 Per-function verification surface

| run | file | function verification status counts |
|---|---|---|
| `starlette_form_vulnerable` | `formparsers.py` | `{verified: 15}` |
| `starlette_form_vulnerable` | `requests.py` | `{refuted: 1, unverifiable: 29}` |
| `starlette_form_patched` | `formparsers.py` | `{verified: 15}` |
| `starlette_form_patched` | `requests.py` | `{refuted: 1, unverifiable: 29}` |

Per-function counts are machine-surface completeness evidence only; a `refuted` status is not defect truth before independent human adjudication.

## 6. Digest-pin section

Every measurement count above is derived only from the raw artifacts below.

| artifact | bytes | sha256 |
|---|---:|---|
| `input_snapshot_manifest.json` | 1883 | `b69ea3b87cb1efe598672ebc8b5824170b59ed12465ef63b379da4170461495a` |
| `inputs/patched/starlette/formparsers.py` | 12079 | `748b5a89cb7ab2a54b994b3cd9d96db0b5250f33c0481a193c807cc722257ec6` |
| `inputs/patched/starlette/requests.py` | 12708 | `8691b01ae49ecfa085fe6419343678f73b77c92fc63a411106a77d8e9bf0ac44` |
| `inputs/vulnerable/starlette/formparsers.py` | 11143 | `02ce7ad4d0c090cedc6fda32a8efe2b14bd40c24eba92f70aa9be7979a8606dc` |
| `inputs/vulnerable/starlette/requests.py` | 12303 | `8ff5749426520d23b0ed5960ff591bcca59c32c3b2a4cf3543578a968b0b35f6` |
| `run_manifest.json` | 4406 | `29628c1d83e14288d1ca26b2fc51e5c12cecea86fc8dcbce8f47e98e106add4d` |
| `starlette-LICENSE.md` | 1518 | `dcb95677a02240243187e964f941847d19b17821cf99e5afae684fab328c19bf` |
| `starlette_form_patched.audit.json` | 108339 | `cf0c34c23bf2476c450bef77933acfa72033829cfd96e6c195c577074f097a24` |
| `starlette_form_patched.sarif.json` | 3026 | `c521c65af3a448ab6d7ac5bcf0a1d117fa9bc86f870e02d0505d9d36c9fa19ae` |
| `starlette_form_patched.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `starlette_form_patched.stdout.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `starlette_form_vulnerable.audit.json` | 106268 | `5792491dec32dbacb7f37c74aeeccfcf9d22ea2a52185875855133979b1b1e16` |
| `starlette_form_vulnerable.sarif.json` | 3026 | `85f001d6b3dc835947ada317b0f5369ebac5113f0cf13c27823a71868cb47354` |
| `starlette_form_vulnerable.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `starlette_form_vulnerable.stdout.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `target_manifest.json` | 6225 | `346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f` |
| `triage_verdicts.json` | 21513 | `59c534c5e4ecd08656a034af72eba622786ebce788ae788343e00c77520fd391` |

## 7. Deterministic offline recomputation

From the repository root after this evidence is merged:

```bash
python3 scripts/validate_starlette_positive_control_evidence.py proofs/oss_positive_control_starlette_form_limit --report docs/analysis/2026-12-11-starlette-positive-control-execution.md
```

The validator checks the closed artifact set, exact operational shapes, input pins,
command shape, process exit/duration surface, verification-status vocabulary and completeness,
zero recorded LLM usage representation, absence of LLM-influenced extraction/evidence-tier indicators,
candidate recomputation, pending human adjudication boundaries, secret-shaped tokens, and this
report's digest/name/size pins.

## 8. Non-establishment boundaries

This report does not establish exploitability, deployment impact, CVSS correctness,
runtime memory ceilings, wire behavior, production acceptance, general detection rate,
correctness of the upstream patch, or semantic equivalence. The machine output is not
confirmed truth without independent human adjudication. This is not proof of correctness
and this is not proof of defect absence.
