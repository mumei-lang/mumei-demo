atom daysToWeeks(days: f64) -> f64
    requires: days >= -1.7976931348623157e308 && days <= 1.7976931348623157e308;
    ensures: result <= days / 7.0 && result >= days / 7.0 - 1.0;
    body: {
        days / 7.0
    };