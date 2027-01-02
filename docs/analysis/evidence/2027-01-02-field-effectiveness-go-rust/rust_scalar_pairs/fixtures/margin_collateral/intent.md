# Margin desk policy — 200% minimum collateral

The desk permits a trade when posted collateral covers at least 200% of the
proposed exposure. A trade with no positive exposure or no positive collateral
is not eligible. Exact 200% coverage qualifies.

Policy examples (collateral, exposure → authorize): (20, 10 → true),
(19, 10 → false), (21, 10 → true), (20, 0 → false), (0, 10 → false).
The experiment covers exposure up to 4,611,686,018,427,387,903 inclusive so
doubling any positive in-domain exposure fits in a signed 64-bit integer.

Provenance: synthetic policy and acceptance examples fixed before the pair and
verifier execution. They are the normative input, not a description inferred
from either snippet or from the solver. There is no external policy owner.
