# Werkzeug Multipart-Limit Positive-Control Audit Execution

- **Status:** machine-surface measurement complete; independent human adjudication pending
- **Cohort:** `werkzeug-multipart-limit-positive-control-2026-12-12`
- **Pre-registration:** `docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md`
- **Artifact root:** `proofs/oss_positive_control_werkzeug_multipart_limit`

> **Evidence boundary:** Machine findings are not confirmed true positives.
> Advisory metadata was used only for target selection/context. No automated
> reviewer or producer self-review is treated as independent human adjudication.
> Zero patched-run findings would not be proof of correctness and would not be
> proof of defect absence. Results are limited to this one pinned control pair.

## 1. Execution facts

- pre-registration merge commit: `40ff738f57ba28ad61ee47d71add70aa4cbb46b6`
- pre-registration document SHA-256: `d6e547dc1fed2dbae7853b4e3c804823aaf57bc8ddfbb41626433e7d171f8e3e`
- pre-registered target manifest SHA-256: `c76390579ba1e1bbadb97382d020f8a669b6f6991b3912f4b0b3724e4191696c`
- mumei-demo execution commit: `a69e00786199c9ca77817e5d72e6f9efbc969169`
- started: `2026-12-12T09:34:21.335Z`
- completed: `2026-12-12T09:34:28.947Z`
- attempts: exactly one runner invocation; one environment construction; exactly three venv probes; exactly one audit invocation per run, vulnerable first and patched second
- external timeout: 600 seconds per audit process
- nonzero process exit is operational failure surface; on the vulnerable run it prevents a machine-surface miss, and on the patched run it means the finding count is not a complete noise-surface count
- `.mumei/execution-log.jsonl` was not vendored; audit working directories were ephemeral paths outside the artifact root and are not measurement evidence

Runner invocation:

```bash
python3 scripts/run_werkzeug_positive_control.py --repo-root /home/ubuntu/repos/mumei-demo --werkzeug-repo /tmp/werkzeug-upstream --mumei-agent-checkout /home/ubuntu/worktrees/mumei-agent-werkzeug-pinned --mumei-bin /home/ubuntu/repos/mumei/target/debug/mumei --base-python /home/ubuntu/.pyenv/versions/3.12.16/bin/python3.12 --uv-bin /home/ubuntu/.local/bin/uv
```

Environment construction argv:

```json
["/home/ubuntu/.local/bin/uv", "--no-config", "sync", "--locked", "--no-install-project", "--no-managed-python", "--no-python-downloads", "--no-cache", "--no-build", "--python", "/home/ubuntu/.pyenv/versions/3.12.16/bin/python3.12", "--project", "/tmp/werkzeug-measurement-rm8jp3fr/werkzeug-build-ekqbzag0"]
```

Construction cwd: `/tmp/werkzeug-measurement-rm8jp3fr/werkzeug-build-ekqbzag0`

Construction environment key/value object (the exact closed construction environment):

```json
{"HOME": "/tmp/werkzeug-measurement-rm8jp3fr/construction-home-0itub6ie", "PATH": "/usr/bin:/bin", "TMPDIR": "/tmp/werkzeug-measurement-rm8jp3fr/construction-tmp-jxnxxwvi"}
```

Venv probe argv (same argv shape for all three phases):

```json
["/tmp/werkzeug-measurement-rm8jp3fr/werkzeug-build-ekqbzag0/.venv/bin/python", "-B", "-c", "import json,os,sys; print(json.dumps({\"base_executable\":sys._base_executable,\"base_executable_realpath\":os.path.realpath(sys._base_executable),\"base_prefix\":sys.base_prefix,\"executable\":sys.executable,\"prefix\":sys.prefix,\"real_executable\":os.path.realpath(sys.executable),\"version\":sys.version.split()[0]},sort_keys=True,separators=(\",\",\":\")))"]
```

| probe phase | exit | stderr | stdout shape |
|---|---:|---|---|
| `after_construction` | 0 | empty | canonical compact JSON + one newline |
| `before_werkzeug_multipart_vulnerable` | 0 | empty | canonical compact JSON + one newline |
| `before_werkzeug_multipart_patched` | 0 | empty | canonical compact JSON + one newline |

