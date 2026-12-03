# `_ymd2ord` golden-path implementation slice

Date: 2026-12-03
Issue: mumei-demo#475
Candidate: `dateutil.tz._tzfile._CalendarOffset._ymd2ord`

## What this slice establishes

This slice converts the candidate-selection analysis into a deterministic repository fixture:

- a reviewed non-vacuous Mumei contract at `scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm`
- an R1-R11 requirement classification artifact at `scenarios/real_migration_ymd2ord/requirements.json`
- a deterministic fixture checker at `scripts/check_ymd2ord_golden_path.py`
- pinned finite host observations, including leap-year and pre-epoch boundaries
- mutation controls for the epoch ordinal, day offset, leap correction, and month table

The contract is intentionally bounded to `1970 <= year <= 9999` and valid Gregorian month/day inputs. Invalid dates and Python-specific `bool` behavior are not silently modeled. Pre-epoch dates inside that range are covered; years before 1970 are outside the first contract domain and remain `needs_review` in R11.

## Specification refinement found during implementation

The first implementation draft used `719162` as the epoch ordinal. Direct inspection of the host semantics showed that `datetime.date(1970, 1, 1).toordinal()` is `719163`. This is not an implementation-detail cleanup: it changes every ordinal by one and is exactly the class of hidden assumption the golden path is intended to expose. The reviewed contract, fixture observations, and mutation controls now pin `719163`.

## Evidence boundary

The `.mm` verification result is contract evidence for the reviewed Mumei model. The host rows are finite observations from a pinned source revision. Neither artifact proves that the Python implementation and the Mumei atom are semantically equivalent across the entire host domain. That boundary is encoded in the fixture output and tested.

## Remaining golden-path work

The full #475 acceptance criteria still require integration into the scenario/evidence-pack path, consumer-side trust-boundary reporting, and a generated evidence pack. This slice deliberately stops after the deterministic reviewed-contract fixture so that the traceability and evidence-edge foundations can land independently.

## Consumer trust-boundary slice

`scripts/verify_ymd2ord_evidence.py` now provides the first consumer-side re-check for the fixture. It recomputes digest-pinned artifact identity, reruns the deterministic fixture checks, and reruns `mumei verify` when a binary is available. The report separates established finite observations from explicitly unestablished edges: whole-domain host semantic equivalence, business/domain adequacy, and years before 1970. This is still narrower than the full chain-evidence pack required by #475; it is the trust-boundary substrate that later evidence-pack integration can reuse.

## Scenario integration

`scenarios/real_migration_ymd2ord/scenario.json` now exposes the slice through the standard scenario harness. A local real run with the debug `mumei` binary passed all three steps: contract verification, deterministic fixture re-check, and consumer trust-boundary re-check. The harness reported COMPLIANT (8/8). The scenario evidence remains bounded: it does not upgrade finite observations into host semantic-equivalence evidence.

## Evidence-pack completeness slice

The evidence pack now carries the original generated weak `true/true` artifact as provenance only, with `adoption_evidence=false`. This preserves the adoption-noise evidence that motivated the migration review without letting verification success on a vacuous artifact count as migration support. `requirements.json` also records structured domain decisions for month/day/year constraints, and the consumer re-check now reruns the seven pinned mutation controls. Six are rejecting controls; the valid-month-precondition mutation is intentionally recorded as an accepted fidelity gap because the total if-chain makes verification insensitive to dropping that precondition. The consumer report separates assumed constructor-invariant correspondence and unsupported invalid-date host behavior from the explicit `not_established` gaps. The boundary matrix now also pins epoch, pre-epoch, month rollover, leap/non-leap, century leap/non-leap, and adjacent monotonicity observations; rows before 1970 remain outside the reviewed contract rather than expanding its formal domain.
