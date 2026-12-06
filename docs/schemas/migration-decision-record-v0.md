# Canonical layout spec — `mumei-demo.migration-decision-record/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Human decision record for a migration lane row, validated by
`scripts/validate_decision_record.py` before application.

## 2. Layout and validation semantics

- `schema` — exactly `mumei-demo.migration-decision-record/v0`
- `lane` — must exactly equal the target lane; wrong-lane records never apply
- `row` — non-empty string naming an open row in the lane; decisions
  targeting closed or nonexistent rows fail closed

The validator enforces targeting fail-closed: untargeted, wrong-lane, or
closed-row records never apply. When `--packet` is supplied the record must
answer the packet bytes; `--open-rows` supplies the lane's open row ids.

## 3. Binding and versioning notes

The record is a human decision artifact: validation is mechanical targeting
and shape checking, never a judgment of the decision's correctness.

## 4. Changelog

- v0 (2026-12-06): initial binding — schema registry batch D.
