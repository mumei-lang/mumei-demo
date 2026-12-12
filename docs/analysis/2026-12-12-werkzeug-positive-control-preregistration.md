# Pre-Registration: Werkzeug Multipart-Limit Positive-Control Audit Measurement

- **Status:** Pre-registered (`not_yet_executed`; no audit findings, detection counts, false-positive rates, or human verdicts are claimed here)
- **Date:** 2026-12-12
- **Cohort:** `werkzeug-multipart-limit-positive-control-2026-12-12`
- **Machine-frozen target manifest:** `proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json` (schema `mumei-demo.oss-positive-control-target-manifest/v1`, whose machine-readable `closed_environment` object is the binding form of the environment contract in this document; the document text and the manifest object must agree exactly and are cross-validated)
- **Complement to:** the Starlette form-limit positive-control cohort and the existing Track A real-OSS noise-floor cohort; this document does **not** modify, replace, re-score, or reinterpret either cohort

> **Evidence boundary:** This document freezes the measurement design before any
> Mumei audit output on the selected Werkzeug targets is inspected. Advisory
> metadata is a selection aid, not proof of defect truth. Machine output is not
> a confirmed true positive until the independent human adjudication required
> below is complete. No measured rate or verdict is reported in this document.

> **Inherited taxonomy note:** the detection-state taxonomy below already
> incorporates, as its baseline, the final post-amendment rules of the
> Starlette cohort (`inconclusive_environment_or_extraction`; the tightened
> operational failure/verification-surface interpretation; the corrected
> completeness rule under which `refuted` is a conclusive machine outcome only
> with a non-empty conclusive function projection). They are restated here in
> full so this document is self-contained; no amendment chain is required to
> read it.

## 1. Objective

Measure, on one pinned real-OSS vulnerable/patched pair:

1. whether the deterministic static audit lane emits any pre-registered
   positive-control candidate finding for the known Werkzeug multipart
   memory-limit enforcement omission in the vulnerable snapshot;
2. whether that candidate is confirmed as a true positive by independent human
   adjudication;
3. what findings the same lane emits on the paired patched snapshot, separated
   by evidence tier and human adjudication;
4. extraction/unsupported/environment-failure counts honestly, without folding
   them into passes or defect counts.

This is a positive-control complement because the existing Track A cohort had
zero confirmed true positives and therefore could not measure false-negative or
true-positive detection behavior. A single pair cannot estimate a general
false-negative rate; results are counts and detection states for this pinned
control only. This second control additionally varies the defect shape relative
to the Starlette control (accumulated-event memory enforcement omission inside
one parser pipeline rather than cross-branch parameter forwarding omission),
but two pairs still cannot estimate a general rate.

## 2. Non-goals and security boundary

This measurement does not establish or claim:

- exploitability of any real deployment;
- CVSS severity correctness, universal Werkzeug security, or complete absence
  of other defects in the patched snapshot;
- runtime performance, memory ceiling, wire behavior, or production acceptance;
- LLM-lane performance;
- a general detection rate across all resource-limit or security defect classes;
- correctness, adequacy, or semantic equivalence of the upstream patch.

No exploit server is started, no network attack is performed, no malicious
archive, oversized-payload, or command-execution payload is used, and target
code is never built, installed, imported, or executed as part of this
measurement. Candidate screening before selection was limited to public
advisory metadata and upstream source/diff reading; no in-memory reproduction
was performed for this target, and none is part of this measurement.

## 3. Target selection and contamination control

The human user selected Werkzeug after a comparison of candidates and before
any Mumei audit output on the selected Werkzeug targets was produced or
inspected. The instruction was verbatim "推奨の**werkzeug単独でお願いします**".

Selection-before-findings rule: no `mumei-agent audit` invocation may target
either pinned Werkzeug snapshot before this pre-registration is merged. If such
an invocation occurs, the measurement is void and may not be re-run under this
cohort without a new pre-registration.

## 4. Frozen upstream snapshots and exact input pins

Canonical repository: `https://github.com/pallets/werkzeug`

| role | tag | commit | files |
|---|---|---|---:|
| vulnerable positive control | `3.0.5` | `9caf72ac060181a3171d91fd12279e071df430ca` | 2 |
| patched negative control | `3.0.6` | `5eaefc3996aa5cc8c5237d8b82f1b89eed6ea624` | 2 |

Both tags are annotated upstream tag objects (`49af36e3cbda82f87662eecdc449219a029775ea`
for `3.0.5`, `a82e04edc3a8b1b99d38374237741d067d74b105` for `3.0.6`) resolving
to the commits above; the commit SHAs are the binding pins.

The audit scope is exactly `werkzeug/sansio/multipart.py` and
`werkzeug/formparser.py` in each snapshot (upstream repo paths
`src/werkzeug/sansio/multipart.py` and `src/werkzeug/formparser.py`; the `src/`
prefix is stripped in the artifact layout so the input directories mirror the
importable package). Tests, docs, unrelated release changes, dependency source,
and all other Werkzeug files are out of scope.

File-set rationale, determined by upstream diff inspection only (no execution):
the upstream fix commit range `3.0.5..3.0.6` touches exactly these two library
files for this advisory — `src/werkzeug/sansio/multipart.py` (the per-event
`max_form_memory_size` check inside `MultipartDecoder.receive_data`) and
`src/werkzeug/formparser.py` (the added accumulated-event `field_size`
enforcement inside `MultiPartParser.parse`). The semantic defect spans both:
the decoder enforces the limit only within a single event, while the parser
accumulates non-file field data across events without any cumulative check.
`src/werkzeug/security.py` also changed in the same release but belongs to the
unrelated `safe_join` advisory (`GHSA-f9vj-2wh5-fj8j`) and is excluded.
`formparser.py` imports the multipart event types from `sansio/multipart.py`,
so both files are required for the extraction lane to see the cross-file
enforcement omission; no other runtime dependency of these files is part of
the signature.

| snapshot | file | bytes | sha256 | upstream git blob |
|---|---|---:|---|---|
| vulnerable | `werkzeug/sansio/multipart.py` | 11490 | `bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea` | `fc873537877a2036449149cb43de4e679a925b6c` |
| vulnerable | `werkzeug/formparser.py` | 15305 | `f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a` | `e4b1f27fdec294785acc099e967ad1ddfdb4b53c` |
| patched | `werkzeug/sansio/multipart.py` | 11637 | `7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb` | `731be0336537c8ce283b9d8dca17be821c8c6afa` |
| patched | `werkzeug/formparser.py` | 15849 | `9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba` | `3c6875e265d3560a685d2f98d4f15bfbe0559112` |
| license artifact | `LICENSE.txt` | 1475 | `3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b` | `c37cae49ec77ad6ebb25568c1605f1fee5313cfb` |