Audit run rows:

| run | order | exit | duration seconds | input dir |
|---|---:|---:|---:|---|
| `werkzeug_multipart_vulnerable` | 1 | 0 | 2.77 | `inputs/vulnerable/werkzeug` |
| `werkzeug_multipart_patched` | 2 | 0 | 2.77 | `inputs/patched/werkzeug` |

Exact audit argv arrays:

`werkzeug_multipart_vulnerable`:

```json
["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "HOME=/tmp/werkzeug-measurement-rm8jp3fr/audit-home-werkzeug_multipart_vulnerable-vsph465h", "TMPDIR=/tmp/werkzeug-measurement-rm8jp3fr/audit-tmp-werkzeug_multipart_vulnerable-qldqgq73", "LC_ALL=C.UTF-8", "MUMEI_SPEC_CACHE_DIR=", "PYTHON_DOTENV_DISABLED=1", "PYTHONHASHSEED=0", "MUMEI_BIN=/home/ubuntu/repos/mumei/target/debug/mumei", "PYTHONPATH=/home/ubuntu/worktrees/mumei-agent-werkzeug-pinned", "/tmp/werkzeug-measurement-rm8jp3fr/werkzeug-build-ekqbzag0/.venv/bin/python", "-B", "-m", "agent", "audit", "--code-file", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/inputs/vulnerable/werkzeug", "--language", "python", "--format", "json", "--output", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_vulnerable.audit.json", "--sarif-output", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_vulnerable.sarif.json", "--fail-on", "never"]
```

`werkzeug_multipart_patched`:

```json
["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "HOME=/tmp/werkzeug-measurement-rm8jp3fr/audit-home-werkzeug_multipart_patched-ryz_644p", "TMPDIR=/tmp/werkzeug-measurement-rm8jp3fr/audit-tmp-werkzeug_multipart_patched-4g8lqzo9", "LC_ALL=C.UTF-8", "MUMEI_SPEC_CACHE_DIR=", "PYTHON_DOTENV_DISABLED=1", "PYTHONHASHSEED=0", "MUMEI_BIN=/home/ubuntu/repos/mumei/target/debug/mumei", "PYTHONPATH=/home/ubuntu/worktrees/mumei-agent-werkzeug-pinned", "/tmp/werkzeug-measurement-rm8jp3fr/werkzeug-build-ekqbzag0/.venv/bin/python", "-B", "-m", "agent", "audit", "--code-file", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/inputs/patched/werkzeug", "--language", "python", "--format", "json", "--output", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_patched.audit.json", "--sarif-output", "/home/ubuntu/repos/mumei-demo/proofs/oss_positive_control_werkzeug_multipart_limit/werkzeug_multipart_patched.sarif.json", "--fail-on", "never"]
```

## 2. Environment and toolchain checks

| check | value |
|---|---|
| `dotenv_absent_in_mumei_agent_checkout` | `true` |
| `llm_api_key_absent` | `true` |
| `mumei_binary_sha256_match` | `true` |
| `mumei_spec_cache_dir_empty` | `true` |
| `openai_api_key_absent` | `true` |
| `pyproject_sha256_match` | `true` |
| `python_dotenv_disabled` | `true` |
| `python_version_match` | `true` |
| `uv_lock_sha256_match` | `true` |

Toolchain object in `run_manifest.json` is an exact echo of the pre-registered
`target_manifest.json` toolchain object. The three probe rows recorded the same
pinned base interpreter realpath, base prefix, executable, prefix, and Python
version required by the pre-registration.

## 3. Machine-surface counts recomputed from raw audit bytes

| run | findings | evidence tier counts | verification basis counts | severity counts |
|---|---:|---|---|---|
| `werkzeug_multipart_vulnerable` | 14 | `{spec_refinement_candidate: 1, unsupported_extraction: 12, verified_defect_evidence: 1}` | `{finite-static-observation: 12, refinement-counterexample: 1, z3: 1}` | `{error: 1, info: 13}` |
| `werkzeug_multipart_patched` | 14 | `{spec_refinement_candidate: 1, unsupported_extraction: 12, verified_defect_evidence: 1}` | `{finite-static-observation: 12, refinement-counterexample: 1, z3: 1}` | `{error: 1, info: 13}` |

