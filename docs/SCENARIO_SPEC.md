# Scenario Specification

## Environment premise references

The finite serial line-reader scenario lists `environment_premise_ids` in
its `scenario.json`. The scenario contract checker resolves each exact ID
against the adjacent `environment-premise-ledger.json`. The v1 schema in
`schemas/environment-premise-ledger.schema.json` is a copy of the producer
schema so this check also works without a sibling checkout.
To run the check locally, use `python3 scripts/check_scenario_contracts.py`
with `jsonschema` installed.

This checks the declaration only: it distinguishes `assumed` from `tested`
and rejects malformed ledgers or unknown IDs, but does not test whether a
premise holds, change run verdicts, or promote any evidence.

## Opt-in scenario evidence

`charter_gate_demo` and the optional `record_execution_demo` opt into evidence aggregation; other scenarios need no
new configuration. This is an additive `result.json` contract, identified by
`evidence_summary.schema = "mumei-demo.scenario-evidence/v1"`, not a new Seal
Grade or compiler DSL. Other result fields retain their existing meanings.

```json
{
  "evidence_requirements": {
    "claims": [{
      "step": "verify_correct",
      "source": "project/correct.mm",
      "atom": "clamp_dose",
      "minimum_grade": "G4",
      "require_complete": true,
      "require_discriminating": false,
      "evidence_kind": "z3"
    }],
    "steps": {"verify_correct": "S1_charter_acceptance_verify_correct"},
    "charter_steps": [],
    "artifacts": ["project/charter.lock"],
    "declared_assumptions": ["The reviewed contract captures the requirement."],
    "unverified_connections": ["The deployed implementation is not connected."],
    "out_of_scope": ["Production deployment."]
  }
}
```

- `claims` and `steps` must be non-empty. Every selector uses an exact step,
  output-relative source, and fully qualified atom name; no fuzzy resolution.
  Duplicate selectors, duplicate Claim Book atom names, and duplicate step or
  evidence-entry identifiers are rejected. The same atom name in two different
  source files is not ambiguous when each selector names its source and step.
- Required claim steps must be `PASS`. Required execution steps must be
  `PASS`, `REJECTED`, or `CERTIFIED` and have the exact declared `harness_stage`.
  `charter_steps` is a subset of required steps whose parsed Charter report must
  also be available and match the expected pass/rejection. A rejection is an
  execution observation, not a proof of its candidate.
- Every selected claim and reachable recorded dependency must have fresh
  evidence at or above `minimum_grade`. Required claims always reject unresolved,
  transitive, and non-exact dependency coverage, without changing the Claim Book
  grades. `require_complete` defaults to true and cannot be disabled. Cycles
  terminate; completeness is only about the
  dependencies recorded in the Claim Book, not a new whole-program analysis.
- `require_discriminating` requires non-empty, fully killed controls; otherwise
  controls are displayed without claiming they ran. Missing observations are
  shown as unavailable; reported contradictions remain failures. Assumed
  clauses and the verifier's trusted base remain visible even on a satisfied
  limited model check.
- `evidence_kind`, when present, pins the reported evidence kind of the claim
  and every claim in its dependency coverage to an exact value (for example
  `z3`), so a requirement that intends model proof cannot be satisfied by
  finite replay or trusted-base evidence with the same grade — including one
  reached transitively. The key is optional; leaving it out keeps the claim's
  kind displayed but unconstrained. A present value must be a non-empty
  string — `null` or `""` are rejected like other malformed requirement
  fields, never treated as absent.
- `dependency_kinds`, when present, pins the reported evidence kind per claim:
  a mapping from claim atom to required kind. It may name the selected claim
  itself or any claim in its dependency coverage, so a mixed-kind chain (for
  example a `z3` proof over a `replay` helper) can pin each claim's own kind.
  Every named claim must appear in the coverage — a pin naming a claim
  outside it fails closed. Named claims keep their pin on top of a uniform
  `evidence_kind`: both keys constrain independently, a per-claim pin never
  overrides the uniform one. Unnamed claims stay unconstrained by the map.
  Values must be non-empty strings.