The upstream license artifact is vendored as `werkzeug-LICENSE.txt` because the
small audited input files are redistributed in the evidence bundle. The license
file is not audited.

## 5. Positive-control semantic signature

Advisory identifiers used only for selection and external context:

- CVE: `CVE-2024-49767`
- GHSA: `GHSA-q34m-jh98-gwm2`
- PYSEC: `PYSEC-2026-3417` (the range covering `introduced: 2.0.0rc1`,
  `fixed: 3.0.6`; the sibling alias `PYSEC-2026-1860` covers the unrelated
  `<0.20.0` range)
- CWE: `CWE-400`

The pre-registered counting unit is **one cross-file resource-limit enforcement
omission**. The semantic signature is:

> In the vulnerable snapshot, `MultiPartParser.parse` in `formparser.py`
> accumulates non-file `Field` `Data` events into a per-field container without
> applying `max_form_memory_size` across the accumulated events, while
> `MultipartDecoder` in `sansio/multipart.py` raises `RequestEntityTooLarge`
> only when a single received chunk pushes one event's buffer over the limit.
> A large non-file multipart form field delivered across multiple chunks
> therefore bypasses the caller-configured memory limit, permitting memory
> exhaustion.

A machine finding is only a **positive-control candidate** when this exact
deterministic procedure returns true:

1. it belongs to the vulnerable run;
2. its `source_file` is a string. Normalize that string by replacing `\` with
   `/` and removing trailing `/` characters. The normalized string must end
   with exactly one of `inputs/vulnerable/werkzeug/sansio/multipart.py` or
   `inputs/vulnerable/werkzeug/formparser.py`;
3. build candidate text only from the finding fields `message`, `rule_id`,
   `title`, `description`, and `evidence`, in that order. Missing, null, or
   non-string fields are empty strings. Join the five values with U+001F. Then
   normalize the joined text exactly as Python `" ".join(text.casefold().split())`.
   Apply the same normalization to each exact pre-registered term:
   `max_form_memory_size`, `field size`, `memory limit`, `resource limit`,
   `unbounded form`, `form parser`, `multipart`, and `accumulated events`. The
   candidate predicate is true iff at least one normalized term is a substring
   of the normalized candidate text. The broad term `multipart` is intentional:
   candidate selection is recall-oriented and inclusive — it only decides which
   findings receive human scrutiny, never truth. Precision is entirely the job
   of the independent human adjudication step below;
4. independent human adjudication later decides whether it actually identifies
   the semantic signature above.

This deterministic string procedure is only a candidate-selection rule. It is
never, by itself, a confirmed true positive. A finding about an unrelated
defect, even in the same file, is not a positive-control detection.

## 6. Frozen toolchain and lane

Lane: `deterministic_static_lane_no_llm` (the environment contract below is
the prose form of the manifest's machine-readable `closed_environment` object:
construction `env -i`; exact keyset `HOME`, `LC_ALL`, `MUMEI_BIN`,
`MUMEI_SPEC_CACHE_DIR`, `PATH`, `PYTHONHASHSEED`, `PYTHONPATH`,
`PYTHON_DOTENV_DISABLED`, `TMPDIR`; fixed assignments `PATH=/usr/bin:/bin`,
`LC_ALL=C.UTF-8`, `MUMEI_SPEC_CACHE_DIR=` empty, `PYTHON_DOTENV_DISABLED=1`,
`PYTHONHASHSEED=0`; dynamic keys `HOME`,
`MUMEI_BIN`, `PYTHONPATH`, `TMPDIR` whose values are execution-time ephemeral
paths or pinned inputs; `inherited_env_permitted` false; `LLM_API_KEY` and
`OPENAI_API_KEY` absent by keyset exactness)

Pinned toolchain:

| component | pin |
|---|---|
| `mumei` commit | `becfff7bcabd343dc3539afed9efd8711ab5917d` |
| `mumei` binary sha256 | `cea02126aaf1edb4c77cfe6bf259a3d2cf0be8ac5363bff2b61b655ec89e8947` |
| `mumei` version | `mumei 0.7.4` |
| `mumei-agent` commit | `6fd0e97c457589b4e9f1e1fb1a1aa61f01401e09` |
| `mumei-agent` `uv.lock` sha256 at that commit | `89ddf15f27dd59e8655ba043c3df292e4a05ac98fe2087ee7e08c3c4652b52c8` |
| `mumei-agent` `pyproject.toml` sha256 at that commit | `ecbd79675763d7688bbee32ff4fc150e978879ab275bb833a841e9fad722a193` |
| Python runtime | `3.12.16` |
| `mumei-demo` commit | this pre-registration's merge commit on `main` |

The `mumei` binary pin intentionally matches the Starlette control so both
positive-control measurements share one verifier binary; the `mumei-agent`
commit is the post-EAFP-merge `develop` commit `6fd0e97c457589b4e9f1e1fb1a1aa61f01401e09`
(the merge commit of mumei-agent#1732). The `uv.lock`/`pyproject.toml` digests
at that commit happen to be identical to the Starlette pin because neither file
changed in between; this is verified fact, not an assumption.

Mandatory environment/process constraints:

- the audit process environment is constructed closed-world with `env -i` and the exact allowlist in the command shape below; `LLM_API_KEY` and `OPENAI_API_KEY` are absent from it by keyset exactness, and no other inherited variable may appear;
- `MUMEI_SPEC_CACHE_DIR` is explicitly set to the empty string;
- `PYTHON_DOTENV_DISABLED` is explicitly set to `1` so `.env` files in any ancestor directory cannot re-inject unset credentials;
- `PYTHONHASHSEED` is explicitly pinned to `0` for both audit processes. Hash randomization is a runtime semantic input: an unpinned seed makes hash iteration order process-dependent, so any hash-order-sensitive behavior in the audit pipeline would be an unrecorded execution input. The pin is a public fixed input, so the collision-resistance purpose of randomization is irrelevant here — this is a measurement harness, not a hostile-input server. Honest limitation: pinning the seed is a necessary condition for deterministic execution, not a sufficient one — identity-hash/address-dependent behavior, filesystem ordering, wall-clock time, and scheduler nondeterminism remain outside this pin and are not claimed closed;
- the pinned `mumei-agent` checkout contains no `.env` file and its environment is built from the pinned `uv.lock`/`pyproject.toml` bytes;
- `MUMEI_BIN` points exactly at the pinned binary whose SHA-256 is above;
- no LLM provenance sidecar is expected because zero LLM calls are permitted;
- forbidden flags: `--enable-native-replay`, `--enable-body-port`,
  `--auto-heal`, `--auto-migrate`;
- no target build, install, import, test, server, exploit, or native replay is
  permitted.

Frozen audit command shape, instantiated once per run — a JSON array of
exact argv tokens, never a shell string:

```
["/usr/bin/env","-i","PATH=/usr/bin:/bin","HOME=<fresh-empty-ephemeral-home>","TMPDIR=<ephemeral-tempdir>","LC_ALL=C.UTF-8","MUMEI_SPEC_CACHE_DIR=","PYTHON_DOTENV_DISABLED=1","PYTHONHASHSEED=0","MUMEI_BIN=<pinned-mumei-binary>","PYTHONPATH=<pinned-mumei-agent-checkout>","<venv-python-absolute-path>","-B","-m","agent","audit","--code-file","<absolute-artifact-input-dir>","--language","python","--format","json","--output","<artifact-root>/<run>.audit.json","--sarif-output","<artifact-root>/<run>.sarif.json","--fail-on","never"]
```

The array is the command: exactly these 28 tokens in exactly this order,
including the exact order of the environment-assignment tokens. No shell
interpretation, substitution, expansion, or control operator is permitted at
any point — the runner executes the array directly (exec form), so what the
run manifest records in `runs[].command` is byte-identical to what the
operating system was asked to execute, with each `<...>` placeholder
substituted by its pinned execution value. The `/usr/bin/env -i` exec form is
deliberate: the environment assignments are visible inside the recorded argv
itself rather than in an unrecorded subprocess env mapping, so a validator
can verify the closed environment from the command array alone. Redirect
tokens are forbidden inside the argv: stdout and stderr capture is a runner
contract, not shell syntax — the runner opens the row's `stdout`/`stderr`
final evidence files as exclusive-write handles (failing if the file already
exists) and passes them as the process's stdout/stderr file descriptors, so
no shell redirection, no temporary capture file, and no post-hoc copy exists.

HOME/TMPDIR freshness semantics are exact; exactly three properties are
machine-verifiable, while fresh-empty creation and never-reuse are runner
construction procedure attestations: every process in the measurement — the environment construction, each of the three
probe invocations, and each of the two audit processes — runs with its own
distinct fresh empty absolute ephemeral `HOME` and its own distinct fresh
empty absolute ephemeral `TMPDIR`. Cross-process reuse of either directory is
forbidden: a shared `HOME` would let the first audit's cache or user-site
state become unrecorded input to the second audit, so at minimum the
vulnerable and patched audits never share a `HOME` or a `TMPDIR`, and the
probe invocations use their own directories rather than the construction's or
any audit's. Each value must be an absolute path outside the evidence
artifact root, the pinned checkout, and the input roots, and each directory
must be created fresh and empty for its process and never reused. A validator
mechanically verifies exactly three properties from the recorded
`runs[].command` environment-assignment values and the construction/probe env
records alone: for every pair of distinct processes the `HOME` values differ
and the `TMPDIR` values differ (distinctness); every value is an absolute
path (absoluteness); no value lies inside the artifact root, the pinned
checkout, or the input roots (outsideness). Any sharing, reuse, relative
path, or inside-root value is fail-closed void surface. Fresh-empty creation
and never-reuse are NOT in that mechanically verifiable set: recorded path
values alone cannot prove post-hoc that a directory was created empty or
never reused — a path value carries no history. Those two properties are
runner construction procedure attestations — procedural guarantees of the
pinned harness execution procedure, verified by reviewing the runner, not
independently re-derivable from the recorded evidence. This narrowing is
deliberate: claiming machine verification for them would be an overclaim.

The audit process environment is closed by construction: `env -i` starts from
an empty environment, not from the invoker's inherited one, and exactly the
allowlisted assignments above are added. No other variable may appear. The
allowlist is minimal and each entry is justified: `PATH=/usr/bin:/bin` only so
the pinned Python and subprocesses resolve; `HOME` a fresh empty ephemeral
directory because Python/user-site tooling requires a valid home; `TMPDIR` the
ephemeral temporary directory; `LC_ALL=C.UTF-8` for deterministic byte decoding;
`MUMEI_SPEC_CACHE_DIR` explicitly empty; `PYTHON_DOTENV_DISABLED=1` so `.env`
files cannot re-inject anything; `PYTHONHASHSEED=0` so hash randomization is a
pinned public input rather than per-process unrecorded entropy; `MUMEI_BIN` and
`PYTHONPATH` the pinned inputs;
the Python interpreter is invoked by absolute path. Because the environment
keyset is exactly this allowlist, the absence of `LLM_API_KEY`,
`OPENAI_API_KEY`, or any other credential is proven by keyset exactness rather
than by subtraction from an unknown inherited set. The execution must record
the actual process environment key list in the run manifest (values of
`MUMEI_BIN`/`PYTHONPATH`/paths are recorded; no secret values can exist because
no secret-bearing key is in the allowlist) and a validator must compare it
against this exact keyset.

The two run identifiers are exactly `werkzeug_multipart_vulnerable` and
`werkzeug_multipart_patched`. Invocation order is fixed: vulnerable first,
patched second, and both outputs are preserved regardless of the first result.
Each audit process has a pre-registered external wall-clock limit of 10
minutes; an external timeout voids the measurement and permits no repeat under
this cohort. Input snapshots must be extracted with `git show
<pinned-commit>:src/werkzeug/<pinned-path>` (upstream repo paths carry the
`src/` prefix; artifact layout strips it). Extraction must verify every
pre-registered byte count, SHA-256, and upstream blob object id before audit
invocation.

Each audit process runs in a fresh empty ephemeral working directory outside
the evidence artifact root. The audit reads the artifact-resident pinned input
directory directly through an absolute path; no input copy is used. The audit
JSON, SARIF, stdout, and stderr outputs are written directly to their final
evidence-root filenames through absolute paths. The `.mumei/execution-log.jsonl`
side effect remains in the ephemeral working directory, is not vendored, and is
not measurement evidence. This procedure avoids both the closed-artifact-set
violation from the execution-log side effect and any evidence byte copying.

## 7. Closed execution artifact set

Artifact root: `proofs/oss_positive_control_werkzeug_multipart_limit`

After execution the root must contain exactly these files and no others:

- `target_manifest.json` (this pre-registered manifest, unchanged)
- `werkzeug-LICENSE.txt`
- `input_snapshot_manifest.json`
- `run_manifest.json`
- `inputs/vulnerable/werkzeug/sansio/multipart.py`
- `inputs/vulnerable/werkzeug/formparser.py`
- `inputs/patched/werkzeug/sansio/multipart.py`
- `inputs/patched/werkzeug/formparser.py`
- `werkzeug_multipart_vulnerable.audit.json`
- `werkzeug_multipart_vulnerable.sarif.json`
- `werkzeug_multipart_vulnerable.stdout.txt`
- `werkzeug_multipart_vulnerable.stderr.txt`
- `werkzeug_multipart_patched.audit.json`
- `werkzeug_multipart_patched.sarif.json`
- `werkzeug_multipart_patched.stdout.txt`
- `werkzeug_multipart_patched.stderr.txt`
- `triage_verdicts.json`

Before execution, only `target_manifest.json` exists in the root; the presence
of any other file before the measurement run is itself a contamination signal.

`triage_verdicts.json` is the adjudication artifact. Before independent human
adjudication exists it must state that confirmation is absent; it must not
manufacture human approval. If execution evidence is published before human
adjudication, all candidate/true-positive status remains explicitly
unconfirmed.

### 7.1 Required artifact shapes

The execution implementation may not invent alternate top-level shapes after
seeing findings. JSON artifacts must use exactly the keys below; no additional
keys are permitted. These shapes are operational evidence containers only and
do not themselves establish correctness or finding truth.

`input_snapshot_manifest.json` exact top-level keys:

- `target_manifest_sha256` — SHA-256 of `target_manifest.json`
- `extracted_at_utc` — extraction timestamp
- `extraction_method` — exactly `git-show-read-only`
- `files` — array with exactly one row per scoped input file; each row has
  exactly `run_id`, `artifact_path`, `source_path`, `source_commit`,
  `upstream_git_blob_sha1`, `bytes`, and `sha256`

`run_manifest.json` exact top-level keys:

- `target_manifest_sha256`
- `started_at_utc`
- `completed_at_utc`
- `mumei_demo_commit`
- `toolchain` — exact echo of the manifest toolchain object
- `environment_checks` — exactly the boolean keys `llm_api_key_absent`,
  `openai_api_key_absent`, `mumei_spec_cache_dir_empty`,
  `python_dotenv_disabled`, `dotenv_absent_in_mumei_agent_checkout`, `mumei_binary_sha256_match`,
  `uv_lock_sha256_match`, `pyproject_sha256_match`, and
  `python_version_match`
- `process_env_keys` — the exact sorted list of environment variable names the
  audit process was started with; a validator must compare it against the
  closed allowlist `HOME`, `LC_ALL`, `MUMEI_BIN`, `MUMEI_SPEC_CACHE_DIR`,
  `PATH`, `PYTHONHASHSEED`, `PYTHONPATH`, `PYTHON_DOTENV_DISABLED`, `TMPDIR`
  exactly. This
  keyset exactness is the machine-checkable proof that no LLM/API key or other
  inherited variable was present
- `harness_provenance` — runtime verification results recorded at execution
  (never a mere echo of the toolchain object). The object carries exactly the
  keys in the following closed enumeration and no others; a validator must fail
  closed on any missing key and on any extra key:
  `base_interpreter`, `checkout_pycache_free`, `checkout_startup_customization_free`,
  `checkout_venv_free`, `dotenv_absent_in_checkout`,
  `environment_built_from_pinned_lock`, `environment_construction_command`,
  `environment_construction_cwd`, `environment_construction_env_keyset`,
  `environment_construction_env_values`, `environment_construction_exit_code`,
  `mumei_agent_checkout_clean`, `mumei_agent_commit_match`,
  `mumei_agent_ignored_files`, `mumei_agent_untracked_files`,
  `pyproject_sha256_match`, `python_executable`,
  `python_executable_outside_checkout`, `uv_binary_path`,
  `uv_binary_sha256_match`, `uv_lock_sha256_match`, `uv_version`,
  `venv_probe_argv`, `venv_probe_base_executable_matches`,
  `venv_probe_base_prefix_match`, `venv_probe_cwd`, `venv_probe_env_keyset`,
  `venv_probe_executed_after_construction`,
  `venv_probe_executed_before_each_audit`, `venv_probe_runs`,
  `venv_probe_sys_executable_matches`,
  `venv_probe_sys_prefix_matches`, `venv_probe_version_matches`,
  `venv_python_distinct_from_base`, `venv_python_inside_build_root`,
  `venv_python_realpath_matches_base`. This single enumeration is the complete
  contract: no key is added by any later paragraph, and the paragraphs below
  only explain the meanings of keys already enumerated here

  Checkout binding keys: `mumei_agent_commit_match` (boolean: `git rev-parse
  HEAD` in the pinned checkout equaled the pinned commit at audit time),
  `mumei_agent_checkout_clean` (boolean: no modified and no untracked
  non-ignored files in the checkout), `mumei_agent_untracked_files` (array of
  relative paths; must be empty for a valid measurement),
  `mumei_agent_ignored_files` (array of ignored file relative paths, disclosed
  explicitly; emptiness is not required but every entry must be listed —
  nothing may be silently hidden by ignore rules. Each element is a relative
  file path, never a directory path standing in for its contents: the
  enumeration is exactly the output of `git ls-files --others --ignored
  --exclude-standard` run inside the pinned checkout, which lists every
  ignored file individually and never collapses ignored directories),
  `dotenv_absent_in_checkout` (boolean), `uv_lock_sha256_match` (boolean,
  recomputed at runtime), `pyproject_sha256_match` (boolean, recomputed at
  runtime), `environment_built_from_pinned_lock` (boolean: the Python
  environment was constructed from the pinned `uv.lock` bytes)

  Construction shape keys: `environment_construction_command` (a JSON array of
  exact argv tokens — never a shell string, so no quoting, escaping, or
  word-splitting ambiguity exists for a validator; the first token is the
  absolute path of the tool invoked, such as the pinned `uv` or Python
  executable, and every subsequent token is one exact argv element with no
  shell expansion), `environment_construction_cwd` (the absolute working
  directory the construction command ran in),
  `environment_construction_env_keyset` (the exact sorted list of environment
  variable names the construction process carried — construction is
  environment-sensitive and an unrecorded inherited variable makes the argv
  non-reproducible), `environment_construction_env_values` (an object with
  exactly the keys `HOME`, `PATH`, and `TMPDIR` carrying the exact values the
  construction process ran with; see below), and
  `environment_construction_exit_code` (integer; must be exactly zero).
  The construction shape itself is frozen so the argv is reproducible rather
  than incidental: an ephemeral build root outside the pinned checkout is
  created fresh; byte copies of the pinned `pyproject.toml` and `uv.lock`
  are placed in it and their SHA-256 recomputed against the toolchain pins
  before any build step (a drifted copy voids the measurement); the
  construction command is exactly `[<uv-absolute-path>, "--no-config",
  "sync", "--locked", "--no-install-project", "--no-managed-python",
  "--no-python-downloads", "--no-cache", "--no-build", "--python",
  "<base-python-absolute-path>", "--project", "<ephemeral-build-root>"]`
  run with cwd set to that same ephemeral build root, so the argv is
  independent of the caller's cwd. This exact argv is the independently
  dry-run-verified acceptance shape: with a pre-existing empty `TMPDIR` it
  exits zero, resolves exactly the locked dependency packages, and installs
  no project. `--no-config` leads
  the argv as a uv global option ahead of the subcommand — the position uv
  documents for global options and the shape independent dry-run verification
  confirmed accepted and project-metadata-preserving.
  `--no-managed-python` forbids uv substituting its own managed interpreter
  chain for the pinned base interpreter; `--no-cache` disables the uv cache
  entirely, which is why no `UV_CACHE_DIR` appears in the construction
  environment at all; `--no-build` forbids building from source
  distributions — the locked runtime dependencies are wheel-available, and a
  missing wheel is operational failure surface, never a reason to silently
  compile un-pinned build inputs. Network and package-index availability
  remain operational inputs — an honest limitation: the measurement is not
  claimed fully offline, only fully pinned for what it consumes. Each flag is
  load-bearing for closedness, verified against uv semantics: `--locked`
  forbids lockfile re-resolution; `--no-install-project` is required because
  the build root holds only the `pyproject.toml`/`uv.lock` byte copies — the
  audit code itself arrives exclusively through `PYTHONPATH` from the pinned
  checkout, so project installation (which would fail without the package
  tree and its readme, or worse, silently build from a partial copy) is
  disabled rather than repaired; `--no-config` closes uv configuration
  discovery — a fresh ephemeral `HOME` alone does not stop uv reading system
  or project-level `uv.toml`/`[tool.uv]` configuration, and undiscovered
  configuration is unrecorded execution input; `--no-python-downloads`
  forbids uv fetching interpreter bytes outside the pin set; and `--python
  <base-python-absolute-path>` pins the exact base interpreter — the absolute
  Python 3.12.16 interpreter whose version the harness verifies — so uv
  cannot select a different interpreter through `.python-version` files,
  PATH resolution, or its own managed-python chain. The construction
  environment keyset is exactly `HOME`, `PATH`, and `TMPDIR` — three names,
  no others, so `uv` cannot pick up credential-bearing or behavior-altering
  inherited configuration (there is no `UV_CACHE_DIR` because `--no-cache`
  disables the cache). The keyset alone is not enough: the run manifest
  records the exact values too — `environment_construction_env_values` is an
  object with exactly the keys `HOME`, `PATH`, and `TMPDIR`, where `PATH` is
  fixed `/usr/bin:/bin` and `HOME`/`TMPDIR` are absolute fresh ephemeral
  paths outside the pinned checkout, the evidence root, and the input roots
  (a validator must verify all three properties). `TMPDIR` must additionally
  be a pre-existing empty directory: uv creates temporary artifacts inside it
  and fails when it does not exist. The recorded `environment_construction_cwd` must
  equal that build root and `environment_construction_env_keyset` must equal
  exactly those three names sorted; any deviation is void surface.

  uv tooling keys: `uv_version` (the exact `uv --version` output string),
  `uv_binary_path` (the absolute path of the uv binary used), and
  `uv_binary_sha256_match` (boolean: the SHA-256 of the uv binary recomputed
  at construction time equals the pinned `uv_binary_sha256` in the target
  manifest toolchain object). The uv binary is local
  measurement tooling whose bytes are exactly reproducible, so it is
  digest-pinned like every other toolchain component: the pinned values are
  sha256 `fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313`
  and version `uv 0.13.13 (x86_64-unknown-linux-gnu)`. A digest mismatch
  voids the measurement — construction with unpinned tooling is not a
  reproducible measurement.

  Interpreter binding keys: `base_interpreter` (the object mechanized in
  the probe paragraph below); `python_executable` is exactly
  `<venv-python-absolute-path>`, never the base interpreter;
  `python_executable_outside_checkout` (boolean: the interpreter and the
  virtual environment live in an ephemeral path outside the pinned source
  checkout, so no checkout mutation can affect execution bytes);
  `checkout_venv_free` (boolean: no `.venv` exists anywhere inside the pinned
  checkout); `checkout_pycache_free` (boolean: no `__pycache__` directory or
  `.pyc` file exists anywhere inside the pinned checkout);
  `venv_python_inside_build_root` (boolean: the venv interpreter path is
  inside the ephemeral build root); `venv_python_realpath_matches_base`
  (boolean: `os.path.realpath` of the venv interpreter equals
  `os.path.realpath` of the base interpreter — a standard venv links its
  `bin/python` to the base interpreter, so requiring the realpath to stay
  inside the build root would be impossible by construction; what must hold
  instead is that the venv was built from exactly the pinned base
  interpreter); `venv_python_distinct_from_base` (boolean: the audit
  interpreter path is not the base interpreter path — the audit never runs
  the lock-bypassing base interpreter directly). Base versus venv interpreter
  separation: the two interpreter roles are distinct placeholders and must
  never be conflated. `<base-python-absolute-path>` is the pre-existing
  pinned Python 3.12.16 interpreter uv consumes as construction input; it
  exists before any build step. `<venv-python-absolute-path>` is exactly
  `<ephemeral-build-root>/.venv/bin/python` — the interpreter of the virtual
  environment the construction creates — and it is the interpreter every
  audit process runs. Running the audit with the base interpreter instead
  would silently bypass the lock-built dependencies, because the venv
  site-packages never enters `sys.path`; running construction with the venv
  placeholder would be circular, because it does not exist yet.

  Venv probe keys: `venv_probe_argv`, `venv_probe_cwd`,
  `venv_probe_env_keyset`, `venv_probe_executed_after_construction`,
  `venv_probe_executed_before_each_audit`, `venv_probe_sys_executable_matches`,
  `venv_probe_sys_prefix_matches`, `venv_probe_base_executable_matches`,
  `venv_probe_base_prefix_match`, `venv_probe_version_matches`, and the run-recording object
  `venv_probe_runs` specified below. The probe is a
  separate harness-invoked Python process, never a measurement inside the
  audit process — the audit process cannot observe itself for these values,
  so the probe is the machine-checkable substitute and its keys are honestly
  named `venv_probe_*`, never claimed to be audit-internal values. The probe
  is executed exactly three times per measurement, in this fixed phase order:
  once immediately after environment construction (phase
  `after_construction`), once immediately before the vulnerable audit process
  starts (phase `before_werkzeug_multipart_vulnerable`), and once immediately
  before the patched audit process starts (phase
  `before_werkzeug_multipart_patched`). The probe invocation is
  frozen byte-exactly: argv exactly `[<venv-python-absolute-path>, "-B",
  "-c", "<exact-probe-code>"]` where `<exact-probe-code>` is exactly this
  string, byte for byte, with no whitespace or token drift:

  `import json,os,sys; print(json.dumps({"base_executable":sys._base_executable,"base_executable_realpath":os.path.realpath(sys._base_executable),"base_prefix":sys.base_prefix,"executable":sys.executable,"prefix":sys.prefix,"real_executable":os.path.realpath(sys.executable),"version":sys.version.split()[0]},sort_keys=True,separators=(",",":")))`

  — the lexical venv interpreter path, never its
  `os.path.realpath` resolution, because Python locates `pyvenv.cfg` relative
  to the invocation path and a realpath'd invocation silently runs the base
  interpreter without the venv site-packages. The probe environment is the
  same closed `env -i` allowlist as the audit process (the exact keyset in
  the lane object) and its cwd is the ephemeral build root; both are recorded
  in `venv_probe_env_keyset` and `venv_probe_cwd`. Because that allowlist
  carries `PYTHONPATH` pointing at the pinned checkout, interpreter startup
  would execute any `sitecustomize.py` or `usercustomize.py` present there as
  unrecorded code — this closure is its own provenance key, not a rider on
  another scan: `checkout_startup_customization_free` (boolean: no
  `sitecustomize.py` and no `usercustomize.py` exists anywhere inside the
  pinned checkout — verified absent at pre-registration time), and their
  presence voids the measurement exactly as a `__pycache__` artifact does.

  `venv_probe_runs` is the machine-checkable execution record — argv alone
  proves nothing about what the probe observed, so the measured output is
  recorded, never merely the invocation: an array of exactly three rows in
  the fixed phase order above, where each row has exactly the keys `phase`
  (one of the three exact phase strings), `exit_code` (integer; any nonzero
  value voids the measurement), `stdout` (the raw probe stdout as a UTF-8
  string), `stderr` (string; any non-empty value voids
  the measurement — interpreter startup noise is contamination),
  `stdout_json` (the parsed probe stdout object with exactly the keys
  `base_executable`, `base_executable_realpath`, `base_prefix`,
  `executable`, `prefix`, `real_executable`, and `version` — seven keys,
  no missing or extra key, matching the
  `sort_keys` compact JSON the frozen code prints), and `env` (an object
  with exactly the nine keys of the audit closed allowlist —
  `HOME`, `LC_ALL`, `MUMEI_BIN`, `MUMEI_SPEC_CACHE_DIR`, `PATH`,
  `PYTHONHASHSEED`, `PYTHONPATH`, `PYTHON_DOTENV_DISABLED`, `TMPDIR` —
  carrying the exact values the probe process ran with; no missing or
  extra key). Each row has exactly these six keys — `phase`, `exit_code`,
  `stdout`, `stderr`, `stdout_json`, `env` — and no others. The recorded
  `env` values are what make the three mechanically verifiable freshness
  properties (distinctness, absoluteness, outsideness) checkable
  for probe processes: a validator verifies the static assignments
  (`PATH` exactly `/usr/bin:/bin`, `LC_ALL` exactly `C.UTF-8`,
  `MUMEI_SPEC_CACHE_DIR` exactly empty, `PYTHON_DOTENV_DISABLED` exactly
  `1`, `PYTHONHASHSEED` exactly `0`) and the pinned dynamic values
  (`MUMEI_BIN` the pinned binary path, `PYTHONPATH` the pinned checkout
  path) byte-exactly, and verifies `HOME`/`TMPDIR` absoluteness,
  outsideness, and cross-process distinctness across the construction,
  all probe rows, and both audit processes — the keyset alone would
  leave the values, and with them the freshness property, unverifiable. The raw `stdout` is not
  decorative: a validator must verify byte-for-byte that `stdout` equals
  `json.dumps(stdout_json, sort_keys=True, separators=(",",":"))` plus
  exactly one trailing newline. This makes the parse strict and total —
  the whole stdout must be exactly one compact canonical JSON object and
  one newline; an extra output line, a missing newline, two newlines, or
  malformed JSON are all void surface. Prefix extraction, lenient parsing,
  or scanning for the JSON object inside noise output is forbidden — the
  canonical equality check is the only accepted comparison. A missing row,
  an extra row, or wrong phase order is fail-closed void surface. A validator
  verifies every probe claim directly from the recorded `stdout_json`
  values of these rows — never from the argv alone. The aggregate booleans
  are derived across all three rows: a `*_matches` boolean is true only
  when the predicate holds in every row. `venv_probe_executed_after_construction`
  is the derived boolean that the `after_construction` row exists and is
  well-formed; `venv_probe_executed_before_each_audit` is the derived
  boolean that both audit-phase rows exist and are well-formed. The
  booleans mean exactly: `venv_probe_sys_executable_matches`
  (probe `sys.executable` equals the lexical
  `<ephemeral-build-root>/.venv/bin/python` invocation path),
  `venv_probe_sys_prefix_matches` (probe `sys.prefix` equals exactly
  `<ephemeral-build-root>/.venv`), `venv_probe_base_executable_matches`
  (the base-interpreter comparison of the probe output, mechanized below),
  `venv_probe_base_prefix_match`
  (probe `sys.base_prefix` equals the base interpreter installation root,
  mechanized below),
  `venv_probe_version_matches` (probe reports exactly the pinned
  `python_version` `3.12.16`).

  `base_interpreter` mechanizes the base-interpreter comparison: a harness
  provenance object with exactly the keys `path`, `realpath`, and
  `installation_root`, where `path` is byte-identical to the token following
  `--python` in the recorded construction argv (the construction input and
  the audit-time comparison share one recorded value — no parallel truth),
  `realpath` is `os.path.realpath` of that path recomputed at execution
  time, and `installation_root` is exactly
  `os.path.dirname(os.path.dirname(realpath))`. The comparison rules are
  fixed mechanically: in every probe row
  `stdout_json["real_executable"]` must equal `base_interpreter["realpath"]`;
  `stdout_json["base_executable_realpath"]` — the realpath canonicalization
  of the base executable as recorded by the probe at execution time, so the
  validator compares recorded values only and never recomputes a realpath
  against a live filesystem — must equal `base_interpreter["realpath"]`;
  and `stdout_json["base_prefix"]` must equal
  `base_interpreter["installation_root"]`. Because every input to these
  comparisons is recorded evidence, a validator can re-derive consistency
  even in an environment where the pinned interpreter no longer exists —
  the recorded object is the comparison input, never a live recomputation. The sys cross-checks, not the argv string, are
  what prove the venv was actually entered. All boolean false values void the
  measurement. The construction command is no longer merely narrated in the
  execution report: it is a machine-readable provenance field. All boolean
  false values, a nonzero construction exit code, or a non-empty
  `mumei_agent_untracked_files` array void the measurement

  Ignored execution bytes closure: `mumei_agent_ignored_files` disclosure is
  retained for transparency but is never a substitute for execution-bytes
  pinning. Import-affecting artifacts inside the checkout are execution input
  bytes the pin cannot see, so `__pycache__` directories and `.pyc` files must
  be exactly zero inside the checkout before either audit process starts, and
  the virtual environment must not exist inside the checkout at all — the
  pinned lock-built environment lives at an ephemeral path outside it, and the
  audit runs through that outside interpreter by absolute path

  Bytecode generation prevention: the frozen audit command shape carries `-B`
  immediately after the interpreter absolute path, so CPython never writes
  bytecode cache files at all. This is required, not cosmetic: without `-B`,
  importing `agent` with `PYTHONPATH` pointing at the writable pinned checkout
  would auto-generate `__pycache__/*.pyc` inside the checkout during the audit
  itself, voiding the measurement under the zero-count requirement by the
  harness's own hand. `-B` is preferred over extending the environment keyset
  with `PYTHONDONTWRITEBYTECODE=1`: the exact keyset stays minimal and the
  prevention is visible in the command shape recorded in the run manifest
- `preregistration_merge_commit` — the exact `main` merge commit of this
  pre-registration, recorded after merge; the execution machinery hardcodes it
  before running and a validator must verify (a) it is an ancestor of the
  execution checkout's `main` HEAD, (b) its tree contains both
  `target_manifest.json` and this pre-registration document byte-identical to
  the pinned inputs, and (c) every audit process start timestamp — each run
  row's own `started_at_utc`, not merely the top-level run start — is after
  the merge commit timestamp
- `preregistration_doc_sha256` — SHA-256 of this pre-registration document as
  merged, pinned in the execution PR once the merge commit exists; binds the
  protocol text itself into the evidence so the rules being validated are not
  self-declared mutable text
- `runs` — exactly two rows in fixed vulnerable-then-patched order; each row
  has exactly `run_id`, `order`, `command`, `workdir`, `input_dir`,
  `audit_json`, `sarif_json`, `stdout`, `stderr`, `exit_code`,
  `started_at_utc`, `duration_seconds`, and `external_timeout_seconds`;
  `started_at_utc` is the audit process start timestamp of that row's own
  process — never merely the top-level run start — as an ISO 8601 UTC
  timestamp with a `Z` designator; a malformed, missing, timezone-less, or
  non-UTC value is fail-closed evidence/void surface. A validator must verify
  each row's `started_at_utc` is strictly after the
  `preregistration_merge_commit` timestamp (audit before merge is void), and
  the vulnerable row's start precedes the patched row's start (execution
  order is machine-checkable, not narrative); `input_dir` is the
  artifact-relative pinned input directory (`inputs/vulnerable/werkzeug` or
  `inputs/patched/werkzeug`); `<absolute-artifact-input-dir>` is exactly the
  absolute path to that directory. With `--fail-on never`, zero is the expected
  process exit code; a nonzero exit code is process/operational failure surface
  and prevents a vulnerable-run machine-surface miss. `duration_seconds` must be
  nonnegative and must not exceed `external_timeout_seconds`; exceeding the
  external wall-clock bound is inconsistent with the runner contract and is
  fail-closed evidence/void surface, not a machine-surface miss

`triage_verdicts.json` exact top-level keys:

- `target_manifest_sha256`
- `adjudication_state` — one of `pending_independent_human`, `partial`, or
  `complete`
- `positive_control_detection_state` — one of the five states defined below
- `rows` — one row per machine finding, or an empty array when there are no
  machine findings; each row has exactly `run_id`, `file`, `finding_index`,
  `fingerprint`, `bucket`, `candidate_match`, `adjudicator`, `source_lines`,
  and `rationale`

A machine finding means an entry in the audit JSON top-level `findings` array.
`finding_index` is the zero-based index in that array and `fingerprint` is the
finding fingerprint copied verbatim. `candidate_match` is boolean and records
only the pre-registered candidate-selection rule, never truth. `source_lines`
is an array of pinned source line references and is empty before adjudication.
`rationale` is a non-empty string.

The pinned audit output must expose a recognized verification-status surface:
directory and per-file `verification_status` values in exactly `verified`,
`refuted`, `unverifiable`, or `no_runtime_atoms`; optional per-file
`function_verification` values in exactly `verified`, `refuted`, `unverifiable`,
or `blocked`; and optional directory `function_verification` as a mapping from
file label to that same per-function mapping. Missing, malformed, or unknown
verification-status vocabulary is malformed evidence/void surface, never a
machine-surface miss.

Before human adjudication, `adjudicator` must be null, `bucket` must not be
`positive_control_true_positive`, `positive_control_candidate_refuted`,
`false_positive`, or `unrelated_true_defect`, and rationale must state that
independent human adjudication is pending. After
adjudication, `adjudicator` is a pseudonymous reviewer identifier, never an
automated identity.

## 8. Attempt, void, and no-repeat rules

Exactly one audit invocation per run is permitted after input pinning succeeds.

The measurement is void and must not be repeated under this cohort if any of
the following occur:

1. an audit invocation deviates from the frozen command shape or forbidden
   flags appear;
2. an input byte count, SHA-256, git blob, commit, tag role, file list, or
   artifact filename differs from this pre-registration;
3. either audit process has an `llm_usage` representation other than absent/null/`calls: 0`, any LLM key is set, `PYTHON_DOTENV_DISABLED` is missing or not `1`, any file result has `spec_extraction_llm` other than exactly `false`, any finding has evidence tier `llm_hypothesis`, or any LLM provenance sidecar exists. `llm_usage` absent/null means only zero recorded usage and is not, by itself, proof of zero LLM calls;
4. target code is built, installed, imported, tested, served, exploited, or
   natively replayed;
5. an audit invocation starts before the pre-registration merge commit exists,
   or the recorded `preregistration_merge_commit` is not an ancestor of the
   execution checkout's `main` HEAD, or the merge commit tree does not contain
   both `target_manifest.json` and this document byte-identical to the pinned
   inputs, or `preregistration_doc_sha256` does not match the document bytes in
   the merge commit tree;
6. output content is inspected and then the run is repeated, edited, or
   selectively discarded;
7. any artifact is missing, extra, malformed, or overwritten after inspection;
8. either audit process exceeds the 10-minute external wall-clock limit;
9. an operational/extraction error is hidden rather than reported as
   `environment_or_budget_failure` or `unsupported_or_inconclusive`;
10. a `.venv` directory, a `__pycache__` directory, or a `.pyc` file exists
    anywhere inside the pinned `mumei-agent` checkout at audit time, the
    interpreter path is inside the checkout, or the environment construction
    exit code is nonzero.

A pre-audit infrastructure failure before either audit process starts (for
example, a git object fetch failure) may be recorded as `not_executed` and the
measurement may be attempted once later, but no audit output may exist from the
failed setup. Once either audit process starts, its output must be preserved
regardless of outcome.

## 9. Outcome taxonomy and reporting endpoints

Every machine finding is classified into exactly one row in
`triage_verdicts.json`:

| bucket | meaning |
|---|---|
| `positive_control_candidate_unconfirmed` | pre-registered candidate on vulnerable run, not yet independently confirmed |
| `positive_control_true_positive` | candidate independently human-confirmed as identifying the semantic signature |
| `positive_control_candidate_refuted` | candidate independently human-refuted as not identifying the semantic signature |
| `unadjudicated_machine_finding` | machine finding that is not a positive-control candidate and has not yet received independent human adjudication |
| `unrelated_true_defect` | human-confirmed real defect unrelated to the positive-control signature |
| `false_positive` | human-refuted finding |
| `unsupported_or_inconclusive` | unsupported construct, parser limitation, solver unknown/timeout, or insufficient evidence |
| `environment_or_budget_failure` | toolchain/process/budget failure |

Before independent human adjudication, bucket assignment is deterministic and
uses only the machine finding plus the pre-registered candidate rule: a
vulnerable-run candidate is `positive_control_candidate_unconfirmed`. Otherwise,
the finding `message` is normalized with the same casefold/whitespace rule as
candidate matching. If it contains `mumei verify failed to start`, or contains
one of `timeout`, `timed out`, or `deadline exceeded` together with one of
`mumei`, `z3`, `solver`, `verify`, or `verification`, it maps to
`environment_or_budget_failure`. Otherwise, if it contains `mumei verify failed`,
`status=unknown`, `solver unknown`, `z3 unknown`, `input_error`, or
`inconclusive`, it maps to `unsupported_or_inconclusive`. Otherwise `evidence_tier: environment` or
`triage_bucket: operational` maps to `environment_or_budget_failure`; otherwise
`evidence_tier: unsupported_extraction` or `triage_bucket: model_limitation`
maps to `unsupported_or_inconclusive`; every other machine finding is
`unadjudicated_machine_finding`. This operational mapping is not human truth
adjudication and does not confirm or refute any finding.

Positive-control detection state is exactly one of:

- `missed_no_machine_candidate` — no pre-registered machine candidate exists in
  the vulnerable run; the vulnerable-run extraction/failure surface is complete
  (`extraction_summary.status` is `full_success`, with no errors or rate-limited
  skips); the vulnerable audit process exit code is zero; the vulnerable run has
  no environment/extraction failure rows; and its verification surface is
  complete and conclusive (directory `verification_status` is `verified` or
  `refuted`, every file result is `verified` or `refuted`, and every present
  per-function status is `verified` or `refuted`). If the directory status is
  `refuted`, a non-empty directory `function_verification` projection with only
  conclusive statuses is required; if a file status is `refuted`, a non-empty
  per-file `function_verification` projection with only conclusive statuses is
  required. Recognized directory/file verification statuses are exactly
  `verified`, `refuted`, `unverifiable`, and `no_runtime_atoms`; recognized
  per-function statuses are exactly `verified`, `refuted`, `unverifiable`, and
  `blocked`. `refuted` is a conclusive machine outcome for verification-surface
  completeness, not confirmation of defect truth; `unverifiable`, `blocked`,
  and `no_runtime_atoms` are incomplete or inconclusive for this endpoint.
  This is a machine-surface miss for this control without needing human
  confirmation;
- `inconclusive_environment_or_extraction` — no pre-registered machine candidate
  exists in the vulnerable run, but the vulnerable-run extraction/failure surface
  is incomplete (`extraction_summary.status` is not `full_success`, errors or
  rate-limited skips are present), the vulnerable audit process exit code is
  nonzero, the verification surface is incomplete or inconclusive under the rule
  above, or at least one vulnerable-run machine finding is classified
  `environment_or_budget_failure` or `unsupported_or_inconclusive`; this is not
  a machine-surface miss and not a detection;
- `candidate_unadjudicated` — at least one candidate exists but no valid
  independent human adjudication exists;
- `confirmed_detected` — at least one candidate is independently confirmed;
- `candidates_refuted` — all candidates are independently refuted.

The patched-run noise endpoint is the count and tier breakdown of findings on
`werkzeug_multipart_patched`, reported before and after human adjudication. If
the patched process exit is nonzero or its extraction/verification surface is
incomplete, that count is reported only as an incomplete operational surface,
not as a complete noise-surface measurement. Zero findings on the patched run
is not proof of correctness or defect absence; it is only zero machine findings
in this narrow scope.

## 10. Independent human adjudication boundary

No automated reviewer, LLM-simulated identity, producer self-review, rehearsal
verdict, or synthetic verdict sheet can convert a candidate into
`positive_control_true_positive` or classify patched-run findings as final true
or false positives. Conversion requires at least one real human adjudicator who
did not produce the machine output, did not select the target, and did not
author the pinned audit implementation, and who inspects the pinned source
bytes and finding text under this protocol.

The adjudicator may see machine findings because their task is to classify
them, but they must record per-finding rationale tied to pinned source lines.
They must not edit raw audit outputs. Invalid or incomplete verdict sheets are
not scored. Until that happens, detection state can never be reported as
`confirmed_detected`, and no production acceptance claim may be made.

## 11. Execution report requirements

The execution report under `docs/analysis/` must include:

1. exact command invocations, timestamps, environment boolean checks, and
   attempt count;
2. a dedicated digest-pin table with byte count and SHA-256 for every file in
   the closed artifact set;
3. counts recomputed solely from pinned raw artifacts, with a deterministic
   offline recomputation command;
4. the positive-control detection state and explicit adjudication state;
5. explicit non-establishment boundaries from this document;
6. no secrets, environment dumps, credential values, exploit payloads beyond
   the already pinned source files, or unrelated local paths.

## 12. Digest-pin section for pre-registered inputs

These pins freeze input bytes before execution. They are not measurement
results.

| artifact | bytes | sha256 |
|---|---:|---|
| vulnerable `werkzeug/sansio/multipart.py` | 11490 | `bbf5cbb3af2dbcfd803bbd3862ae73660ed9374037dd241a65f404e3482c76ea` |
| vulnerable `werkzeug/formparser.py` | 15305 | `f6d38540d88e220c2b62d43a17bc01a8c64778d8b6ece58247e3b5b45f61ea0a` |
| patched `werkzeug/sansio/multipart.py` | 11637 | `7cc1a063d0af3034603602a8cf3d9c048a7488dd84304d8820e061df4ebf11cb` |
| patched `werkzeug/formparser.py` | 15849 | `9a4acff23e02631b61b98b4d44fb129ffc71ceca4b2c94657238293cd00605ba` |
| upstream `LICENSE.txt` | 1475 | `3b49dcee4105eb37bac10faf1be260408fe85d252b8e9df2e0979fc1e094437b` |
