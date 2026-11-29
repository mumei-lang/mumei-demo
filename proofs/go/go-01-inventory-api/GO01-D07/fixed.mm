struct Parsed {
    ok: bool,
    value: i64,
}

atom slice_to(n: i64, end: i64) -> i64
    requires: 0 <= end && end <= n;
    ensures: result == end;
    body: { end }

atom reportHandler(n: i64, has_limit: bool, limit: i64) -> Parsed
    requires: n >= 0;
    ensures: ((result.ok => (result.value >= 0 && result.value <= n)) && ((has_limit && limit > n) => (result.ok && result.value == n))) && ((has_limit == false || limit >= 0) => result.ok);
    body: {
        if has_limit && limit < 0 { Parsed { ok: false, value: 0 } }
        else { Parsed { ok: true, value: slice_to(n, if has_limit { if limit < n { limit } else { n } } else { n }) } }
    }