- `content_hash` and `proof_hash`, when present, pin the selected claim's
  reported producer hashes to exact values, binding the requirement to the
  reviewed bytes rather than the atom name alone — a same-atom claim
  regenerated with different bytes no longer satisfies it. Each pin applies
  only to the claim itself; dependency evidence stays gated by grade,
  freshness and coverage completeness. A claim missing the pinned field
  fails closed. Values must be non-empty strings.
- `artifacts` are additional mandatory inputs/reports (for example the Charter,
  lock, and project configuration). All source/certificate/Claim Book/step-log
  identities are also collected. Paths must stay within the output directory;
  escaping symlinks are rejected. No environment variables or credentials are
  added to the evidence report.
- All description fields are arrays of text, not verdicts. They cannot waive a
  missing required step, claim, control, or artifact. Unknown configuration keys
  (including `optional` claim overrides) are rejected. Requirement changes are
  reviewable specification changes, not evidence that the old requirement was
  met; the report includes a canonical requirements SHA-256 for comparison.

The runner writes `evidence_requirements`, `evidence_identities` (relative path
to SHA-256), and `evidence_summary` into the result and saves the summary in
`harness_state.json` before returning failure. The summary contains `status`
(`satisfied` or `incomplete`), selected `claims`, `execution_observations`,
`independent_models`, `declared_assumptions`, `reported_trusted_base`, `unverified_connections`,
`out_of_scope`, `identities`, and diagnostic `issues`. Source contracts, control
results, observation counts, certificate version/integrity, generator versions,
and direct/transitive dependency diagnostics are retained per claim.

The summary's version governs these additional fields; older results without
`evidence_requirements` keep the previous behavior. Unsupported Claim Book
schemas and certificate versions fail closed. Markdown, compact JSON, summary,
highlights, and CLI readers recompute the summary from the local artifacts and
never trust a previously saved `satisfied` string. Deletion or substitution of
bound artifacts downgrades the displayed overall status to `FAIL`; it cannot
upgrade a prior failure. Report-generation exit codes retain their previous
meaning (rendering success is not scenario acceptance).

Hashes are local snapshot correspondence checks, not signatures, proof of
semantic equivalence, or evidence of a deployed execution. The collector and
reviewed requirements are trusted. Editing both an artifact and its snapshot
metadata is outside this integrity check. Keep the result with its original
output tree (including its symlink target); recollect after moving inputs.
The initial report adds no absolute paths or timestamps to its summary and
uses stable ordering. Existing raw runner metadata is unchanged.

### Optional independent model reports

`evidence_requirements.independent_models` is an optional list of exact
selectors. It does not change claim grades or the existing observation schema:

```json
{
  "step": "audit_model",
  "report": "model/model.json",
  "required_theorems": ["MumeiLean.AuthorizationModel.accepted_authorized"],
  "sources": ["source/MumeiLean/AuthorizationModel.lean"]
}
```

The step must also be required in `steps` and succeed as `PASS` or `CERTIFIED`,
not an expected rejection or skip. The report and every source must be listed
in mandatory `artifacts`; source names are relative to the model report's
directory. The report schema is `mumei-demo.independent-model/v1`, with
`status: "passed"`, an `inputs` map from those exact source names to SHA-256,
and a nonempty `theorems` object. Every theorem needs `status: "passed"`,
`axioms` containing only the standard `propext`, `Classical.choice`, `Quot.sound`
allowlist, and empty `disallowed`. Required theorem names must be present, and
the report must declare exactly that `axiom_allowlist` in sorted order.
Unknown schemas, incomplete source sets, mismatched identities, absent required
theorems and any rejected theorem fail closed. The record-model collector also
checks its complete current named theorem set against a fresh upstream audit.