### 3.1 Canonical pre-adjudication bucket counts

| run | positive-control candidates unconfirmed | unadjudicated machine findings | unsupported or inconclusive | environment or budget failure |
|---|---:|---:|---:|---:|
| `werkzeug_multipart_vulnerable` | 0 | 2 | 12 | 0 |
| `werkzeug_multipart_patched` | 0 | 2 | 12 | 0 |

## 4. Positive-control endpoint

- positive-control detection state: `inconclusive_environment_or_extraction`
- adjudication state: `pending_independent_human`
- vulnerable-run pre-registered machine candidates: 0
- the verified-defect-evidence rows in both runs concern `default_stream_factory` index/bounds behavior, not the pre-registered multipart accumulated-events resource-limit signature; they are not candidate rows and do not confirm or refute the selected advisory semantics
- patched-run machine findings before human adjudication: 14 (incomplete operational surface; not a complete noise-surface count)
- patched-run final true/false-positive split after human adjudication: not established because independent human adjudication is pending
- detection-state explanation: both audit processes exited zero and extraction was `full_success`, but the vulnerable run contains 12 `unsupported_or_inconclusive` rows and its per-function verification surface includes `unverifiable` statuses. Either condition independently prevents the pre-registered `missed_no_machine_candidate` endpoint. This is therefore not an infrastructure failure claim, not a detection, and not a machine-surface miss.

`candidate_unadjudicated` means at least one machine finding matched the pre-registered
candidate-selection surface. It does not mean the semantic signature was confirmed.
`missed_no_machine_candidate` would be a machine-surface miss for this pinned control,
not proof that no defect exists. `inconclusive_environment_or_extraction` means
environment/extraction/process/verification failure surfaces prevented a machine-surface
miss classification.

## 5. Extraction, verification, and failure surface

| run | extraction status | extraction full/partial/failed | top-level errors | verification status | file verification statuses |
|---|---|---:|---:|---|---|
| `werkzeug_multipart_vulnerable` | `full_success` | 2/0/0 | 0 | `refuted` | `{refuted: 1, verified: 1}` |
| `werkzeug_multipart_patched` | `full_success` | 2/0/0 | 0 | `refuted` | `{refuted: 1, verified: 1}` |

### 5.1 Per-function verification surface

| run | file | function verification status counts |
|---|---|---|
| `werkzeug_multipart_vulnerable` | `werkzeug/formparser.py` | `{refuted: 1, unverifiable: 10}` |
| `werkzeug_multipart_vulnerable` | `werkzeug/sansio/multipart.py` | `{unverifiable: 7}` |
| `werkzeug_multipart_patched` | `werkzeug/formparser.py` | `{refuted: 1, unverifiable: 10}` |
| `werkzeug_multipart_patched` | `werkzeug/sansio/multipart.py` | `{unverifiable: 7}` |

Per-function counts are machine-surface completeness evidence only; a `refuted` status is not defect truth before independent human adjudication.

## 6. Validator result

Post-execution evidence validation was run once after measurement:

```bash
python3 scripts/validate_werkzeug_positive_control_evidence.py proofs/oss_positive_control_werkzeug_multipart_limit --repo-root /home/ubuntu/repos/mumei-demo
```

Result: exit code 0, output `outcome: valid`.

Path-binding caveat: the validator binds recorded absolute artifact/input paths.
This evidence package is not path-relocatable as-is; copying the artifact root to
another path without the original path shape is expected to make validation
`not_established`. That is intentional fail-closed path binding, not evidence of
artifact mutation.

## 7. Digest-pin section

Every measurement count above is derived only from the raw artifacts below.

