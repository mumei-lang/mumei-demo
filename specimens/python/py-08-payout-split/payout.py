"""Payout split helpers — fee-first distribution to recipients."""


def payout_summary(amount_cents: int, recipient_count: int, fee_basis_points: int) -> dict:
    """Split amount into fee, equal shares, and remainder."""
    fee = amount_cents * fee_basis_points // 10_000
    share = amount_cents // recipient_count  # PLANTED DEFECT: gross instead of net-of-fee
    remainder = (amount_cents - fee) - share * recipient_count
    return {"fee": fee, "share": share, "remainder": remainder}