The summary adds an `independent_models` array containing audited theorem
counts, selected source identities and kernel axioms, **without an effective
grade**. Shared Markdown/CLI/dashboard rendering labels it independent model
proof, not implementation correspondence. Descriptions, local hashes and a
successful model audit cannot upgrade finite Python observations to proof.
The collector and its imported tools remain trusted; these reports are not
authenticated certificates or complete dependency/toolchain archives.

Each scenario lives under `scenarios/<name>/` and is driven by `scenario.json`.

## Top-level fields

```json
{
  "name": "Human readable name",
  "version": "1.0.0",
  "description": "What the scenario proves",
  "layers": ["l1_z3", "l2_agent", "l3_lean"],
  "harness_contract": {
    "policy": "scenario-harness/v1",
    "acceptance_path": ["l1_z3", "l2_agent", "l3_lean"],
    "state_dir": "{output_dir}",
    "intent": "Original scenario requirement or audit goal",
    "artifact_contracts": [
      "Every produced artifact is listed in the step artifacts array.",
      "Every verifier gate is represented by expected_exit and expected_patterns."
    ]
  },
  "intent_fidelity": {
    "source_intent": "Original scenario requirement or audit claim.",
    "success_criteria": [
      "Unsafe path is rejected by its diagnostic gate.",
      "Correct/generated path is accepted and emits declared evidence."
    ],
    "drift_risk": "Where generated artifacts could diverge from the source intent."
  }
}
```

`layers` controls which sections run and render. Use
`["l1_z3", "l2_agent"]` for two-layer demos or add `"l3_lean"` for Lean-backed
three-layer demos.

## Layer steps

Each layer contains a `steps` array.

```json
{
  "id": "verify_property",
  "name": "Z3 Property Verification",
  "repo": "mumei",
  "command": "{mumei_bin} verify {mumei_repo}/path/to/file.mm",
  "cwd": "{mumei_repo}",
  "expected_exit": 0,
  "expect_failure": false,
  "expected_patterns": ["Verification passed"],
  "artifacts": ["property.proof.json"],
  "optional_toolchain": "lake",
  "optional_path": "{mumei_lean_repo}/MumeiLean/Example.lean",
  "depends_on": ["previous_step"]
}
```

### Fields

- `id`: unique step identifier within the scenario.
- `name`: display name for dashboards.
- `repo`: logical repository label.
- `command`: shell command to execute.
- `cwd`: optional working directory. Defaults to the demo repository root.
- `expected_exit`: required expected process exit code.
- `expect_failure`: marks an expected rejection. If the actual exit matches,
  dashboards render `REJECTED` instead of `PASS`.
- `expected_patterns`: substrings that must appear in stdout or stderr.
- `artifacts`: files expected under `{output_dir}` after the step.
- `optional_toolchain`: executable name. If missing from `PATH`, the step is
  `SKIPPED`.
- `optional_path`: file or directory path. If missing, the step is `SKIPPED`.
- `depends_on`: step IDs that must have `PASS`, `REJECTED`, or `CERTIFIED`
  status before this step runs.

### Harness metadata (recommended)

NLAH-style scenario policies can attach harness metadata at the top level and
per step. The runner treats these fields as pass-through report evidence: they
do not change command execution, but they are copied into `result.json` so CLI
reports, dashboards, and later ablation tooling can reason about artifact
contracts without re-reading the source scenario. See
[`docs/HARNESS_CONTRACTS.md`](HARNESS_CONTRACTS.md) for the stage-contract
definitions and scenario-to-evidence mapping.

Top-level `harness_contract` fields:

- `policy`: versioned contract name, e.g. `scenario-harness/v1`.
- `acceptance_path`: layer order that must produce evidence for the scenario to
  be considered complete.
- `state_dir`: persistent state directory; normally `{output_dir}`.
- `state_file`: optional harness state path. The runner always writes
  `harness_state.json` under the scenario report directory and records that path
  in `result.json`.
