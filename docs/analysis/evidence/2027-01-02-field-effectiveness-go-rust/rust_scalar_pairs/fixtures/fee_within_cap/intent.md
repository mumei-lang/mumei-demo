# Fee policy — inclusive cap

Both the quoted fee and the configured cap must be non-negative. A valid quote
at or below the configured limit is allowed, including a free quote at a zero
cap.

Policy examples (fee, cap → authorize): (5, 5 → true), (6, 5 → false),
(4, 5 → true), (0, 0 → true), (-1, 5 → false), (0, -1 → false).

Provenance: synthetic policy and acceptance examples fixed before the pair and
verifier execution. They are the normative input, not a description inferred
from either snippet or from the solver. There is no external policy owner.
