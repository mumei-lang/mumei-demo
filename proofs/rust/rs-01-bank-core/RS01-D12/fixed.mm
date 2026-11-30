struct Fee {
    ok: bool,
    balance: i64,
}

atom charge_fee(balance: i64, cents: i64, account_exists: bool) -> Fee
    requires: true;
    ensures: (result.ok => result.balance < balance) && ((account_exists && cents > 0 && balance >= ((0 - 9223372036854775807) - 1 + cents)) => result.ok);
    body: {
        if cents <= 0 { Fee { ok: false, balance: balance } } else { Fee { ok: true, balance: balance - cents } }
    }
