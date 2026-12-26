atom days_to_weeks(days: i64) -> i64
    requires: days >= -9223372036854775807 - 1 && days <= 9223372036854775807;
    ensures: result >= -1317624576693539402 && result <= 1317624576693539401 && 7 * result <= days && days < 7 * (result + 1);
    body: {
        if days < 0 && days % 7 != 0 {
            days / 7 - 1
        } else {
            days / 7
        }
    };