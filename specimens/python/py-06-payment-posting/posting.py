"""Payment posting helpers for merchant settlement."""


def post_payment(operating: int, merchant: int, fees: int,
                 amount_cents: int, fee_basis_points: int) -> dict:
    """Post a merchant payment and its fee, returning updated balances."""
    fee = amount_cents * fee_basis_points // 10_000
    operating_after = operating - amount_cents
    merchant_after = merchant + amount_cents - fee
    fees_after = fees  # PLANTED DEFECT: fee never credited
    return {"operating": operating_after,
            "merchant": merchant_after,
            "fees": fees_after}
