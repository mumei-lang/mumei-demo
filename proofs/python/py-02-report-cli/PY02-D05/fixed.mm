atom overtime_minutes(daily: [i64], n: i64, threshold: i64) -> i64
    requires: len(daily) == n && n >= 1;
    ensures: result >= 0 && result == sum(k, 0, n, if daily[k] > threshold { daily[k] - threshold } else { 0 });
    body: {
        let extra = 0;
        let i = 0;
        while i < n
        invariant: i >= 0 && i <= n && extra >= 0 && extra == sum(k, 0, i, if daily[k] > threshold { daily[k] - threshold } else { 0 })
        decreases: n - i
        {
            extra = extra + (if daily[i] > threshold { daily[i] - threshold } else { 0 });
            i = i + 1;
        };
        extra
    }
