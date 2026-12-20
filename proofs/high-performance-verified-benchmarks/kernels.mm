atom sum_odds(n: i64) -> i64
    requires: n >= 0 && n <= 4096;
    ensures: result == n * n && result >= 0 && result <= 16777216;
    body: { n * n };

atom interval_count(n: i64, start: i64, end: i64) -> i64
    requires: n >= 0 && n <= 4096 && start >= 0 && start <= end && end <= 4096;
    ensures: result >= 0 && result <= n &&
        ((n <= start && result == 0) ||
         (n > start && n <= end && result == n - start) ||
         (n > start && n > end && result == end - start));
    body: {
        let limit = if n <= end { n } else { end };
        if limit > start { limit - start } else { 0 }
    };
