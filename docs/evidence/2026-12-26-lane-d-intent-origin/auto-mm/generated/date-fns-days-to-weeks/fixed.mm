atom days_to_weeks(days: i64) -> i64
    requires: true;
    ensures: result == days / 7 && (days < 0 => result <= 0);
    body: {
        days / 7
    };