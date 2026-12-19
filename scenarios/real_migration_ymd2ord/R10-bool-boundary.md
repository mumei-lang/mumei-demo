# R10: Python bool inputs at the bounded-model boundary

[#940](https://github.com/mumei-lang/mumei-demo/issues/940) pins an **unapplied**
formalization candidate for R10 in
[`r10_formalization_candidate.json`](r10_formalization_candidate.json). The live
R10/REQ-R10 rows remain `unformalized`, and live `linked_clauses` remains empty.

The candidate contract is [`r10_candidate/bool_boundary.mm`](r10_candidate/bool_boundary.mm).
It intentionally lives outside the live `mumei/` input surface so an unapplied
candidate cannot change decision-application revalidation or look like accepted
lane input before a separate application PR. It makes the bounded input
representation explicit: `bool_to_i64` maps `False`
to `0` and `True` to `1`; `int_like_to_i64` selects that conversion only when
the bounded-model `is_bool` tag is true; `ymd2ord_int_like_epoch_day` applies
the existing year/month/day range, calendar, and leap-year constraints to the
converted integers before calling `ordinal.ymd2ord_epoch_day`.

A bool-valued year therefore converts only to `0` or `1` and cannot satisfy the
normal `1970..9999` year domain. That consequence is documented as boundary
interpretation, not promoted as a separate vacuous proof. The wrapper's solver
precondition-satisfiability evidence is the positive non-vacuity check for
valid tagged integer inputs in the bounded model.

[`spec_validation_r10_bool_boundary_candidate.json`](spec_validation_r10_bool_boundary_candidate.json)
is candidate-scoped validation, not a live `*_reqlinked.json` supplementary
shard. It validates the proposed REQ-R10 row only and does not validate or
authorize live row promotion. `is_bool` is a bounded-model input tag, not proof
of Python host type dispatch. The candidate does not claim implementation
approval, production acceptance, business adequacy, host type-dispatch
equivalence, or finite observation/hash equality as sufficient formalization
evidence.

The consumed R10 decision packet schema has no `linked_clauses` member and its
historical bytes are immutable. Exact future linkage is therefore pinned only
in the candidate's digest-bound `proposed_traceability_row.linked_clauses`, to
be applied — if at all — by a separate validation-supported decision
application PR.

Consumer recheck:

```bash
python3 scripts/check_ymd2ord_r10_formalization_candidate.py
python3 -m pytest tests/test_ymd2ord_r10_formalization_candidate.py -q
```

## Source SHA-256 pins

- [`r10_candidate/bool_boundary.mm`](r10_candidate/bool_boundary.mm): `c80302160d3c3e346814cdd62ddac06a76ed4531350edca335b5887a69f1e317`
- [`r10_candidate/bool_boundary.proof.json`](r10_candidate/bool_boundary.proof.json): `c1ba58df0f621d2b09571266db3e9262cf157e3d90ea7062e596d07f0bcd3dd0`
- [`r10_formalization_candidate.json`](r10_formalization_candidate.json): `fee2694c1bf93f650de968d4826ea3fbf2ebf49b3aceb28513254d8b68834b4e`
- [`spec_validation_r10_bool_boundary_candidate.json`](spec_validation_r10_bool_boundary_candidate.json): `1ee4e0a452abca951fdb17017b03e52ff7b77c0bc04bacd278ac34c2e16d6c95`