- `intent`: one sentence describing the user-facing proof/demo intent.
- `artifact_contracts`: human-readable obligations that all steps must satisfy,
  including files read, files generated, verification evidence, dashboard
  evidence, and downstream trust gates.
- `intent_fidelity`: recommended top-level object that records:
  - `status`: traceability label, e.g. `TRACEABLE`.
  - `score`: optional numeric alignment score.
  - `source_intent`: the original requirement, bug class, or audit claim.
  - `success_criteria`: checklist of evidence required to satisfy the intent.
  - `drift_risk`: where generated code/spec/proof artifacts could diverge from
    the original intent.

The runner also enriches every `result.json` with `harness_state_file`,
`verification_evidence`, `artifact_payloads`, and `intent_fidelity_summary` so
dashboards can render contract compliance, intent traceability, and artifact
previews without shelling out to per-step logs.

Per-step fields:

- `harness_stage`: stable stage label such as `S1_z3_rejection`,
  `S2_agent_preview`, or `S3_lean_certification`.
- `artifact_contract`: files or report keys this step must produce or preserve.
- `verifier_gate`: concise statement of the acceptance gate represented by
  `expected_exit`, `expected_patterns`, `expect_failure`, and `depends_on`.
- `failure_taxonomy`: expected failure class when the step rejects or escalates.

Recommended stage labels:

- `S1_z3_rejection_*`, `S1_z3_acceptance_*`, and `S1_z3_regression_*` for
  `l1_z3` bug-detection, proof-certificate, and E2E gates.
- `S2_agent_extraction_*`, `S2_agent_generation_*`, and
  `S2_agent_preview_*` for `l2_agent` natural-language, code-generation, and
  dry-run gates.
- `S3_lean_certification_*` and `S3_lean_bridge_*` for `l3_lean` proof-build
  and certificate-bridge gates.

Example:

```json
{
  "id": "verify_correct",
  "name": "Z3 Correct Implementation Verification",
  "repo": "mumei",
  "command": "{mumei_bin} verify {root_dir}/scenarios/example/correct.mm --proof-cert --output {output_dir}/scenario.proof.json",
  "expected_exit": 0,
  "expected_patterns": ["Verification passed"],
  "artifacts": ["scenario.proof.json"],
  "harness_stage": "S1_z3_acceptance",
  "artifact_contract": ["scenario.proof.json"],
  "verifier_gate": "Mumei/Z3 accepts the corrected atom and writes a proof certificate."
}
```

## Narrative (optional)

A top-level `narrative` object lets each scenario provide its own story text
for the runner banner and the CLI report. All fields are optional; missing
fields fall back to generic defaults.

```json
{
  "narrative": {
    "intro": [
      "Step 1: LLM generates code...",
      "Step 2: mumei verifies the code..."
    ],
    "before": "Short BEFORE summary used by the CLI report",
    "after": "Short AFTER summary used by the CLI report",
    "steps": {
      "<step_id>": {
        "<status>": {
          "icon": "❌",
          "headline": "Headline shown in the runner banner",
          "follow_up": ["additional indented lines"]
        }
      }
    }
  }
}
```

`<status>` is the lowercase step status (`pass`, `rejected`, `certified`,
`fail`, `skipped`). The matching entry is rendered in the runner banner when
the step finishes with that status.

## Placeholders

Commands and `cwd` can use:

- `{mumei_repo}`
- `{mumei_lean_repo}`
- `{mumei_agent_repo}`
- `{mumei_agent_python}`
- `{mumei_bin}`
- `{root_dir}`
- `{output_dir}`

Values come from CLI arguments, `repos.env`, or defaults next to this repo.
The runner also exports these values as environment variables and sets
`MUMEI_STD_PATH` to `{mumei_repo}/std` unless it is already defined.
`{mumei_agent_python}` defaults to `MUMEI_AGENT_PYTHON` from `repos.env`,
`{mumei_agent_repo}/.venv/bin/python` when it exists, or the current Python
interpreter.

