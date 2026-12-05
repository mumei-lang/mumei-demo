struct Parsed {
    ok: bool,
    value: i64,
}

atom applyDiscount(amount: i64, percent: i64) -> Parsed
    requires: amount >= 0 && amount <= 1000000000;
    ensures: ((percent >= 0 && percent <= 100) => (result.ok &&
        result.value >= 0 && result.value <= amount &&
        (amount - result.value) * 100 <= amount * percent &&
        amount * percent < (amount - result.value + 1) * 100));
    body: {
        if !(percent >= 0 && percent <= 100) { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: amount - amount * percent / 100 } }
    }
