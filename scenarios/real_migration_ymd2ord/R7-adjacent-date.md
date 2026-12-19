# R7: Adjacent dates in the bounded Mumei model

[W7-3](https://github.com/mumei-lang/mumei-demo/issues/937) formalizes R7 in
[`mumei/adjacent_date.mm`](mumei/adjacent_date.mm). The atom takes two ordered
Gregorian date triples, both in the existing model's integer-year domain
`1970..9999`. Its precondition defines adjacency by calendar rules, not by
subtracting ordinal outputs: the next day within a month, the first day after
the last day of a month (including the Gregorian leap-year rule), or January 1
after December 31. The body calls the unchanged `ymd2ord_epoch_day` on the
second date; the postcondition equates that result to the call on the first
date plus one. Mumei discharges this relation for symbolic inputs satisfying
the precondition using the callee's functional postcondition. The test suite
also verifies the callee's own body against that postcondition.

Validated with Mumei develop at
[`2a50eeab7f67a225112b76fd659d2c9ed3118899`](https://github.com/mumei-lang/mumei/commit/2a50eeab7f67a225112b76fd659d2c9ed3118899).
From the repository root, after building the sibling develop CLI:

```bash
MUMEI_BIN="$PWD/../mumei/target/debug/mumei" python3 -m pytest tests/test_ymd2ord_adjacent_date.py tests/test_ymd2ord_r7_formalization_candidate.py -q
```

The test requires a reachable, proved postcondition, rejects both
`ensures: false` and an incorrect two-day delta, and checks concrete
admission/rejection cases separately. Those cases are controls, not the
source of the symbolic proof.

This is additive source-level verification of the Mumei model. It does not
cover Python behavior (including booleans and exceptions), dates outside
the stated domain, native correspondence, or host semantic equivalence.
The historical golden-path traceability row and pre-existing evidence-pack
chain still record the original single-output contract: their R7 row recorded the
[#810 accept decision](https://github.com/mumei-lang/mumei-demo/issues/810#issuecomment-7723032601)
without a clause in that contract. The additive R7 artifacts below do not
rewrite those historical artifacts or that decision. Neither the decision nor
this new model proof establishes human approval, business adequacy, or
production/release acceptance.

[#939](https://github.com/mumei-lang/mumei-demo/issues/939) pinned the
unapplied formalization candidate in
[`r7_formalization_candidate.json`](r7_formalization_candidate.json) and the
generated certificate in [`mumei/adjacent_date.proof.json`](mumei/adjacent_date.proof.json).
The consumed decision packet schema has no `linked_clauses` member and cannot be
mutated without breaking its historical digest, so the exact clause links are
pinned in the candidate's proposed traceability row. The candidate remains
`candidate_unapplied` as a historical emission state.

[#961](https://github.com/mumei-lang/mumei-demo/issues/961) applies those exact
candidate clauses to the live R7/REQ-R7 rows through the disclosed application
in `proofs/human-decision-application/ymd2ord-r7-formalization/`. The application
pins byte-exact before/after copies and fails closed on digest mismatch, missing
validation support, or undisclosed post-epoch divergence. Because
`adjacent_epoch_day` lives in the importing `adjacent_date.mm`, validation is
split by the atom-subset rule: the primary ymd2ord requirement-linked artifact
explicitly scopes REQ-R7 out, while
[`spec_validation_r7_adjacent_reqlinked.json`](spec_validation_r7_adjacent_reqlinked.json)
independently validates the exact REQ-R7/adjacent atom subset after regenerating the
ordinal dependency proof from pinned contract bytes in a temporary copy. This is internal
solver-backed consistency evidence only. `formalized` is not approval,
production acceptance, host equivalence, extraction fidelity, or business
adequacy; finite observations and hash equality are never sufficient evidence
by themselves.

## Source SHA-256 pins

- [`mumei/adjacent_date.mm`](mumei/adjacent_date.mm): `b59c1f8e6b8405563f28252595be4d778a085437fa93fe0b7622aa500dadd93b`
- [`mumei/ymd2ord.mm`](mumei/ymd2ord.mm): `3eacff20a763722ec7fc06732f00e25b910b66c344a68582d6197016f004677a`
- [`spec_validation_r7_adjacent_reqlinked.json`](spec_validation_r7_adjacent_reqlinked.json): `8a4e8a3da1c305c0e1ca76df63bcae923059b724e8e0bc4627af4b94d6280394`
- `proofs/human-decision-application/ymd2ord-r7-formalization/application.json`: `6e73bb6f835dcbfa2c1accab937907ffe486436c7fa1d5b1ec2cec278a103d8e`