## Adding a scenario

```bash
cp -R scenarios/_template scenarios/regtech_policy
vim scenarios/regtech_policy/scenario.json
./scripts/run_scenario.sh regtech_policy
python3 scripts/generate_report.py reports/regtech_policy/latest/result.json --format markdown
```

`run_scenario.sh` writes both `result.json` and a per-scenario `report.md`.
The standalone `--format markdown` command regenerates that report from any
saved result file.

## NLAH-style harness contract guide

Use a harness contract when a scenario needs explainable artifact flow across
Z3, agent, Lean, reports, and dashboard summaries.

1. Put the stage order in `harness_contract.acceptance_path`. This should match
   `layers`, including non-standard orders such as `["l2_agent", "l1_z3"]` for
   natural-language generation flows.
2. List the files read by the scenario in `harness_contract.artifact_contracts`.
   Include scenario `.mm` files, forge task JSON, natural-language text, sibling
   Lean modules, and any generated input consumed by a later stage.
3. List generated evidence in the same contract. At minimum, every scenario
   should map `result.json`, `report.md`, per-step logs, proof certificates,
   Lean certificates, and `dashboard/summary.md` when applicable.
4. Add per-step `harness_stage`, `artifact_contract`, and `verifier_gate` so the
   result report can explain which gate each artifact proves.
5. Add `intent_fidelity` to state the original requirement, the evidence needed
   to satisfy it, and any drift risk from generated intermediate artifacts.

Gate semantics by stage:

- `l1_z3` reads scenario code and accepts/rejects with Mumei/Z3 diagnostics;
  proof-producing acceptance steps should write `*.proof.json`.
- `l2_agent` reads natural-language or forge-task inputs and writes generated
  artifacts (`extracted_spec.json`, `generated.mm`) or dry-run evidence.
- `l3_lean` reads L1 proof certificates and Lean assets, then writes
  `*.lean-cert.json` or records a `SKIPPED` optional-proof gate.

Stop execution or block downstream trust when a command exits unexpectedly,
required patterns are missing, required artifacts are absent, or a `depends_on`
gate did not finish with `PASS`, `REJECTED`, or `CERTIFIED`.

## Medical Device CI scenario

The scenario uses `layers: ["l1_z3", "l3_lean"]`, expected-failure Z3 steps for
unsafe insulin pump states, normal verification steps for the correct
controller, `depends_on` to keep Lean behind successful L1 proof output,
`optional_toolchain: "lake"`, and `optional_path` for the proof module so CI can
report `SKIPPED` rather than failing when optional Lean proof assets are
unavailable.

## Two-layer RegTech skeleton

```json
{
  "name": "RegTech Policy",
  "version": "0.1.0",
  "description": "Verify policy checks with Z3 and preview agent remediation.",
  "layers": ["l1_z3", "l2_agent"],
  "l1_z3": {
    "steps": [
      {
        "id": "policy_verify",
        "name": "Policy Verification",
        "repo": "mumei",
        "command": "{mumei_bin} verify {mumei_repo}/examples/regtech.mm",
        "expected_exit": 0,
        "expected_patterns": ["Verification passed"],
        "artifacts": []
      }
    ]
  },
  "l2_agent": {
    "steps": [
      {
        "id": "agent_policy_dryrun",
        "name": "Agent Policy Dry Run",
        "repo": "mumei-agent",
        "command": "{mumei_agent_python} -m agent forge --tasks-dir {mumei_agent_repo}/forge_tasks --task regtech_policy.json --mumei-repo {mumei_repo} --dry-run",
        "cwd": "{mumei_agent_repo}",
        "expected_exit": 0,
        "expected_patterns": [],
        "artifacts": []
      }
    ]
  }
}
```