| artifact | bytes | sha256 |
|---|---:|---|
| `input_snapshot_manifest.json` | 1935 | `cbec065ccee672e98f23927704b754877e730e62ad73b861543b6dd619627f76` |
| `inputs/patched/werkzeug/formparser.py` | 15849 | `9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba` |
| `inputs/patched/werkzeug/sansio/multipart.py` | 11637 | `7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb` |
| `inputs/vulnerable/werkzeug/formparser.py` | 15305 | `f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a` |
| `inputs/vulnerable/werkzeug/sansio/multipart.py` | 11490 | `bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea` |
| `run_manifest.json` | 14038 | `5039580b1d6c70fe6309d2c81f222b2d3f41ff144b15ab34f938bc819dbbfd9d` |
| `target_manifest.json` | 7287 | `c76390579ba1e1bbadb97382d020f8a669b6f6991b3912f4b0b3724e4191696c` |
| `triage_verdicts.json` | 15688 | `f424cbc70c07c67c55caf618fb58500dc4852241a7cd825adc3adca6316ca18c` |
| `werkzeug-LICENSE.txt` | 1475 | `3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b` |
| `werkzeug_multipart_patched.audit.json` | 68691 | `93bbded1266e2a921a55f913826ee9ea725b11f07264b7feec843ed34a2ca58e` |
| `werkzeug_multipart_patched.sarif.json` | 3029 | `ca06144a51230faa93cd4a32963d64cf835547da7b26853586c68a1e4e66ebad` |
| `werkzeug_multipart_patched.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `werkzeug_multipart_patched.stdout.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `werkzeug_multipart_vulnerable.audit.json` | 68811 | `433767dab066d09da265ac695049f84ccb9a42cbdda0fd580cfb0ea223f9a0a6` |
| `werkzeug_multipart_vulnerable.sarif.json` | 3029 | `adce3ddd7e6011d8be825bab8d9ad3b320de4e302568c2523f4332a57cc11e8d` |
| `werkzeug_multipart_vulnerable.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `werkzeug_multipart_vulnerable.stdout.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

## 8. Deterministic offline recomputation

From the repository root after this evidence is merged, the closed artifact set,
operational shape, merge binding, freshness values, strict JSON shape, no-LLM lane,
human adjudication boundary, candidate rows, and detection state are checked by:

```bash
python3 scripts/validate_werkzeug_positive_control_evidence.py proofs/oss_positive_control_werkzeug_multipart_limit --repo-root .
```

The count tables can be recomputed solely from the pinned raw artifacts with:

```bash
python3 - <<'PY'
import collections
import json
import pathlib
import sys

sys.path.insert(0, "scripts")
from werkzeug_positive_control_common import candidate_match, pre_adjudication_bucket

root = pathlib.Path("proofs/oss_positive_control_werkzeug_multipart_limit")
manifest = json.loads((root / "target_manifest.json").read_text())
terms = manifest["positive_control"]["candidate_match_terms"]
out = {}
for run_id in ("werkzeug_multipart_vulnerable", "werkzeug_multipart_patched"):
    audit = json.loads((root / f"{run_id}.audit.json").read_text())
    buckets = collections.Counter(
        pre_adjudication_bucket(f, candidate_match(f, terms) if run_id == "werkzeug_multipart_vulnerable" else False)
        for f in audit["findings"]
    )
    out[run_id] = {
        "findings": len(audit["findings"]),
        "evidence_tiers": dict(sorted(collections.Counter(f.get("evidence_tier") for f in audit["findings"]).items())),
        "verification_basis": dict(sorted(collections.Counter(f.get("verification_basis") for f in audit["findings"]).items())),
        "severity": dict(sorted(collections.Counter(f.get("severity") for f in audit["findings"]).items())),
        "pre_adjudication_buckets": dict(sorted(buckets.items())),
    }
print(json.dumps(out, sort_keys=True, indent=2))
PY
```

## 9. Non-establishment boundaries

This report does not establish exploitability, deployment impact, CVSS correctness,
runtime memory ceilings, wire behavior, production acceptance, general detection rate,
correctness of the upstream patch, or semantic equivalence. The machine output is not
confirmed truth without independent human adjudication. This is not proof of correctness
and this is not proof of defect absence.
