struct Payout {
    fee: i64,
    share: i64,
    remainder: i64,
}

atom payout_summary(amount_cents: i64, recipient_count: i64, fee_basis_points: i64) -> Payout
    requires: amount_cents >= 0 && recipient_count > 0 && fee_basis_points >= 0 &&
        fee_basis_points <= 10000 && amount_cents <= 1000000000;
    ensures: (result.fee * 10000 <= amount_cents * fee_basis_points &&
        amount_cents * fee_basis_points < (result.fee + 1) * 10000) &&
        result.share * recipient_count + result.remainder + result.fee == amount_cents;
    body: {
        Payout { fee: amount_cents * fee_basis_points / 10000, share: (amount_cents - amount_cents * fee_basis_points / 10000) / recipient_count, remainder: (amount_cents - amount_cents * fee_basis_points / 10000) - (amount_cents - amount_cents * fee_basis_points / 10000) / recipient_count * recipient_count }
    }
