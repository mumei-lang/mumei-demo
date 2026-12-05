# Schema registry design — migration golden path hardening item 1 (docs-first)

Status: design draft for orchestrator review. Implementation is deferred until
after round-6 measurement completes, per the prioritization decision
(schema registry first, candidate-ID stability second).

## Problem statement

Artifact schemas in the golden path are implicit and scattered: 22+ distinct
`mumei-demo.*` schema strings are emitted across producer scripts with
inconsistent versioning (v0/v1/v18 coexist with no documented meaning), no
central inventory, and no enforcement that a schema string is unique to one
layout. The round-4 consumer finding demonstrated the defect class concretely:
the same schema string `mumei-demo.iteration2-replay-sidecar/v0` was used for
two incompatible layouts (round-3 ad-hoc vs round-4 one-shot), and the consumer
had to shape-sniff to disambiguate — a schema versioning defect by any
definition. Consumer contracts currently depend on per-artifact canonical
specs written after the fact (the semantic-copy canonical spec pattern),
never on a registry the consumer can enumerate up front.

## Design proposal

### 1. Registry artifact

A single machine-readable registry `schemas/registry.json` (committed,
digest-pinned) with one entry per schema:

```json
{
  "schema": "mumei-demo.schema-registry/v0",
  "entries": [
    {
      "id": "mumei-demo.iteration2-semantic-copy-measurement/v0",
      "owner": "scripts/measure_iteration2_semantic_copy.py",
      "layout_spec": "docs/iteration2/semantic_copy_canonical_spec.md",
      "layout_spec_sha256": "<digest of the spec bytes>",
      "status": "active",
      "registered_at_commit": "<commit sha>"
    }
  ]
}
```

`status` is exactly one of `active` / `deprecated` / `frozen` (frozen =
historical artifact layout, never emitted again, kept so old evidence stays
interpretable — the round-N frozen machinery pattern applied to schemas).

### 2. Versioning rules (verbatim, enforcement targets)

- a schema string is permanently bound to one layout — **never reuse a schema
  string for an incompatible layout** (the round-4 defect class)
- incompatible layout change ⇒ version bump (`v0` → `v1`); the old entry is
  never removed, it transitions to `frozen` or `deprecated`
- compatible additions (new optional fields) may keep the version but must be
  recorded in the layout spec's changelog section
- version integers carry no freshness meaning — `v18` beside `v0` is fine;
  what matters is layout uniqueness per string

### 3. Enforcement machinery (phase 2)

- CI gate: every schema string emitted by any producer script must be
  registered — an unregistered schema fails the lane (scan producer scripts
  for schema literals plus golden artifact inspection)
- layout spec digest binding: the registry pins the spec bytes; editing the
  spec without updating the pin fails closed — same supersession discipline
  as measurement reports
- artifact validation: validators resolve the layout spec through the
  registry, never through ad-hoc shape sniffing

### 4. Consumer contract binding (phase 3)

The registry is the enumeration surface for consumer compatibility profiles:
the consumer reads registry entries (id + layout spec digest) and binds its
validators to pinned spec digests. Divergence reconciliation then has exactly
one canonical reference per schema — the consumer-pilot#217 semantic-copy
episode is the motivating incident, and the canonical-spec document pattern
generalizes into the registry's `layout_spec` field.

## Phasing

- **phase 1** (implementation start, post-round-6): registry artifact +
  inventory of the existing 22+ schemas, each registered as-is with status
  and owner — no behavior change, pure inventory
- **phase 2**: CI enforcement gate + layout specs for the schemas that lack
  them (largest work item — specs must be written per schema, using the
  semantic-copy canonical spec as the template)
- **phase 3**: consumer binding — coordinated with consumer-pilot adaptation,
  never unilateral

## Acceptance criteria (verifiable)

- every schema string emitted in CI artifacts resolves to exactly one
  registry entry
- no two entries share a schema string with different layout spec digests
- the round-4 sidecar defect class is impossible by construction: emitting an
  unregistered or double-registered schema string fails closed in CI

## Honest costs

- layout-spec authoring for 22+ existing schemas is the bulk of the work and
  is mostly transcription of implicit behavior into explicit contracts —
  valuable but slow; phased so measurement work never blocks on it
- registry churn risk: schemas under active iteration churn pins; mitigated
  by the compatible-addition rule keeping versions stable for additive change
