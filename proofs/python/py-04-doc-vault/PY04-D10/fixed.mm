struct Parsed {
    ok: bool,
    value: i64,
}

atom share_expiry(now: i64, ttl_seconds: i64) -> Parsed
    requires: true;
    ensures: (result.ok => result.value > now) && (ttl_seconds > 0 => result.ok);
    body: {
        if ttl_seconds <= 0 { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: now + ttl_seconds } }
    }
