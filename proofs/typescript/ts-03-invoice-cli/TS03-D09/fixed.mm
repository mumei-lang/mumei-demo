struct Parsed {
    ok: bool,
    value: i64,
}

atom applyDiscount(amount: i64, percent: i64) -> Parsed
    requires: amount >= 0;
    ensures: ((result.ok => (result.value >= 0 && result.value <= amount)) && ((percent >= 0 && percent <= 100) => result.ok)) && ((result.ok && (amount * percent) % 100 == 0 && amount * percent <= 9007199254740991 && amount * percent >= (0 - 9007199254740991)) => result.value == amount - amount * percent / 100);
    body: {
        if !(percent >= 0 && percent <= 100) { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: amount - amount * percent / 100 } }
    }
