struct Posting {
    operating: i64,
    merchant: i64,
    fees: i64,
}

atom post_payment(operating: i64, merchant: i64, fees: i64, amount_cents: i64, fee_basis_points: i64) -> Posting
    requires: operating >= 0 && merchant >= 0 && fees >= 0 && amount_cents >= 0 && amount_cents <= operating && fee_basis_points >= 0 && fee_basis_points <= 10000 && operating + merchant + fees <= 1000000000;
    ensures: result.operating == operating - amount_cents && result.fees >= fees && result.merchant == merchant + amount_cents - amount_cents * fee_basis_points / 10000;
    body: {
        Posting { operating: operating - amount_cents, merchant: merchant + amount_cents - amount_cents * fee_basis_points / 10000, fees: fees + amount_cents * fee_basis_points / 10000 }
    }
