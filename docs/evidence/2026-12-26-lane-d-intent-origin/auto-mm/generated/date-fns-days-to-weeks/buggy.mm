atom days_to_weeks(days: i64) -> i64
    requires: true;
    ensures: (days >= 0 => result == days / 7) && (days < 0 && days % 7 == 0 => result == days / 7) && (days < 0 && days % 7 != 0 => result == days / 7 - 1);
    body: {
        if days < 0 && days % 7 != 0 {
            days / 7 - 1
        } else {
            days / 7
        }
    };