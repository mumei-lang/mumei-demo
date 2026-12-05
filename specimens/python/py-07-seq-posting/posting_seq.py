"""Sequenced posting application for ledger replay defense."""


def apply_posting(last_seq: int, posting_seq: int, balance: int, amount: int) -> dict:
    """Apply a sequenced posting; replays (posting_seq <= last_seq) must be rejected."""
    new_balance = balance + amount  # PLANTED DEFECT: applied unconditionally
    return {"accepted": True, "seq": posting_seq, "balance": new_balance}
