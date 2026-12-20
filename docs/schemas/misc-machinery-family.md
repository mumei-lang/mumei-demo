# Canonical layout spec — misc machinery family

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.intent-fidelity-adversarial/v1`,
`mumei-demo.intent-fidelity-adversarial-result/v1`,
`mumei-demo.output-equivalence-policy/v1`,
`mumei-demo.port-prompt-ablation/v1`, `mumei-demo.scenario-evidence/v1`,
`mumei-demo.independent-model/v1`, `mumei-demo.golden-path-live-llm-lane/v0`,
`mumei-demo.charter-baseline-review/v1`, `mumei-demo.schema-registry/v0`.

## 1. Artifact identities

- `intent-fidelity-adversarial/v1` + `intent-fidelity-adversarial-result/v1`
  — adversarial port corpus definition and per-corpus result, written/checked
  by `scripts/check_adversarial_port_corpus.py`
- `output-equivalence-policy/v1` — the output-equivalence policy whose hash
  pins port-fidelity-gate decisions (`scripts/port_fidelity.py`,
  `output_policy_hash`)
- `port-prompt-ablation/v1` — prompt ablation measurement written by
  `scripts/run_port_prompt_ablation.py`
- `scenario-evidence/v1` — scenario evidence artifact written by
  `scripts/scenario_evidence.py`. The separate
  [external check display](#external-check-display) is not part of its gates.
- `independent-model/v1` — independent model evidence written by
  `scripts/record_model_evidence.py`/`scripts/scenario_evidence.py`
- `golden-path-live-llm-lane/v0` — live-LLM golden-path lane artifact written
  by `scripts/run_golden_path_live_llm.py`
- `charter-baseline-review/v1` — charter baseline review artifact written by
  `scripts/review_charter_baseline.py`
- `schema-registry/v0` — the schema registry's own schema: the registry
  artifact (`schemas/registry.json`) written by
  `scripts/build_schema_registry.py` with keys `schema`, `phase`, `entries`;
  deterministic output (sorted, digest-stable), CI drift gate enforced

## 2. Binding and versioning notes

Every artifact in this family follows the repository-wide honesty contract:
finite evidence is never semantic equivalence, approval, correctness, or
adequacy; degraded states are explicit, never fabricated.

### External check display

To opt in, add an `external_check` selector to `scenario.json`. The
runner copies it to `result.json`. Paths refer to regular files relative to
the result directory, not the scenario source directory. Symlinks inside
the result directory are not followed:

```json
{
  "external_check": {
    "claim": "recorded/claim.json",
    "current_inputs": {
      "artifact": "current/evidence.json",
      "toolchain": "current/toolchain.json",
      "options": "current/options.json",
      "profile": "current/profile.json"
    }
  }
}
```

Place a historical claim at the selected claim path. Select the current
replay artifact and manifests independently of the historical bundle, using
the exact bytes and manifest formats the checker uses. Do not compare a
claim to its own archived inputs to infer current freshness. If files are
added after the scenario finishes, reopen the dashboard or CLI report to
recompute the comparison, or regenerate the static Markdown report.

The reports recompute `external_check_freshness` from the upstream
[`mumei.external-check-claim/v1`](../../schemas/external-check-claim.schema.json)
claim and the four inputs, ignoring any stored projection:

- `freshness_only`: all four SHA-256 digests match. The outcome is historical
  and the report digest is a reference, not verified here.
- `stale`: only the changed dimensions are shown, not the old outcome or
  report reference.
- `unavailable`: invalid or missing claim or input. No outcome is shown.

Reading the report never reruns the checker or writes to its inputs. This
comparison does not confirm environment premises or alter certificate
acceptance, grades, verdicts, or existing evidence gates. The external schema
is owned upstream; the local schema registry tracks this repository's IDs.

## 3. Changelog

- 2026-12-06: initial binding — schema registry batch D.
